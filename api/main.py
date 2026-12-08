"""The FastAPI app: health endpoints and the participant routes."""

import asyncio
import logging
import secrets
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from api.cleanup import cleanup_loop
from api.db import make_engine
from api.demo_dataset import start_background_load
from api.errors import CodedHTTPException, coded_http_exception_handler
from api.middleware import BodySizeLimitMiddleware
from api.ratelimit import SlidingWindowLimiter
from api.routes_agent import router as agent_router
from api.routes_dashboard import router as dashboard_router
from api.routes_participant import router as participant_router
from api.routes_power import router as power_router
from api.routes_studies import router as studies_router
from api.settings import Settings
from api.startup import wait_for_database
from api.studies import StudyLoadError, load_studies

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    clock: Callable[[], datetime] | None = None,
    session_seed: Callable[[], int] | None = None,
) -> FastAPI:
    # Taking settings as an argument lets tests build an app with their own database.
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Old demo data is deleted at startup and then periodically (api/cleanup.py).
        task = asyncio.create_task(cleanup_loop(app, settings.demo_cleanup_interval_minutes * 60))
        # The shared demo dataset is loaded in the background, after the app accepts requests.
        load_task = start_background_load(app)
        try:
            yield
        finally:
            task.cancel()
            if load_task is not None:
                load_task.cancel()

    app = FastAPI(title="StudyRig API", version=settings.app_version, lifespan=lifespan)
    app.add_exception_handler(CodedHTTPException, coded_http_exception_handler)
    engine = make_engine(settings.database_url)
    # Shared with the routes through app.state. load_studies raises (so the app does not
    # start) if a configured study is invalid. The start rate limiter is per process.
    app.state.settings = settings
    app.state.engine = engine
    # The time source for response times. Only scripted tests and the demo dataset builder
    # pass their own (a virtual clock, so bots need not wait); the default is the real clock.
    app.state.clock = clock or (lambda: datetime.now(UTC))
    # The seed a new session is frozen with (it decides block and item order). Random unless
    # the demo dataset builder passes a seeded source, to make two builds identical.
    app.state.session_seed = session_seed or (lambda: secrets.randbits(62))
    # The database may still be starting (retried for DB_WAIT_SECONDS, then a clear error).
    # Only when studies are configured: with none, the app does not touch the database at start.
    if settings.study_config_list:
        wait_for_database(engine, settings.db_wait_seconds)
    app.state.studies = load_studies(settings, engine)
    if settings.researcher_token is None and any(
        s.config.mode == "live" for s in app.state.studies.values()
    ):
        logger.error(
            "a study is live but RESEARCHER_TOKEN is not set: the studies list refuses everyone"
        )
    live = any(s.config.mode == "live" for s in app.state.studies.values())
    if settings.completion_secret is None:
        if live:
            # Without it every completion code could be worked out from a copy of the database.
            raise StudyLoadError(
                "cannot start: a study is live but COMPLETION_SECRET is not set "
                "(at least 16 characters; see docs/deploy.md)"
            )
        logger.warning(
            "COMPLETION_SECRET is not set: completion codes are not protected (fine for a demo)"
        )
    app.state.start_limiter = SlidingWindowLimiter(window_seconds=3600)
    app.state.simulation_limiter = SlidingWindowLimiter(window_seconds=3600)
    app.state.read_limiter = SlidingWindowLimiter(window_seconds=3600)
    app.state.setup_cache = {}  # api/routes_dashboard.py: the Setup answer per config and files

    # Added before CORS so CORS is the outer layer and a 413 still gets CORS headers.
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_body_bytes)

    # Only the listed origins get CORS headers; with an empty list, none do.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
        # So the dashboard can read the name of the export file.
        expose_headers=["Content-Disposition"],
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "version": settings.app_version,
            "git_commit": settings.git_commit,
        }

    @app.get("/health/db", response_model=None)
    def health_db() -> dict[str, str] | JSONResponse:
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError:
            # The error text can contain the database URL, so it only goes to the
            # server log. The client gets a fixed message.
            logger.exception("Database health check failed")
            return JSONResponse(status_code=503, content={"db": "unavailable"})
        return {"db": "ok"}

    app.include_router(participant_router)
    app.include_router(studies_router)
    app.include_router(dashboard_router)
    app.include_router(power_router)
    app.include_router(agent_router)
    return app


app = create_app()
