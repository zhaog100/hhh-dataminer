from dataclasses import asdict

from hhh_events import EventDocument, EventMode, EventPublisher

from src.application.ports.import_port import ImportPort
from src.domain.models import Commodity, Contract, Distance, Location, Ship


class HhhImportAdapter(ImportPort):
    """Publishes game data as events for downstream H³ services to consume."""

    def __init__(self, publisher: EventPublisher) -> None:
        self._publisher = publisher

    async def import_locations(self, locations: list[Location]) -> int:
        await self._publish("locations.bulk_import", locations)
        return len(locations)

    async def import_distances(self, distances: list[Distance]) -> int:
        await self._publish("distances.bulk_import", distances)
        return len(distances)

    async def import_ships(self, ships: list[Ship]) -> int:
        await self._publish("ships.bulk_import", ships)
        return len(ships)

    async def import_commodities(self, commodities: list[Commodity]) -> int:
        await self._publish("commodities.bulk_import", commodities)
        return len(commodities)

    async def import_contracts(self, contracts: list[Contract]) -> int:
        await self._publish("contracts.bulk_import", contracts)
        return len(contracts)

    async def _publish(self, event_type: str, items: list) -> None:
        event = EventDocument(
            type=event_type,
            source_service="dataminer",
            modified_ids=[getattr(item, "id", "") or "" for item in items],
            mode=EventMode.FULL_SYNC,
            metadata={"items": [asdict(item) for item in items]},
        )
        await self._publisher.publish(event)
