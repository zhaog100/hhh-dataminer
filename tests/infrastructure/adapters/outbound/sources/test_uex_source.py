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
async def test_fetch_locations_maps_orbits_lagrange(source: UexDataSource) -> None:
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

    l1 = _find(locations, "HUR-L1")
    assert l1 is not None
    assert l1.type == "lagrange_point"

    star = _find(locations, "Stanton Star")
    assert star is not None
    assert star.type == "star"


@respx.mock
async def test_fetch_locations_maps_terminals(source: UexDataSource) -> None:
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    respx.get(f"{BASE}/cities/").mock(
        return_value=httpx.Response(200, json={"data": [{"id": 30, "name": "Lorville", "id_planet": 0}]})
    )
    respx.get(f"{BASE}/terminals/").mock(
        return_value=httpx.Response(
            200, json={"data": [{"id": 50, "name": "TDD Lorville", "id_city": 30, "type": "commodity"}]}
        )
    )

    locations = await source.fetch_locations()

    tdd = _find(locations, "TDD Lorville")
    assert tdd is not None
    assert tdd.type == "terminal"
    assert tdd.parent_id == "uex:location:Lorville"


@respx.mock
async def test_fetch_locations_maps_poi(source: UexDataSource) -> None:
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    respx.get(f"{BASE}/moons/").mock(
        return_value=httpx.Response(200, json={"data": [{"id": 10, "name": "Arial", "id_planet": 0}]})
    )
    respx.get(f"{BASE}/poi/").mock(
        return_value=httpx.Response(200, json={"data": [{"id": 99, "name": "Cave Alpha", "id_moon": 10}]})
    )

    locations = await source.fetch_locations()

    poi = _find(locations, "Cave Alpha")
    assert poi is not None
    assert poi.type == "poi"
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
            json={"data": [{"id": 200, "name": "Stanton-Pyro Gate", "is_jump_point": 1, "id_orbit": 100}]},
        ),
    )

    locations = await source.fetch_locations()

    gate = _find(locations, "Stanton-Pyro Gate")
    assert gate is not None
    assert gate.type == "gateway"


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
    respx.get(f"{BASE}/orbits/").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {"id": 100, "name": "HUR-L1", "is_lagrange": 1, "id_star_system": 68},
                    {"id": 101, "name": "CRU-L1", "is_lagrange": 1, "id_star_system": 68},
                ]
            },
        ),
    )
    await source.fetch_locations()

    respx.get(f"{BASE}/orbits_distances/", params={"id_star_system": 68}).mock(
        return_value=httpx.Response(
            200,
            json={"data": [{"id_orbit_origin": 100, "id_orbit_destination": 101, "distance": 1.5}]},
        ),
    )
    respx.get(f"{BASE}/jump_points/").mock(return_value=httpx.Response(200, json={"data": []}))

    distances = await source.fetch_distances()

    assert len(distances) == 1
    d = distances[0]
    assert d.distance == 1_500_000_000  # 1.5 Gm → meters
    assert d.from_id == "uex:location:HUR-L1"
    assert d.to_id == "uex:location:CRU-L1"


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


# ------------------------------------------------------------------
# fetch_contracts
# ------------------------------------------------------------------


@respx.mock
async def test_fetch_contracts_maps_fields(source: UexDataSource) -> None:
    respx.get(f"{BASE}/contracts/", params={"is_available": 1}).mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": 1,
                        "name": "Cargo Delivery Run",
                        "description": "Deliver 30 SCU of Laranite from Port Olisar to Lorville",
                        "payout": 15000,
                        "faction": "UEE",
                        "collateral": 5000,
                    }
                ]
            },
        ),
    )

    contracts = await source.fetch_contracts()

    assert len(contracts) == 1
    c = contracts[0]
    assert c.title == "Cargo Delivery Run"
    assert c.reward_uec == 15000.0
    assert c.id == "uex:contract:1"
    assert c.description == "Deliver 30 SCU of Laranite from Port Olisar to Lorville"
    assert c.faction == "UEE"
    assert c.collateral_uec == 5000.0
    assert c.type == "delivery"
    assert len(c.hauling_orders) == 1
    ho = c.hauling_orders[0]
    assert ho.commodity_name == "Laranite"
    assert ho.scu == 30
    assert ho.box_size_scu == 8
    assert ho.pickup_location_name == "Port Olisar"
    assert ho.delivery_location_name == "Lorville"


@respx.mock
async def test_fetch_contracts_filters_non_hauling(source: UexDataSource) -> None:
    """Only hauling-related contracts are relevant for HHH — others are excluded."""
    respx.get(f"{BASE}/contracts/", params={"is_available": 1}).mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {"id": 1, "name": "Bounty: Kill Target", "description": "", "payout": 5000},
                    {"id": 2, "name": "Deliver Cargo", "description": "", "payout": 3000},
                    {"id": 3, "name": "Investigate Wreck", "description": "search the wreck site", "payout": 2000},
                    {"id": 4, "name": "Defend Outpost", "description": "", "payout": 8000},
                    {"id": 5, "name": "Special Op", "description": "classified mission", "payout": 10000},
                ]
            },
        ),
    )

    contracts = await source.fetch_contracts()

    assert len(contracts) == 1
    assert contracts[0].title == "Deliver Cargo"
    assert contracts[0].type == "delivery"


@respx.mock
async def test_fetch_contracts_accepts_hauling_faction(source: UexDataSource) -> None:
    """Contracts from hauling factions are accepted regardless of classified type."""
    respx.get(f"{BASE}/contracts/", params={"is_available": 1}).mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {"id": 1, "name": "Priority Shipment", "description": "", "payout": 5000, "faction": "Ling Family"},
                    {
                        "id": 2,
                        "name": "Linehaul Route 7",
                        "description": "",
                        "payout": 8000,
                        "faction": "Red Wind Linehaul",
                    },
                    {"id": 3, "name": "Package Express", "description": "", "payout": 3000, "faction": "Covalex"},
                    {"id": 4, "name": "Guard Duty", "description": "", "payout": 6000, "faction": "Hurston Security"},
                ]
            },
        ),
    )

    contracts = await source.fetch_contracts()

    titles = {c.title for c in contracts}
    assert "Priority Shipment" in titles
    assert "Linehaul Route 7" in titles
    assert "Package Express" in titles
    assert "Guard Duty" not in titles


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
async def test_fetch_distances_skips_unknown_orbit_ids(source: UexDataSource) -> None:
    """Distance entries referencing unknown orbit IDs are skipped."""
    _stub_all_location_endpoints()
    respx.get(f"{BASE}/star_systems/", params={"is_available": 1}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": 68, "name": "Stanton"}]})
    )
    respx.get(f"{BASE}/orbits/").mock(
        return_value=httpx.Response(
            200, json={"data": [{"id": 100, "name": "HUR-L1", "is_lagrange": 1, "id_star_system": 68}]}
        )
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


@respx.mock
async def test_fetch_contracts_returns_empty_on_http_error(source: UexDataSource) -> None:
    respx.get(f"{BASE}/contracts/", params={"is_available": 1}).mock(return_value=httpx.Response(500))

    contracts = await source.fetch_contracts()

    assert contracts == []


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
        ("terminals", None),
        ("poi", None),
    ]:
        kwargs = {}
        if endpoint == "star_systems":
            kwargs["params"] = {"is_available": 1}
        respx.get(f"{BASE}/{endpoint}/", **kwargs).mock(return_value=httpx.Response(200, json={"data": []}))


def _find(locations: list[Location], name: str) -> Location | None:
    return next((loc for loc in locations if loc.name == name), None)
