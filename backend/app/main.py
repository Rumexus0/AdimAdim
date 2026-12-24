"""AdimAdim AI FastAPI application entrypoint."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import admin, chat, extract, feedback, health, history, solve, uploads
from app.config import get_settings, validate_production_settings
from app.db.session import get_session_factory, init_engine
from app.logging import get_logger, setup_logging
from app.pipeline.cleanup import run_cleanup_once
from app.security_middleware import SecurityShieldMiddleware

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    override = app.dependency_overrides.get(get_settings)
    settings = override() if override else get_settings()
    validate_production_settings(settings)
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    init_engine(settings.database_url)

    stop_event = asyncio.Event()

    async def _cleanup_loop() -> None:
        while not stop_event.is_set():
            try:
                db = get_session_factory()()
                try:
                    run_cleanup_once(db)
                finally:
                    db.close()
            except Exception:
                log.exception("Background privacy cleanup failed")
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=settings.cleanup_interval_seconds)
            except asyncio.TimeoutError:
                pass

    task = asyncio.create_task(_cleanup_loop())
    try:
        yield
    finally:
        stop_event.set()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


def create_app() -> FastAPI:
    app = FastAPI(
        title="AdimAdim AI Backend",
        version="0.2.0",
        lifespan=lifespan,
        docs_url=None if get_settings().env.lower() == "production" else "/docs",
        redoc_url=None,
        openapi_url=None if get_settings().env.lower() == "production" else "/openapi.json",
    )
    app.add_middleware(
        SecurityShieldMiddleware,
        settings_getter=lambda: app.dependency_overrides.get(get_settings, get_settings)(),
    )
    app.include_router(health.router)
    app.include_router(uploads.router)
    app.include_router(extract.router)
    app.include_router(solve.router)
    app.include_router(chat.router)
    app.include_router(feedback.router)
    app.include_router(history.router)
    app.include_router(admin.router)
    return app


app = create_app()
