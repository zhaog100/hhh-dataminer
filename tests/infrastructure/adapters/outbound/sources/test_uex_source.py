"""Tests for the UEX Corp API data source adapter."""

import httpx
import pytest
import respx

from src.domain.models import Location
from src.infrastructure.adapters.outbound.sources.uex_source import UexDataSource
from src.infrastructure.config.settings import Settings

BASE = "https://api.uexcorp.space/2.0"


@pytest.fixture
def settings() -> Settings:
    return Settings(uex_api_base_url=BASE, uex_request_delay=0)


@pytest.fixture
def source(settings: Settings) -> UexDataSource:
    client = httpx.AsyncClient()
    return UexDataSource(client=client, settings=settings)


# ------------------------------------------------------------------
# fetch_locations
# ------------------------------------------------------------------


@respx.mock
async def test_fetch_locations_maps_star_systems(source: UexDataSource) -> None:
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton", "is_available": 1}]})
    )

    locations = await source.fetch_locations()

    stanton = _find(locations, "Stanton")
    assert stanton is not None
    assert stanton.type == "system"
    assert stanton.id == "uex:system:68"
    assert stanton.system == "Stanton"
    assert stanton.parent_id is None


@respx.mock
async def test_fetch_locations_maps_planets(source: UexDataSource) -> None:
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    respx.get(f"{BASE}/planets/").mock(
        return_value=httpx.Response(200, json={"data": [{"id": 1, "name": "Hurston", "id_star_system": 68}]})
    )

    locations = await source.fetch_locations()

    hurston = _find(locations, "Hurston")
    assert hurston is not None
    assert hurston.type == "planet"
    assert hurston.parent_id == "uex:location:Stanton"
    assert hurston.system == "Stanton"


@respx.mock
async def test_fetch_locations_maps_moons(source: UexDataSource) -> None:
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    respx.get(f"{BASE}/planets/").mock(
        return_value=httpx.Response(200, json={"data": [{"id": 1, "name": "Hurston", "id_star_system": 68}]})
    )
    respx.get(f"{BASE}/moons/").mock(
        return_value=httpx.Response(200, json={"data": [{"id": 10, "name": "Arial", "id_planet": 1}]})
    )

    locations = await source.fetch_locations()

    arial = _find(locations, "Arial")
    assert arial is not None
    assert arial.type == "moon"
    assert arial.parent_id == "uex:location:Hurston"


@respx.mock
async def test_fetch_locations_orbits_not_imported(source: UexDataSource) -> None:
    """Orbits are fetched for parent resolution but not imported as Location objects."""
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    respx.get(f"{BASE}/orbits/").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {"id": 100, "name": "HUR-L1", "is_lagrange": 1, "id_star_system": 68},
                    {"id": 101, "name": "Stanton Star", "is_lagrange": 0, "id_star_system": 68},
                ]
            },
        ),
    )

    locations = await source.fetch_locations()

    assert _find(locations, "HUR-L1") is None
    assert _find(locations, "Stanton Star") is None


@respx.mock
async def test_fetch_locations_maps_terminals_removed(source: UexDataSource) -> None:
    """Terminals endpoint is no longer fetched — no terminal locations in output."""
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )

    locations = await source.fetch_locations()

    assert not any(loc.type == "terminal" for loc in locations)


@respx.mock
async def test_fetch_locations_maps_poi_as_outpost(source: UexDataSource) -> None:
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    respx.get(f"{BASE}/moons/").mock(
        return_value=httpx.Response(
            200, json={"data": [{"id": 10, "name": "Arial", "id_planet": 0, "id_star_system": 68}]}
        )
    )
    respx.get(f"{BASE}/poi/").mock(
        return_value=httpx.Response(
            200, json={"data": [{"id": 99, "name": "Jumptown", "id_moon": 10, "id_star_system": 68}]}
        )
    )

    locations = await source.fetch_locations()

    poi = _find(locations, "Jumptown")
    assert poi is not None
    assert poi.type == "outpost"
    assert poi.parent_id == "uex:location:Arial"


@respx.mock
async def test_fetch_locations_filters_unavailable(source: UexDataSource) -> None:
    """star_systems endpoint is called with is_available=1; unavailable systems are excluded by the API."""
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )

    locations = await source.fetch_locations()

    assert all(loc.type != "system" or loc.name == "Stanton" for loc in locations)


@respx.mock
async def test_fetch_locations_jump_point_as_gateway(source: UexDataSource) -> None:
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    respx.get(f"{BASE}/orbits/").mock(
        return_value=httpx.Response(
            200, json={"data": [{"id": 100, "name": "HUR-L1", "is_lagrange": 1, "id_star_system": 68}]}
        )
    )
    respx.get(f"{BASE}/space_stations/").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": 200,
                        "name": "Stanton-Pyro Gate",
                        "is_jump_point": 1,
                        "id_orbit": 100,
                        "id_star_system": 68,
                    }
                ]
            },
        ),
    )

    locations = await source.fetch_locations()

    gate = _find(locations, "Stanton-Pyro Gate")
    assert gate is not None
    assert gate.type == "gateway"
    # Parent resolved through orbit (HUR-L1 → id_star_system=68 → Stanton)
    assert gate.parent_id == "uex:location:Stanton"


@respx.mock
async def test_fetch_locations_station_parent_through_orbit_to_planet(source: UexDataSource) -> None:
    """Station at a lagrange orbit parented to the orbit's planet."""
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    respx.get(f"{BASE}/planets/").mock(
        return_value=httpx.Response(200, json={"data": [{"id": 1, "name": "Hurston", "id_star_system": 68}]})
    )
    respx.get(f"{BASE}/orbits/").mock(
        return_value=httpx.Response(
            200, json={"data": [{"id": 100, "name": "HUR-L1", "is_lagrange": 1, "id_star_system": 68, "id_planet": 1}]}
        )
    )
    respx.get(f"{BASE}/space_stations/").mock(
        return_value=httpx.Response(
            200, json={"data": [{"id": 200, "name": "Everus Harbor", "id_orbit": 100, "id_star_system": 68}]}
        )
    )

    locations = await source.fetch_locations()

    station = _find(locations, "Everus Harbor")
    assert station is not None
    assert station.type == "station"
    assert station.parent_id == "uex:location:Hurston"


@respx.mock
async def test_fetch_locations_filters_unavailable_system(source: UexDataSource) -> None:
    """Items from non-available systems are filtered out client-side."""
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    respx.get(f"{BASE}/planets/").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {"id": 1, "name": "Hurston", "id_star_system": 68},
                    {"id": 2, "name": "Pyro Planet", "id_star_system": 99},
                ]
            },
        ),
    )

    locations = await source.fetch_locations()

    assert _find(locations, "Hurston") is not None
    assert _find(locations, "Pyro Planet") is None


# ------------------------------------------------------------------
# fetch_commodities
# ------------------------------------------------------------------


@respx.mock
async def test_fetch_commodities_maps_fields(source: UexDataSource) -> None:
    respx.get(f"{BASE}/commodities/", params={"is_available": 1}).mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": 42,
                        "name": "Laranite",
                        "code": "LARA",
                        "kind": "Mineral",
                        "price_buy": 27.5,
                        "price_sell": 30.1,
                    }
                ]
            },
        ),
    )

    commodities = await source.fetch_commodities()

    assert len(commodities) == 1
    c = commodities[0]
    assert c.name == "Laranite"
    assert c.category == "Mineral"
    assert c.price_buy == 27.5
    assert c.price_sell == 30.1
    assert c.id == "uex:commodity:42"


@respx.mock
async def test_fetch_commodities_filters_unavailable(source: UexDataSource) -> None:
    """is_available=1 is sent as query param; the API filters server-side."""
    respx.get(f"{BASE}/commodities/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": []}),
    )

    commodities = await source.fetch_commodities()

    assert commodities == []


# ------------------------------------------------------------------
# fetch_ships
# ------------------------------------------------------------------


@respx.mock
async def test_fetch_ships_maps_vehicles(source: UexDataSource) -> None:
    respx.get(f"{BASE}/vehicles/", params={"is_spaceship": 1}).mock(
        return_value=httpx.Response(
            200,
            json={"data": [{"id": 7, "name": "C2 Hercules", "company_name": "Crusader Industries", "scu": 696.0}]},
        ),
    )

    ships = await source.fetch_ships()

    assert len(ships) == 1
    s = ships[0]
    assert s.name == "C2 Hercules"
    assert s.manufacturer == "Crusader Industries"
    assert s.cargo_scu == 696.0
    assert s.id == "uex:ship:7"


@respx.mock
async def test_fetch_ships_filters_non_spaceship(source: UexDataSource) -> None:
    """is_spaceship=1 is sent as query param; ground vehicles are excluded."""
    respx.get(f"{BASE}/vehicles/", params={"is_spaceship": 1}).mock(
        return_value=httpx.Response(200, json={"data": []}),
    )

    ships = await source.fetch_ships()

    assert ships == []


# ------------------------------------------------------------------
# fetch_distances
# ------------------------------------------------------------------


@respx.mock
async def test_fetch_distances_maps_orbits_to_meters(source: UexDataSource) -> None:
    # First populate the lookup maps via fetch_locations.
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    await source.fetch_locations()

    respx.get(f"{BASE}/orbits_distances/", params={"id_star_system": 68}).mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id_orbit_origin": 100,
                        "id_orbit_destination": 101,
                        "orbit_origin_name": "HUR-L1",
                        "orbit_destination_name": "CRU-L1",
                        "distance": 1.5,
                    }
                ]
            },
        ),
    )
    respx.get(f"{BASE}/jump_points/").mock(return_value=httpx.Response(200, json={"data": []}))

    distances = await source.fetch_distances()

    assert len(distances) == 1
    d = distances[0]
    assert d.distance == 1_500_000_000  # 1.5 Gm → meters
    assert d.from_id == "uex:location:HUR-L1"
    assert d.to_id == "uex:location:CRU-L1"
    assert d.travel_type == "quantum"


@respx.mock
async def test_fetch_distances_jump_points_zero(source: UexDataSource) -> None:
    # Populate station names.
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    respx.get(f"{BASE}/orbits/").mock(
        return_value=httpx.Response(
            200, json={"data": [{"id": 100, "name": "HUR-L1", "is_lagrange": 1, "id_star_system": 68}]}
        )
    )
    respx.get(f"{BASE}/space_stations/").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {"id": 200, "name": "Stanton Gate", "is_jump_point": 1, "id_orbit": 100},
                    {"id": 201, "name": "Pyro Gate", "is_jump_point": 1, "id_orbit": 100},
                ]
            },
        ),
    )
    await source.fetch_locations()

    respx.get(f"{BASE}/orbits_distances/", params={"id_star_system": 68}).mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    respx.get(f"{BASE}/jump_points/").mock(
        return_value=httpx.Response(
            200,
            json={"data": [{"id_origin": 200, "id_destination": 201}]},
        ),
    )

    distances = await source.fetch_distances()

    jp = [d for d in distances if d.distance == 0]
    assert len(jp) == 1
    assert jp[0].from_id == "uex:location:Stanton Gate"
    assert jp[0].to_id == "uex:location:Pyro Gate"
    assert jp[0].travel_type == "wormhole"


# ------------------------------------------------------------------
# fetch_contracts
# ------------------------------------------------------------------


async def test_fetch_contracts_returns_empty(source: UexDataSource) -> None:
    """Contract sync is disabled — always returns empty list."""
    contracts = await source.fetch_contracts()

    assert contracts == []


def test_classify_contract_keywords() -> None:
    """_classify_contract still categorises all types for internal use."""
    assert UexDataSource._classify_contract({"name": "Bounty: Kill", "description": ""}) == "bounty"
    assert UexDataSource._classify_contract({"name": "Deliver Cargo", "description": ""}) == "delivery"
    assert UexDataSource._classify_contract({"name": "Search", "description": "investigate"}) == "investigation"
    assert UexDataSource._classify_contract({"name": "Guard Post", "description": "defend"}) == "defense"
    assert UexDataSource._classify_contract({"name": "Special Op", "description": "classified"}) == "mission"


# ------------------------------------------------------------------
# Graceful degradation — HTTPStatusError handlers
# ------------------------------------------------------------------


@respx.mock
async def test_fetch_locations_skips_endpoint_on_http_error(source: UexDataSource) -> None:
    """When one location endpoint returns 500, the others still produce results."""
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    # planets endpoint fails
    respx.get(f"{BASE}/planets/").mock(return_value=httpx.Response(500))

    locations = await source.fetch_locations()

    assert _find(locations, "Stanton") is not None
    assert not any(loc.type == "planet" for loc in locations)


@respx.mock
async def test_fetch_locations_skips_items_without_name(source: UexDataSource) -> None:
    """Items with empty or missing name are silently skipped."""
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(
            200,
            json={"data": [{"id": 68, "name": "Stanton"}, {"id": 99, "name": ""}]},
        ),
    )

    locations = await source.fetch_locations()

    assert len([loc for loc in locations if loc.type == "system"]) == 1


@respx.mock
async def test_fetch_distances_skips_system_on_http_error(source: UexDataSource) -> None:
    """orbits_distances 500 for one system doesn't crash the fetch."""
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    await source.fetch_locations()

    respx.get(f"{BASE}/orbits_distances/", params={"id_star_system": 68}).mock(return_value=httpx.Response(500))
    respx.get(f"{BASE}/jump_points/").mock(return_value=httpx.Response(200, json={"data": []}))

    distances = await source.fetch_distances()

    assert distances == []


@respx.mock
async def test_fetch_distances_skips_star_orbits(source: UexDataSource) -> None:
    """Distance entries involving star-type orbits are excluded."""
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    await source.fetch_locations()

    respx.get(f"{BASE}/orbits_distances/", params={"id_star_system": 68}).mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id_orbit_origin": 376,
                        "id_orbit_destination": 100,
                        "orbit_origin_name": "Stanton (Star)",
                        "orbit_destination_name": "HUR-L1",
                        "distance": 5.0,
                    },
                    {
                        "id_orbit_origin": 100,
                        "id_orbit_destination": 376,
                        "orbit_origin_name": "HUR-L1",
                        "orbit_destination_name": "Stanton (Star)",
                        "distance": 5.0,
                    },
                ]
            },
        ),
    )
    respx.get(f"{BASE}/jump_points/").mock(return_value=httpx.Response(200, json={"data": []}))

    distances = await source.fetch_distances()

    assert distances == []


@respx.mock
async def test_fetch_distances_deduplicates_pairs(source: UexDataSource) -> None:
    """A→B and B→A are the same pair; only one Distance is produced."""
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    await source.fetch_locations()

    respx.get(f"{BASE}/orbits_distances/", params={"id_star_system": 68}).mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id_orbit_origin": 100,
                        "id_orbit_destination": 101,
                        "orbit_origin_name": "HUR-L1",
                        "orbit_destination_name": "CRU-L1",
                        "distance": 3.0,
                    },
                    {
                        "id_orbit_origin": 101,
                        "id_orbit_destination": 100,
                        "orbit_origin_name": "CRU-L1",
                        "orbit_destination_name": "HUR-L1",
                        "distance": 3.0,
                    },
                ]
            },
        ),
    )
    respx.get(f"{BASE}/jump_points/").mock(return_value=httpx.Response(200, json={"data": []}))

    distances = await source.fetch_distances()

    assert len(distances) == 1
    assert distances[0].distance == 3_000_000_000


@respx.mock
async def test_fetch_distances_skips_empty_names(source: UexDataSource) -> None:
    """Distance entries with missing orbit names are skipped."""
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    await source.fetch_locations()

    respx.get(f"{BASE}/orbits_distances/", params={"id_star_system": 68}).mock(
        return_value=httpx.Response(
            200,
            json={"data": [{"id_orbit_origin": 100, "id_orbit_destination": 999, "distance": 1.0}]},
        ),
    )
    respx.get(f"{BASE}/jump_points/").mock(return_value=httpx.Response(200, json={"data": []}))

    distances = await source.fetch_distances()

    assert distances == []


@respx.mock
async def test_fetch_distances_handles_jump_points_error(source: UexDataSource) -> None:
    """jump_points 500 is tolerated — produces empty jump point list."""
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    await source.fetch_locations()

    respx.get(f"{BASE}/orbits_distances/", params={"id_star_system": 68}).mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    respx.get(f"{BASE}/jump_points/").mock(return_value=httpx.Response(500))

    distances = await source.fetch_distances()

    assert distances == []


@respx.mock
async def test_fetch_distances_skips_unknown_station_in_jump_points(source: UexDataSource) -> None:
    """Jump point entries referencing unknown station IDs are skipped."""
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    respx.get(f"{BASE}/space_stations/").mock(
        return_value=httpx.Response(
            200, json={"data": [{"id": 200, "name": "Gate A", "is_jump_point": 1, "id_orbit": 0}]}
        )
    )
    await source.fetch_locations()

    respx.get(f"{BASE}/orbits_distances/", params={"id_star_system": 68}).mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    respx.get(f"{BASE}/jump_points/").mock(
        return_value=httpx.Response(200, json={"data": [{"id_origin": 200, "id_destination": 999}]}),
    )

    distances = await source.fetch_distances()

    assert distances == []


@respx.mock
async def test_fetch_commodities_returns_empty_on_http_error(source: UexDataSource) -> None:
    respx.get(f"{BASE}/commodities/", params={"is_available": 1}).mock(return_value=httpx.Response(500))

    commodities = await source.fetch_commodities()

    assert commodities == []


# ------------------------------------------------------------------
# Retry
# ------------------------------------------------------------------


@respx.mock
async def test_retry_on_429(source: UexDataSource) -> None:
    route = respx.get(f"{BASE}/commodities/", params={"is_available": 1})
    route.side_effect = [
        httpx.Response(429),
        httpx.Response(
            200, json={"data": [{"id": 1, "name": "Gold", "kind": "Metal", "price_buy": 10, "price_sell": 12}]}
        ),
    ]

    commodities = await source.fetch_commodities()

    assert len(commodities) == 1
    assert commodities[0].name == "Gold"
    assert route.call_count == 2


@respx.mock
async def test_http_error_raises(source: UexDataSource) -> None:
    respx.get(f"{BASE}/vehicles/", params={"is_spaceship": 1}).mock(return_value=httpx.Response(500))

    ships = await source.fetch_ships()

    # Graceful degradation: returns empty on non-retryable error.
    assert ships == []


# ------------------------------------------------------------------
# Hauling order heuristic
# ------------------------------------------------------------------


def test_build_hauling_orders_non_hauling_returns_empty() -> None:
    orders = UexDataSource._build_hauling_orders(
        {"name": "Kill Target", "description": "Eliminate the pirate"}, "bounty"
    )
    assert orders == []


def test_is_hauling_contract_by_type() -> None:
    assert UexDataSource._is_hauling_contract("delivery", {}) is True
    assert UexDataSource._is_hauling_contract("hauling", {}) is True
    assert UexDataSource._is_hauling_contract("haul", {}) is True
    assert UexDataSource._is_hauling_contract("bounty", {}) is False
    assert UexDataSource._is_hauling_contract("mission", {}) is False


def test_is_hauling_contract_by_faction() -> None:
    assert UexDataSource._is_hauling_contract("mission", {"faction": "Ling Family"}) is True
    assert UexDataSource._is_hauling_contract("mission", {"faction": "Red Wind Linehaul"}) is True
    assert UexDataSource._is_hauling_contract("mission", {"faction": "Covalex"}) is True
    assert UexDataSource._is_hauling_contract("mission", {"faction": "COVALEX"}) is True
    assert UexDataSource._is_hauling_contract("mission", {"faction": "Hurston Security"}) is False


def test_build_hauling_orders_delivery_with_full_description() -> None:
    orders = UexDataSource._build_hauling_orders(
        {"name": "Cargo Run", "description": "Deliver 50 SCU of Titanium from Area18 to Lorville"},
        "delivery",
    )
    assert len(orders) == 1
    ho = orders[0]
    assert ho.commodity_name == "Titanium"
    assert ho.scu == 50
    assert ho.box_size_scu == 16
    assert ho.pickup_location_name == "Area18"
    assert ho.delivery_location_name == "Lorville"


def test_build_hauling_orders_no_description_returns_empty() -> None:
    orders = UexDataSource._build_hauling_orders({"name": "Delivery Job", "description": ""}, "delivery")
    assert orders == []


def test_build_hauling_orders_small_scu_box_equals_scu() -> None:
    orders = UexDataSource._build_hauling_orders(
        {"name": "Small Run", "description": "Deliver 4 SCU of Gold from A to B"},
        "delivery",
    )
    assert len(orders) == 1
    assert orders[0].box_size_scu == 4


def test_build_hauling_orders_large_scu_box_32() -> None:
    orders = UexDataSource._build_hauling_orders(
        {"name": "Big Haul", "description": "Transport 200 SCU of Scrap from Port Olisar to Levski"},
        "delivery",
    )
    assert len(orders) == 1
    assert orders[0].box_size_scu == 32
    assert orders[0].scu == 200


def test_build_hauling_orders_no_scu_but_commodity() -> None:
    orders = UexDataSource._build_hauling_orders(
        {"name": "Supply Run", "description": "Deliver Medical Supplies from CRU-L1 to Lorville"},
        "delivery",
    )
    assert len(orders) == 1
    assert orders[0].commodity_name == "Medical Supplies"
    assert orders[0].scu == 0
    assert orders[0].box_size_scu == 1


def test_default_box_size_boundaries() -> None:
    assert UexDataSource._default_box_size(0) == 1
    assert UexDataSource._default_box_size(1) == 1
    assert UexDataSource._default_box_size(8) == 8
    assert UexDataSource._default_box_size(9) == 8
    assert UexDataSource._default_box_size(32) == 8
    assert UexDataSource._default_box_size(33) == 16
    assert UexDataSource._default_box_size(96) == 16
    assert UexDataSource._default_box_size(97) == 32


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


def _stub_all_location_endpoints() -> None:
    """Stub ALL location endpoints with empty data so tests can override specific ones."""
    for endpoint, _ in [
        ("star_systems", None),
        ("planets", None),
        ("moons", None),
        ("orbits", None),
        ("cities", None),
        ("space_stations", None),
        ("outposts", None),
        ("poi", None),
    ]:
        kwargs = {}
        if endpoint == "star_systems":
            kwargs["params"] = {"is_available": 1}
        respx.get(f"{BASE}/{endpoint}/", **kwargs).mock(return_value=httpx.Response(200, json={"data": []}))


def _find(locations: list[Location], name: str) -> Location | None:
    return next((loc for loc in locations if loc.name == name), None)
