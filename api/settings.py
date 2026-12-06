"""Configuration, read from environment variables (and a local .env file)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Unknown variables in .env are ignored so the file can hold other tools' settings.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Default is a throwaway local SQLite file so the app and `alembic` run with no setup.
    # Real environments (Docker, Render) set DATABASE_URL to Postgres.
    database_url: str = "sqlite:///./local.db"
    # Comma-separated origins. Kept as a plain string because pydantic-settings
    # would otherwise expect JSON for a list field; see cors_origin_list.
    cors_origins: str = ""
    # Set by the build or host to the git commit being served.
    git_commit: str = "unknown"
    app_version: str = "0.1.0"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]
