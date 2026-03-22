"""Unit tests for MergeService."""

import asyncio
import time

import pytest

from src.application.ports.data_source_port import DataSourcePort
from src.application.services.merge_service import MergeService, MergeStrategy
from src.domain.models import Commodity, Contract, Distance, Location, Ship

# ---------------------------------------------------------------------------
# Stub adapters
# ---------------------------------------------------------------------------


class _StubSource(DataSourcePort):
    """Stub DataSourcePort that returns configurable test data."""

    def __init__(
        self,
        source_name: str = "stub",
        locations: list[Location] | None = None,
        distances: list[Distance] | None = None,
        ships: list[Ship] | None = None,
        commodities: list[Commodity] | None = None,
        contracts: list[Contract] | None = None,
    ) -> None:
        self._name = source_name
        self._locations = locations or []
        self._distances = distances or []
        self._ships = ships or []
        self._commodities = commodities or []
        self._contracts = contracts or []

    @property
    def name(self) -> str:
        return self._name

    async def fetch_locations(self) -> list[Location]:
        return self._locations

    async def fetch_distances(self) -> list[Distance]:
        return self._distances

    async def fetch_ships(self) -> list[Ship]:
        return self._ships

    async def fetch_commodities(self) -> list[Commodity]:
        return self._commodities

    async def fetch_contracts(self) -> list[Contract]:
        return self._contracts


class _FailingSource(DataSourcePort):
    """DataSourcePort that raises on every fetch — simulates missing configuration."""

    @property
    def name(self) -> str:
        return "failing"

    async def fetch_locations(self) -> list[Location]:
        raise RuntimeError("Missing config")

    async def fetch_distances(self) -> list[Distance]:
        raise RuntimeError("Missing config")

    async def fetch_ships(self) -> list[Ship]:
        raise RuntimeError("Missing config")

    async def fetch_commodities(self) -> list[Commodity]:
        raise RuntimeError("Missing config")

    async def fetch_contracts(self) -> list[Contract]:
        raise RuntimeError("Missing config")


# ---------------------------------------------------------------------------
# Location merge tests — key: (name, parent_id)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_merge_locations_no_sources() -> None:
    service = MergeService(sources=[])
    result = await service.merge_locations()
    assert result == []


@pytest.mark.asyncio
async def test_merge_locations_single_source() -> None:
    loc = Location(id="loc1", name="Hurston", type="planet", system="Stanton")
    service = MergeService(sources=[_StubSource(locations=[loc])])

    result = await service.merge_locations()

    assert result == [loc]


@pytest.mark.asyncio
async def test_merge_locations_two_sources_no_conflict() -> None:
    loc_a = Location(id="loc1", name="Hurston", type="planet", system="Stanton")
    loc_b = Location(id="loc2", name="Microtech", type="planet", system="Stanton")
    service = MergeService(sources=[_StubSource(locations=[loc_a]), _StubSource(locations=[loc_b])])

    result = await service.merge_locations()

    assert len(result) == 2
    assert set(r.name for r in result) == {"Hurston", "Microtech"}


@pytest.mark.asyncio
async def test_merge_locations_conflict_last_write_wins() -> None:
    """With LAST_WRITE_WINS strategy, the second source overrides the first for same key."""
    loc_v1 = Location(id="loc1", name="Lorville", type="city", parent_id="hurston")
    loc_v2 = Location(id="loc2", name="Lorville", type="landing_zone", parent_id="hurston")
    service = MergeService(
        sources=[_StubSource(locations=[loc_v1]), _StubSource(locations=[loc_v2])],
        strategy=MergeStrategy.LAST_WRITE_WINS,
    )

    result = await service.merge_locations()

    assert len(result) == 1
    assert result[0] == loc_v2


@pytest.mark.asyncio
async def test_merge_locations_conflict_priority() -> None:
    """With PRIORITY strategy, the first source wins for same key."""
    loc_v1 = Location(id="loc1", name="Lorville", type="city", parent_id="hurston")
    loc_v2 = Location(id="loc2", name="Lorville", type="landing_zone", parent_id="hurston")
    service = MergeService(
        sources=[_StubSource(locations=[loc_v1]), _StubSource(locations=[loc_v2])],
        strategy=MergeStrategy.PRIORITY,
    )

    result = await service.merge_locations()

    assert len(result) == 1
    assert result[0] == loc_v1


@pytest.mark.asyncio
async def test_merge_locations_different_parents_not_merged() -> None:
    """Same name under different parents should NOT be merged."""
    loc_a = Location(id="loc1", name="Station", type="station", parent_id="hurston")
    loc_b = Location(id="loc2", name="Station", type="station", parent_id="microtech")
    service = MergeService(sources=[_StubSource(locations=[loc_a]), _StubSource(locations=[loc_b])])

    result = await service.merge_locations()

    assert len(result) == 2


# ---------------------------------------------------------------------------
# Distance merge tests — key: (from_id, to_id)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_merge_distances_conflict_last_write_wins() -> None:
    dist_v1 = Distance(from_id="a", to_id="b", distance=100)
    dist_v2 = Distance(from_id="a", to_id="b", distance=200)
    service = MergeService(
        sources=[_StubSource(distances=[dist_v1]), _StubSource(distances=[dist_v2])],
        strategy=MergeStrategy.LAST_WRITE_WINS,
    )

    result = await service.merge_distances()

    assert len(result) == 1
    assert result[0].distance == 200


@pytest.mark.asyncio
async def test_merge_distances_conflict_priority() -> None:
    dist_v1 = Distance(from_id="a", to_id="b", distance=100)
    dist_v2 = Distance(from_id="a", to_id="b", distance=200)
    service = MergeService(
        sources=[_StubSource(distances=[dist_v1]), _StubSource(distances=[dist_v2])],
        strategy=MergeStrategy.PRIORITY,
    )

    result = await service.merge_distances()

    assert len(result) == 1
    assert result[0].distance == 100


@pytest.mark.asyncio
async def test_merge_distances_different_pairs_not_merged() -> None:
    dist_ab = Distance(from_id="a", to_id="b", distance=100)
    dist_ac = Distance(from_id="a", to_id="c", distance=300)
    service = MergeService(sources=[_StubSource(distances=[dist_ab]), _StubSource(distances=[dist_ac])])

    result = await service.merge_distances()

    assert len(result) == 2


# ---------------------------------------------------------------------------
# Ship merge tests — key: (name, manufacturer)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_merge_ships_conflict_last_write_wins() -> None:
    ship_v1 = Ship(id="s1", name="Caterpillar", manufacturer="Drake", cargo_scu=500.0)
    ship_v2 = Ship(id="s2", name="Caterpillar", manufacturer="Drake", cargo_scu=576.0)
    service = MergeService(
        sources=[_StubSource(ships=[ship_v1]), _StubSource(ships=[ship_v2])],
        strategy=MergeStrategy.LAST_WRITE_WINS,
    )

    result = await service.merge_ships()

    assert len(result) == 1
    assert result[0].cargo_scu == 576.0


@pytest.mark.asyncio
async def test_merge_ships_conflict_priority() -> None:
    ship_v1 = Ship(id="s1", name="Caterpillar", manufacturer="Drake", cargo_scu=500.0)
    ship_v2 = Ship(id="s2", name="Caterpillar", manufacturer="Drake", cargo_scu=576.0)
    service = MergeService(
        sources=[_StubSource(ships=[ship_v1]), _StubSource(ships=[ship_v2])],
        strategy=MergeStrategy.PRIORITY,
    )

    result = await service.merge_ships()

    assert len(result) == 1
    assert result[0].cargo_scu == 500.0


@pytest.mark.asyncio
async def test_merge_ships_different_manufacturers_not_merged() -> None:
    """Same name but different manufacturer → different ships."""
    ship_a = Ship(id="s1", name="Freelancer", manufacturer="MISC", cargo_scu=66.0)
    ship_b = Ship(id="s2", name="Freelancer", manufacturer="OtherCorp", cargo_scu=100.0)
    service = MergeService(sources=[_StubSource(ships=[ship_a]), _StubSource(ships=[ship_b])])

    result = await service.merge_ships()

    assert len(result) == 2


# ---------------------------------------------------------------------------
# Commodity merge tests — key: name
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_merge_commodities_conflict_last_write_wins() -> None:
    c_v1 = Commodity(id="c1", name="Agricium", category="Metal", price_buy=800.0, price_sell=850.0)
    c_v2 = Commodity(id="c2", name="Agricium", category="Metal", price_buy=875.0, price_sell=920.0)
    service = MergeService(
        sources=[_StubSource(commodities=[c_v1]), _StubSource(commodities=[c_v2])],
        strategy=MergeStrategy.LAST_WRITE_WINS,
    )

    result = await service.merge_commodities()

    assert len(result) == 1
    assert result[0].price_buy == 875.0


@pytest.mark.asyncio
async def test_merge_commodities_conflict_priority() -> None:
    c_v1 = Commodity(id="c1", name="Agricium", category="Metal", price_buy=800.0, price_sell=850.0)
    c_v2 = Commodity(id="c2", name="Agricium", category="Metal", price_buy=875.0, price_sell=920.0)
    service = MergeService(
        sources=[_StubSource(commodities=[c_v1]), _StubSource(commodities=[c_v2])],
        strategy=MergeStrategy.PRIORITY,
    )

    result = await service.merge_commodities()

    assert len(result) == 1
    assert result[0].price_buy == 800.0


# ---------------------------------------------------------------------------
# Contract merge tests — key: title
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_merge_contracts_conflict_last_write_wins() -> None:
    ct_v1 = Contract(id="ct1", title="Haul medical supplies", type="hauling", reward_uec=20_000.0)
    ct_v2 = Contract(id="ct2", title="Haul medical supplies", type="hauling", reward_uec=25_000.0)
    service = MergeService(
        sources=[_StubSource(contracts=[ct_v1]), _StubSource(contracts=[ct_v2])],
        strategy=MergeStrategy.LAST_WRITE_WINS,
    )

    result = await service.merge_contracts()

    assert len(result) == 1
    assert result[0].reward_uec == 25_000.0


@pytest.mark.asyncio
async def test_merge_contracts_conflict_priority() -> None:
    ct_v1 = Contract(id="ct1", title="Haul medical supplies", type="hauling", reward_uec=20_000.0)
    ct_v2 = Contract(id="ct2", title="Haul medical supplies", type="hauling", reward_uec=25_000.0)
    service = MergeService(
        sources=[_StubSource(contracts=[ct_v1]), _StubSource(contracts=[ct_v2])],
        strategy=MergeStrategy.PRIORITY,
    )

    result = await service.merge_contracts()

    assert len(result) == 1
    assert result[0].reward_uec == 20_000.0


# ---------------------------------------------------------------------------
# Graceful skip of failing adapters
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_failing_adapter_is_skipped_gracefully() -> None:
    """An adapter that raises should be skipped; data from healthy adapters is still merged."""
    loc = Location(id="loc1", name="Hurston", type="planet")
    healthy = _StubSource(locations=[loc])
    broken = _FailingSource()
    service = MergeService(sources=[broken, healthy])

    result = await service.merge_locations()

    assert result == [loc]


@pytest.mark.asyncio
async def test_all_adapters_failing_returns_empty() -> None:
    """When every adapter fails, the result is an empty list."""
    service = MergeService(sources=[_FailingSource(), _FailingSource()])

    result = await service.merge_ships()

    assert result == []


# ---------------------------------------------------------------------------
# Three-source merge
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_merge_three_sources_last_write_wins() -> None:
    """Third source should override earlier sources for the same key."""
    s1 = Ship(id="x1", name="Hull C", manufacturer="MISC", cargo_scu=4_000.0)
    s2 = Ship(id="x2", name="Hull C", manufacturer="MISC", cargo_scu=4_500.0)
    s3 = Ship(id="x3", name="Hull C", manufacturer="MISC", cargo_scu=4_608.0)
    service = MergeService(
        sources=[_StubSource(ships=[s1]), _StubSource(ships=[s2]), _StubSource(ships=[s3])],
        strategy=MergeStrategy.LAST_WRITE_WINS,
    )

    result = await service.merge_ships()

    assert len(result) == 1
    assert result[0].cargo_scu == 4_608.0


@pytest.mark.asyncio
async def test_merge_three_sources_priority() -> None:
    """First source should win in priority mode."""
    s1 = Ship(id="x1", name="Hull C", manufacturer="MISC", cargo_scu=4_000.0)
    s2 = Ship(id="x2", name="Hull C", manufacturer="MISC", cargo_scu=4_500.0)
    s3 = Ship(id="x3", name="Hull C", manufacturer="MISC", cargo_scu=4_608.0)
    service = MergeService(
        sources=[_StubSource(ships=[s1]), _StubSource(ships=[s2]), _StubSource(ships=[s3])],
        strategy=MergeStrategy.PRIORITY,
    )

    result = await service.merge_ships()

    assert len(result) == 1
    assert result[0].cargo_scu == 4_000.0


# ---------------------------------------------------------------------------
# Parallel fetch
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sources_fetched_in_parallel() -> None:
    """All sources should be fetched concurrently, not sequentially."""
    delay = 0.05  # 50 ms per fetch

    class _SlowSource(_StubSource):
        async def fetch_ships(self) -> list[Ship]:
            await asyncio.sleep(delay)
            return self._ships

    ship1 = Ship(id="s1", name="Caterpillar", manufacturer="Drake", cargo_scu=576.0)
    ship2 = Ship(id="s2", name="Hull C", manufacturer="MISC", cargo_scu=4_608.0)
    service = MergeService(sources=[_SlowSource(ships=[ship1]), _SlowSource(ships=[ship2])])

    start = time.monotonic()
    result = await service.merge_ships()
    elapsed = time.monotonic() - start

    assert elapsed < delay * 1.8, f"Expected parallel fetch (~{delay}s) but took {elapsed:.3f}s"
    assert len(result) == 2


# ---------------------------------------------------------------------------
# Mixed: some sources fail, some succeed, conflict resolution still works
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_merge_with_partial_failure_and_conflict() -> None:
    """A failing adapter is skipped; remaining adapters still conflict-resolve correctly."""
    ship_a = Ship(id="s1", name="Caterpillar", manufacturer="Drake", cargo_scu=500.0)
    ship_b = Ship(id="s2", name="Caterpillar", manufacturer="Drake", cargo_scu=576.0)
    service = MergeService(
        sources=[
            _StubSource(ships=[ship_a]),
            _FailingSource(),
            _StubSource(ships=[ship_b]),
        ],
        strategy=MergeStrategy.LAST_WRITE_WINS,
    )

    result = await service.merge_ships()

    assert len(result) == 1
    assert result[0].cargo_scu == 576.0
