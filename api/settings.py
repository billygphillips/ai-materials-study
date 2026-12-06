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
    # Comma-separated study config paths (for example
    # "config/strategy_demo.yaml,config/hints_demo.yaml"), relative to STUDY_ROOT. They are
    # validated at startup and the app refuses to start if one is invalid. Empty: no studies.
    study_configs: str = ""
    # The folder the config's material paths (problems, aids, worked examples) are relative
    # to: the repo root, which is the current directory by default.
    study_root: str = "."
    # Requests with a bigger body get 413 before anything is parsed (64 KB).
    max_body_bytes: int = Field(default=64 * 1024, ge=1)

    @property
    def study_config_list(self) -> list[str]:
        return [p.strip() for p in self.study_configs.split(",") if p.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]
