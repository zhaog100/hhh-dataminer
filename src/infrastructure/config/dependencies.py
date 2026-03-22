import httpx
import opyoid
from hhh_events import EventPublisher
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorCollection

from src.application.ports.import_port import ImportPort
from src.application.services.merge_service import MergeStrategy
from src.application.services.sync_service import SyncService
from src.domain.services.hierarchy_validator import HierarchyValidator
from src.infrastructure.adapters.outbound.hhh.hhh_import_adapter import HhhImportAdapter
from src.infrastructure.adapters.outbound.sources.uex_source import UexDataSource
from src.infrastructure.config.settings import Settings


class AppModule(opyoid.Module):
    """opyoid DI module — binds all application components."""

    def configure(self) -> None:
        settings = Settings()
        self.bind(Settings, to_instance=settings)
        self.bind(httpx.AsyncClient, to_instance=httpx.AsyncClient())

        # Events infrastructure (MongoDB Change Streams)
        events_client = AsyncIOMotorClient(settings.events_mongo_uri)
        events_db = events_client[settings.events_db]
        events_collection = events_db["events"]
        self.bind(AsyncIOMotorClient, to_instance=events_client)
        self.bind(AsyncIOMotorCollection, to_instance=events_collection)
        self.bind(EventPublisher, to_instance=EventPublisher(events_collection))

        self.bind(HhhImportAdapter, scope=opyoid.SingletonScope)
        self.bind(ImportPort, to_class=HhhImportAdapter, scope=opyoid.SingletonScope)
        self.bind(HierarchyValidator, scope=opyoid.SingletonScope)
        self.bind(UexDataSource, scope=opyoid.SingletonScope)
        self.bind(SyncService, to_provider=_SyncServiceProvider, scope=opyoid.SingletonScope)


class _SyncServiceProvider(opyoid.Provider[SyncService]):
    """Provides a SyncService with all registered DataSourcePort adapters."""

    def __init__(
        self,
        import_adapter: ImportPort,
        hierarchy_validator: HierarchyValidator,
        uex_source: UexDataSource,
    ) -> None:
        self._import_adapter = import_adapter
        self._hierarchy_validator = hierarchy_validator
        self._uex_source = uex_source

    def get(self) -> SyncService:
        return SyncService(
            sources=[self._uex_source],
            import_adapter=self._import_adapter,
            hierarchy_validator=self._hierarchy_validator,
            merge_strategy=MergeStrategy.LAST_WRITE_WINS,
        )
