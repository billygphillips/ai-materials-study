"""Configuration, read from environment variables (and a local .env file)."""

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Unknown variables in .env are ignored so the file can hold other tools' settings.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Required, with no default: if DATABASE_URL is missing the app fails at startup
    # instead of quietly using a throwaway database.
    database_url: str
    # Comma-separated origins. Kept as a plain string because pydantic-settings
    # would otherwise expect JSON for a list field; see cors_origin_list.
    cors_origins: str = ""
    # The git commit being served. GIT_COMMIT is set by us (Docker, CI); Render sets
    # RENDER_GIT_COMMIT and render.yaml cannot rename a variable, so accept both.
    git_commit: str = Field(
        default="unknown", validation_alias=AliasChoices("GIT_COMMIT", "RENDER_GIT_COMMIT")
    )
    app_version: str = "0.1.0"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]
