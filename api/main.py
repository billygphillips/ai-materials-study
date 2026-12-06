"""The FastAPI app: health endpoints only for now."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from api.db import make_engine
from api.settings import Settings

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    # Taking settings as an argument lets tests build an app with their own database.
    settings = settings or Settings()
    app = FastAPI(title="AI materials study API", version=settings.app_version)
    engine = make_engine(settings.database_url)

    # Only the listed origins get CORS headers; with an empty list, none do.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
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

    return app


app = create_app()
