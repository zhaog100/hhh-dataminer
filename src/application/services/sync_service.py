import asyncio
import logging
from dataclasses import dataclass

from src.application.ports.data_source_port import DataSourcePort
from src.application.ports.import_port import ImportPort
from src.application.services.merge_service import _SEMAPHORE_LIMIT, MergeService, MergeStrategy
from src.domain.models import EntityType
from src.domain.services.hierarchy_validator import HierarchyValidator

logger = logging.getLogger(__name__)

# Re-export so existing consumers can still import from here.
__all__ = ["MergeStrategy", "SyncResult", "SyncService", "_SEMAPHORE_LIMIT"]


@dataclass
class SyncResult:
    entity: str
    count: int


class SyncService:
    """Orchestrates the fetch → merge → import pipeline for all entity types."""

    def __init__(
        self,
        sources: list[DataSourcePort],
        import_adapter: ImportPort,
        hierarchy_validator: HierarchyValidator | None = None,
        merge_strategy: MergeStrategy = MergeStrategy.LAST_WRITE_WINS,
    ) -> None:
        self._merge = MergeService(sources=sources, strategy=merge_strategy)
        self._import = import_adapter
        self._hierarchy_validator = hierarchy_validator or HierarchyValidator()

    async def sync_all(self) -> list[SyncResult]:
        """Run a full sync for every entity type and return per-entity results.

        Locations are imported first because distances reference location IDs.
        The remaining four entity types are then fetched and imported in parallel.
        """
        locations_result = await self.sync_entity(EntityType.LOCATIONS)
        remaining = [e for e in EntityType if e != EntityType.LOCATIONS]
        other_results = await asyncio.gather(*[self.sync_entity(entity) for entity in remaining])
        return [locations_result] + list(other_results)

    async def sync_entity(self, entity: EntityType) -> SyncResult:
        """Fetch, merge, and import a single entity type."""
        match entity:
            case EntityType.LOCATIONS:
                count = await self._sync_locations()
            case EntityType.DISTANCES:
                count = await self._sync_distances()
            case EntityType.SHIPS:
                count = await self._sync_ships()
            case EntityType.COMMODITIES:
                count = await self._sync_commodities()
            case EntityType.CONTRACTS:
                count = await self._sync_contracts()
        return SyncResult(entity=entity.value, count=count)

    # ------------------------------------------------------------------
    # Private helpers — one per entity type
    # ------------------------------------------------------------------

    async def _sync_locations(self) -> int:
        locations = await self._merge.merge_locations()
        count = await self._import.import_locations(locations)

        report = self._hierarchy_validator.validate(locations)
        if report.is_valid:
            logger.info("✅ Hierarchy valid (%d locations)", report.total_locations)
        else:
            logger.warning(
                "⚠️ Hierarchy issues found: %d errors, %d warnings",
                len(report.errors),
                len(report.warnings),
            )
            for issue in report.issues:
                logger.log(
                    logging.ERROR if issue.severity == "ERROR" else logging.WARNING,
                    "  - [%s] %s: %s",
                    issue.severity,
                    issue.rule,
                    issue.message,
                )

        return count

    async def _sync_distances(self) -> int:
        distances = await self._merge.merge_distances()
        return await self._import.import_distances(distances)

    async def _sync_ships(self) -> int:
        ships = await self._merge.merge_ships()
        return await self._import.import_ships(ships)

    async def _sync_commodities(self) -> int:
        commodities = await self._merge.merge_commodities()
        return await self._import.import_commodities(commodities)

    async def _sync_contracts(self) -> int:
        contracts = await self._merge.merge_contracts()
        return await self._import.import_contracts(contracts)
