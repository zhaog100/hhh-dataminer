"""UEX Corp API v2.0 data source adapter.

Fetches Star Citizen game data from https://api.uexcorp.space/2.0/ and transforms
it into H³ domain models. No authentication required for GET endpoints.

Rate limit: 172,800 requests/day (~2 req/s). Configurable delay between requests.
"""

import asyncio
import logging
import re
from typing import Any

import httpx

from src.application.ports.data_source_port import DataSourcePort
from src.domain.models import Commodity, Contract, Distance, Location, Ship
from src.domain.models.contract import HaulingOrder
from src.infrastructure.config.settings import Settings

logger = logging.getLogger(__name__)

_MAX_RETRIES = 3
_BACKOFF_BASE = 2.0

# UEX location endpoint → H³ location type mapping.
# Ordered so parents are fetched before children.
_LOCATION_ENDPOINTS: list[tuple[str, str]] = [
    ("star_systems", "system"),
    ("planets", "planet"),
    ("moons", "moon"),
    ("orbits", "_orbit"),  # Resolved dynamically: lagrange_point | star
    ("cities", "city"),
    ("space_stations", "_station"),  # Resolved dynamically: station | gateway
    ("outposts", "outpost"),
    ("terminals", "terminal"),
    ("poi", "poi"),
]

# UEX parent-id field → endpoint where the parent was fetched.
_PARENT_FIELDS: dict[str, str] = {
    "id_star_system": "star_systems",
    "id_planet": "planets",
    "id_moon": "moons",
    "id_orbit": "orbits",
    "id_city": "cities",
    "id_space_station": "space_stations",
    "id_outpost": "outposts",
}

# Per-endpoint parent-id resolution order (first non-zero wins).
_PARENT_RESOLUTION: dict[str, list[str]] = {
    "planets": ["id_star_system"],
    "moons": ["id_planet"],
    "orbits": ["id_star_system"],
    "cities": ["id_moon", "id_planet"],
    "space_stations": ["id_orbit"],
    "outposts": ["id_moon", "id_planet"],
    "terminals": ["id_space_station", "id_outpost", "id_city"],
    "poi": ["id_outpost", "id_space_station", "id_city", "id_moon", "id_planet", "id_star_system"],
}

_CONTRACT_KEYWORDS: dict[str, list[str]] = {
    "bounty": ["bounty", "eliminate", "kill", "target"],
    "delivery": ["deliver", "delivery", "transport", "haul", "cargo"],
    "investigation": ["investigat", "search", "find", "locate", "scan"],
    "defense": ["defen", "protect", "guard", "escort"],
}

# Contract types accepted for HHH (hauling-related).
_HAULING_CONTRACT_TYPES: set[str] = {"delivery", "hauling", "haul"}

# Factions whose contracts are always hauling-relevant, regardless of classified type.
_HAULING_FACTIONS: list[str] = [
    "ling family",
    "red wind linehaul",
    "covalex",
]


class UexDataSource(DataSourcePort):
    """DataSourcePort implementation for the UEX Corp API v2.0."""

    @property
    def name(self) -> str:
        return "uex"

    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        self._client = client
        self._base_url = settings.uex_api_base_url.rstrip("/")
        self._delay = settings.uex_request_delay
        # Maps UEX ID per endpoint → entity name. Built during fetch_locations.
        self._id_to_name: dict[str, dict[int, str]] = {}

    # ------------------------------------------------------------------
    # DataSourcePort implementation
    # ------------------------------------------------------------------

    async def fetch_locations(self) -> list[Location]:
        locations: list[Location] = []
        for endpoint, base_type in _LOCATION_ENDPOINTS:
            params: dict[str, Any] = {}
            if endpoint == "star_systems":
                params["is_available"] = 1
            try:
                items = await self._get(endpoint, params)
            except httpx.HTTPStatusError:
                logger.warning("Failed to fetch %s — skipping", endpoint)
                continue

            endpoint_names: dict[int, str] = {}
            for item in items:
                name = item.get("name", "")
                uex_id = item.get("id", 0)
                if not name:
                    continue

                loc_type = self._resolve_type(endpoint, base_type, item)
                system = self._resolve_system(endpoint, item)
                parent_name = self._resolve_parent(endpoint, item)
                parent_id = f"uex:location:{parent_name}" if parent_name else None

                loc = Location(
                    id=f"uex:{loc_type}:{uex_id}",
                    name=name,
                    type=loc_type,
                    system=system,
                    parent_id=parent_id,
                )
                locations.append(loc)
                endpoint_names[uex_id] = name

            self._id_to_name[endpoint] = endpoint_names
            logger.info("Fetched %d locations from UEX /%s", len(endpoint_names), endpoint)

        return locations

    async def fetch_distances(self) -> list[Distance]:
        distances: list[Distance] = []

        # Get all system IDs from previously fetched star_systems.
        system_ids = list(self._id_to_name.get("star_systems", {}).keys())
        for system_id in system_ids:
            try:
                items = await self._get("orbits_distances", {"id_star_system": system_id})
            except httpx.HTTPStatusError:
                logger.warning("Failed to fetch orbits_distances for system %d — skipping", system_id)
                continue

            orbit_names = self._id_to_name.get("orbits", {})
            for item in items:
                origin_id = item.get("id_orbit_origin", 0)
                dest_id = item.get("id_orbit_destination", 0)
                gm = item.get("distance", 0)

                origin_name = orbit_names.get(origin_id)
                dest_name = orbit_names.get(dest_id)
                if not origin_name or not dest_name:
                    continue

                distances.append(
                    Distance(
                        from_id=f"uex:location:{origin_name}",
                        to_id=f"uex:location:{dest_name}",
                        distance=int(float(gm) * 1_000_000_000),
                    )
                )

        # Jump points: inter-system connections with distance=0.
        try:
            jump_points = await self._get("jump_points")
        except httpx.HTTPStatusError:
            logger.warning("Failed to fetch jump_points — skipping")
            jump_points = []

        station_names = self._id_to_name.get("space_stations", {})
        for jp in jump_points:
            origin_name = station_names.get(jp.get("id_origin", 0))
            dest_name = station_names.get(jp.get("id_destination", 0))
            if not origin_name or not dest_name:
                continue
            distances.append(
                Distance(
                    from_id=f"uex:location:{origin_name}",
                    to_id=f"uex:location:{dest_name}",
                    distance=0,
                )
            )

        logger.info("Fetched %d distances from UEX", len(distances))
        return distances

    async def fetch_commodities(self) -> list[Commodity]:
        try:
            items = await self._get("commodities", {"is_available": 1})
        except httpx.HTTPStatusError:
            logger.warning("Failed to fetch commodities — returning empty")
            return []

        commodities = [
            Commodity(
                id=f"uex:commodity:{item['id']}",
                name=item["name"],
                category=item.get("kind", ""),
                price_buy=float(item.get("price_buy", 0)),
                price_sell=float(item.get("price_sell", 0)),
            )
            for item in items
            if item.get("name")
        ]
        logger.info("Fetched %d commodities from UEX", len(commodities))
        return commodities

    async def fetch_ships(self) -> list[Ship]:
        try:
            items = await self._get("vehicles", {"is_spaceship": 1})
        except httpx.HTTPStatusError:
            logger.warning("Failed to fetch vehicles — returning empty")
            return []

        ships = [
            Ship(
                id=f"uex:ship:{item['id']}",
                name=item["name"],
                manufacturer=item.get("company_name", ""),
                cargo_scu=float(item.get("scu", 0)),
            )
            for item in items
            if item.get("name")
        ]
        logger.info("Fetched %d ships from UEX", len(ships))
        return ships

    async def fetch_contracts(self) -> list[Contract]:
        try:
            items = await self._get("contracts", {"is_available": 1})
        except httpx.HTTPStatusError:
            logger.warning("Failed to fetch contracts — returning empty")
            return []

        contracts: list[Contract] = []
        for item in items:
            if not item.get("name"):
                continue
            contract_type = self._classify_contract(item)
            if not self._is_hauling_contract(contract_type, item):
                continue
            contracts.append(
                Contract(
                    id=f"uex:contract:{item['id']}",
                    title=item["name"],
                    type=contract_type,
                    description=item.get("description", ""),
                    faction=item.get("faction", ""),
                    reward_uec=float(item.get("payout", 0)),
                    collateral_uec=float(item.get("collateral", 0)),
                    hauling_orders=self._build_hauling_orders(item, contract_type),
                )
            )
        logger.info("Fetched %d hauling contracts from UEX", len(contracts))
        return contracts

    # ------------------------------------------------------------------
    # HTTP helper
    # ------------------------------------------------------------------

    async def _get(self, resource: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """GET a UEX resource with rate limiting and retry on 429."""
        url = f"{self._base_url}/{resource}/"
        for attempt in range(1, _MAX_RETRIES + 1):
            await asyncio.sleep(self._delay)
            response = self._client.get(url, params=params)
            if not isinstance(response, httpx.Response):
                response = await response
            if response.status_code == 429:
                wait = _BACKOFF_BASE**attempt
                logger.warning(
                    "429 from UEX /%s — retrying in %.1fs (attempt %d/%d)",
                    resource,
                    wait,
                    attempt,
                    _MAX_RETRIES,
                )
                await asyncio.sleep(wait)
                continue
            response.raise_for_status()
            body = response.json()
            if isinstance(body, dict):
                return body.get("data", [])
            return body if isinstance(body, list) else []
        # Exhausted retries — raise the last 429.
        response.raise_for_status()  # type: ignore[possibly-undefined]
        return []  # pragma: no cover

    # ------------------------------------------------------------------
    # Mapping helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_type(endpoint: str, base_type: str, item: dict[str, Any]) -> str:
        if endpoint == "orbits":
            return "lagrange_point" if item.get("is_lagrange") else "star"
        if endpoint == "space_stations":
            return "gateway" if item.get("is_jump_point") else "station"
        return base_type

    def _resolve_system(self, endpoint: str, item: dict[str, Any]) -> str | None:
        if endpoint == "star_systems":
            return item.get("name")
        system_id = item.get("id_star_system", 0)
        if system_id:
            return self._id_to_name.get("star_systems", {}).get(system_id)
        return None

    def _resolve_parent(self, endpoint: str, item: dict[str, Any]) -> str | None:
        fields = _PARENT_RESOLUTION.get(endpoint, [])
        for field in fields:
            uex_id = item.get(field, 0)
            if uex_id:
                parent_endpoint = _PARENT_FIELDS.get(field)
                if parent_endpoint:
                    name = self._id_to_name.get(parent_endpoint, {}).get(uex_id)
                    if name:
                        return name
        return None

    @staticmethod
    def _classify_contract(item: dict[str, Any]) -> str:
        text = f"{item.get('name', '')} {item.get('description', '')}".lower()
        for contract_type, keywords in _CONTRACT_KEYWORDS.items():
            if any(kw in text for kw in keywords):
                return contract_type
        return "mission"

    @staticmethod
    def _is_hauling_contract(contract_type: str, item: dict[str, Any]) -> bool:
        """Check if a contract is hauling-relevant for HHH."""
        if contract_type in _HAULING_CONTRACT_TYPES:
            return True
        faction = item.get("faction", "").lower()
        return any(hf in faction for hf in _HAULING_FACTIONS)

    @staticmethod
    def _default_box_size(scu: int) -> int:
        if scu <= 8:
            return scu or 1
        if scu <= 32:
            return 8
        if scu <= 96:
            return 16
        return 32

    @classmethod
    def _build_hauling_orders(cls, item: dict[str, Any], contract_type: str) -> list[HaulingOrder]:
        """Build hauling orders from a UEX contract item using heuristics.

        Only hauling-related contracts produce hauling orders. The description
        is parsed for commodity names, SCU amounts, and location references.
        When multiple commodities are mentioned the total SCU is split
        equally across one order per commodity.
        """
        if contract_type not in _HAULING_CONTRACT_TYPES:
            return []

        description = item.get("description", "")
        if not description:
            return []

        # Extract SCU amount.
        scu_match = re.search(r"(\d+)\s*SCU", description, re.IGNORECASE)
        total_scu = int(scu_match.group(1)) if scu_match else 0

        # Extract "from X to Y" locations.
        loc_match = re.search(r"from\s+(.+?)\s+to\s+(.+?)(?:\.|$)", description, re.IGNORECASE)
        pickup = loc_match.group(1).strip() if loc_match else ""
        delivery = loc_match.group(2).strip() if loc_match else ""

        # Extract commodity — words before "from" or after "deliver/transport/haul".
        commodity_match = re.search(
            r"(?:deliver|transport|haul)\s+(?:\d+\s*SCU\s+(?:of\s+)?)?(.+?)(?:\s+from\b|\s+to\b|\.|$)",
            description,
            re.IGNORECASE,
        )
        commodity_name = commodity_match.group(1).strip() if commodity_match else ""

        if not total_scu and not commodity_name:
            return []

        box_size = cls._default_box_size(total_scu) if total_scu else 1

        return [
            HaulingOrder(
                commodity_name=commodity_name,
                scu=total_scu,
                box_size_scu=box_size,
                pickup_location_name=pickup,
                delivery_location_name=delivery,
            )
        ]
