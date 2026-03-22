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
__all__ = ["MergeStrategy", "SourceInfo", "SyncResult", "SyncService", "_SEMAPHORE_LIMIT"]


@dataclass
class SyncResult:
    entity: str
    count: int


@dataclass
class SourceInfo:
    name: str
    available: bool


class SyncService:
    """Orchestrates the fetch → merge → import pipeline for all entity types."""

    def __init__(
        self,
        sources: list[DataSourcePort],
        import_adapter: ImportPort,
        hierarchy_validator: HierarchyValidator | None = None,
        merge_strategy: MergeStrategy = MergeStrategy.LAST_WRITE_WINS,
    ) -> None:
        self._sources = sources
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
        count = await self._sync_entity_with_merge(entity, self._merge)
        return SyncResult(entity=entity.value, count=count)

    def list_sources(self) -> list[SourceInfo]:
        """Return metadata about all configured data sources."""
        return [SourceInfo(name=source.name, available=True) for source in self._sources]

    async def sync_entity_from_source(self, entity: EntityType, source_name: str) -> SyncResult:
        """Fetch and import a single entity from a specific source (no merge)."""
        source = next((s for s in self._sources if s.name == source_name), None)
        if source is None:
            raise ValueError(f"Unknown source: {source_name}")

        single_merge = MergeService(sources=[source], strategy=MergeStrategy.LAST_WRITE_WINS)
        count = await self._sync_entity_with_merge(entity, single_merge)
        return SyncResult(entity=entity.value, count=count)

    # ------------------------------------------------------------------
    # Private helpers — one per entity type
    # ------------------------------------------------------------------

    async def _sync_entity_with_merge(self, entity: EntityType, merge: MergeService) -> int:
        """Sync a single entity using the given MergeService instance."""
        match entity:
            case EntityType.LOCATIONS:
                return await self._sync_locations(merge)
            case EntityType.DISTANCES:
                return await self._sync_distances(merge)
            case EntityType.SHIPS:
                return await self._sync_ships(merge)
            case EntityType.COMMODITIES:
                return await self._sync_commodities(merge)
            case EntityType.CONTRACTS:
                return await self._sync_contracts(merge)

    async def _sync_locations(self, merge: MergeService | None = None) -> int:
        merge = merge or self._merge
        locations = await merge.merge_locations()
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

    async def _sync_distances(self, merge: MergeService | None = None) -> int:
        merge = merge or self._merge
        distances = await merge.merge_distances()
        return await self._import.import_distances(distances)

    async def _sync_ships(self, merge: MergeService | None = None) -> int:
        merge = merge or self._merge
        ships = await merge.merge_ships()
        return await self._import.import_ships(ships)

    async def _sync_commodities(self, merge: MergeService | None = None) -> int:
        merge = merge or self._merge
        commodities = await merge.merge_commodities()
        return await self._import.import_commodities(commodities)

    async def _sync_contracts(self, merge: MergeService | None = None) -> int:
        merge = merge or self._merge
        contracts = await merge.merge_contracts()
        return await self._import.import_contracts(contracts)
