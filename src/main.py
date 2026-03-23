import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import opyoid
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from hexadian_auth_common.fastapi import JWTAuthDependency, _stub_jwt_auth, register_exception_handlers
from hhh_events import ensure_events_indexes

from src.application.services.sync_service import SyncService
from src.infrastructure.adapters.inbound.api.router import create_router
from src.infrastructure.config.dependencies import AppModule
from src.infrastructure.config.settings import Settings


def create_app() -> FastAPI:
    """FastAPI application factory."""
    module = AppModule()
    injector = opyoid.Injector([module])
    settings = injector.inject(Settings)

    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-5s [%(name)s] %(message)s",
    )

    sync_service = injector.inject(SyncService)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
        if module._events:
            await ensure_events_indexes(module._events.events_collection)
        yield
        if module._events:
            module._events.close()

    app = FastAPI(
        title="hhh-dataminer",
        description="Game data mining and import orchestration for H³",
        lifespan=lifespan,
    )

    register_exception_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    jwt_auth = JWTAuthDependency(secret=settings.jwt_secret)
    app.dependency_overrides[_stub_jwt_auth] = jwt_auth

    app.include_router(create_router(sync_service))

    return app


app = create_app()

if __name__ == "__main__":  # pragma: no cover
    uvicorn.run("src.main:app", host="0.0.0.0", port=8008, reload=True)
