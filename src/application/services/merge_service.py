"""Multi-source merge engine for game data.

Collects data from all registered :class:`DataSourcePort` adapters, merges
results by entity upsert key, and returns a single deduplicated dataset per
entity type.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Coroutine, Hashable
from enum import StrEnum
from typing import Any, TypeVar

from src.application.ports.data_source_port import DataSourcePort
from src.domain.models import Commodity, Contract, Distance, Location, Ship

logger = logging.getLogger(__name__)

_T = TypeVar("_T")
_SEMAPHORE_LIMIT = 5


class MergeStrategy(StrEnum):
    """Controls how conflicts are resolved when multiple sources provide the same entity."""

    LAST_WRITE_WINS = "last_write_wins"
    PRIORITY = "priority"


class MergeService:
    """Collects data from all registered DataSourcePort adapters and merges by entity upsert key.

    Adapters that raise during fetch are gracefully skipped (logged, not re-raised).

    Merge keys per entity type:
      - Location: ``(name, parent_id)``
      - Distance: ``(from_id, to_id)``
      - Ship: ``(name, manufacturer)``
      - Commodity: ``name``
      - Contract: ``title``
    """

    def __init__(
        self,
        sources: list[DataSourcePort],
        strategy: MergeStrategy = MergeStrategy.LAST_WRITE_WINS,
    ) -> None:
        self._sources = sources
        self._strategy = strategy
        # One semaphore per source adapter to cap concurrent requests per upstream API.
        self._semaphores: dict[int, asyncio.Semaphore] = {
            id(source): asyncio.Semaphore(_SEMAPHORE_LIMIT) for source in sources
        }

    # ------------------------------------------------------------------
    # Public merge methods — one per entity type
    # ------------------------------------------------------------------

    async def merge_locations(self) -> list[Location]:
        return await self._fetch_and_merge(
            fetch=lambda source: source.fetch_locations(),
            key=lambda loc: (loc.name, loc.parent_id),
        )

    async def merge_distances(self) -> list[Distance]:
        return await self._fetch_and_merge(
            fetch=lambda source: source.fetch_distances(),
            key=lambda d: (d.from_id, d.to_id),
        )

    async def merge_ships(self) -> list[Ship]:
        return await self._fetch_and_merge(
            fetch=lambda source: source.fetch_ships(),
            key=lambda ship: (ship.name, ship.manufacturer),
        )

    async def merge_commodities(self) -> list[Commodity]:
        return await self._fetch_and_merge(
            fetch=lambda source: source.fetch_commodities(),
            key=lambda c: c.name,
        )

    async def merge_contracts(self) -> list[Contract]:
        return await self._fetch_and_merge(
            fetch=lambda source: source.fetch_contracts(),
            key=lambda c: c.title,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _guarded(self, source: DataSourcePort, coro: Coroutine[Any, Any, _T]) -> _T:
        """Await *coro* while holding the per-source concurrency-limit semaphore."""
        async with self._semaphores[id(source)]:
            return await coro

    async def _fetch_and_merge(
        self,
        fetch: Callable[[DataSourcePort], Awaitable[list[_T]]],
        key: Callable[[_T], Hashable],
    ) -> list[_T]:
        all_results = await self._fetch_all(fetch)
        return self._merge(all_results, key)

    async def _fetch_all(
        self,
        fetch: Callable[[DataSourcePort], Awaitable[list[_T]]],
    ) -> list[list[_T]]:
        """Fetch from all sources concurrently, skipping any that fail."""

        async def _safe_fetch(source: DataSourcePort) -> list[_T]:
            try:
                return await self._guarded(source, fetch(source))
            except Exception:
                logger.warning(
                    "Skipping source %s: fetch failed",
                    type(source).__name__,
                    exc_info=True,
                )
                return []

        return list(await asyncio.gather(*[_safe_fetch(s) for s in self._sources]))

    def _merge(
        self,
        all_results: list[list[_T]],
        key: Callable[[_T], Hashable],
    ) -> list[_T]:
        """Merge results from multiple sources using the configured strategy."""
        merged: dict[Hashable, _T] = {}
        if self._strategy == MergeStrategy.LAST_WRITE_WINS:
            for items in all_results:
                for item in items:
                    merged[key(item)] = item
        else:  # PRIORITY — first source wins
            for items in all_results:
                for item in items:
                    k = key(item)
                    if k not in merged:
                        merged[k] = item
        return list(merged.values())
