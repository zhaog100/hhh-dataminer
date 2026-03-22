"""Unit tests for HhhImportAdapter."""

from unittest.mock import AsyncMock

from hhh_events import EventDocument, EventMode

from src.domain.models import Commodity, Contract, Distance, Location, Ship
from src.infrastructure.adapters.outbound.hhh.hhh_import_adapter import HhhImportAdapter


def _make_adapter() -> tuple[HhhImportAdapter, AsyncMock]:
    publisher = AsyncMock()
    adapter = HhhImportAdapter(publisher=publisher)
    return adapter, publisher


async def test_import_locations_publishes_event() -> None:
    locs = [Location(id="loc1", name="Hurston", type="planet", system="Stanton")]
    adapter, publisher = _make_adapter()

    count = await adapter.import_locations(locs)

    assert count == 1
    publisher.publish.assert_awaited_once()
    event: EventDocument = publisher.publish.call_args[0][0]
    assert event.type == "locations.bulk_import"
    assert event.source_service == "dataminer"
    assert event.mode == EventMode.FULL_SYNC
    assert len(event.metadata["items"]) == 1


async def test_import_distances_publishes_event() -> None:
    dists = [Distance(from_id="loc1", to_id="loc2", distance=500)]
    adapter, publisher = _make_adapter()

    count = await adapter.import_distances(dists)

    assert count == 1
    publisher.publish.assert_awaited_once()
    event: EventDocument = publisher.publish.call_args[0][0]
    assert event.type == "distances.bulk_import"


async def test_import_ships_publishes_event() -> None:
    ships = [Ship(id="s1", name="Caterpillar", manufacturer="Drake", cargo_scu=576.0)]
    adapter, publisher = _make_adapter()

    count = await adapter.import_ships(ships)

    assert count == 1
    publisher.publish.assert_awaited_once()
    event: EventDocument = publisher.publish.call_args[0][0]
    assert event.type == "ships.bulk_import"


async def test_import_commodities_publishes_event() -> None:
    commodities = [Commodity(id="c1", name="Agricium", category="Metal", price_buy=875.0, price_sell=900.0)]
    adapter, publisher = _make_adapter()

    count = await adapter.import_commodities(commodities)

    assert count == 1
    publisher.publish.assert_awaited_once()
    event: EventDocument = publisher.publish.call_args[0][0]
    assert event.type == "commodities.bulk_import"


async def test_import_contracts_publishes_event() -> None:
    contracts = [Contract(id="ct1", title="Haul supplies", type="hauling", reward_uec=10_000.0)]
    adapter, publisher = _make_adapter()

    count = await adapter.import_contracts(contracts)

    assert count == 1
    publisher.publish.assert_awaited_once()
    event: EventDocument = publisher.publish.call_args[0][0]
    assert event.type == "contracts.bulk_import"
    assert event.metadata["items"][0]["title"] == "Haul supplies"


async def test_import_empty_list_returns_zero() -> None:
    adapter, publisher = _make_adapter()

    count = await adapter.import_locations([])

    assert count == 0
    publisher.publish.assert_awaited_once()


async def test_event_contains_modified_ids() -> None:
    locs = [
        Location(id="loc1", name="Hurston", type="planet"),
        Location(id="loc2", name="ArcCorp", type="planet"),
    ]
    adapter, publisher = _make_adapter()

    await adapter.import_locations(locs)

    event: EventDocument = publisher.publish.call_args[0][0]
    assert event.modified_ids == ["loc1", "loc2"]
