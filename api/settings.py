"""Configuration, read from environment variables (and a local .env file)."""

from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_TOKEN_CHARS = 16
DEMO_AGENT_STARTS_PER_HOUR = 500
LIVE_AGENT_STARTS_PER_HOUR = 60


class Settings(BaseSettings):
    # Unknown variables in .env are ignored so the file can hold other tools' settings.
    # hide_input_in_errors: a refused (too short) token must not appear in the error text. The
    # error still names the setting; a database URL that cannot be parsed is reported by
    # api/db.py (DATABASE_URL named, value left out).
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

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
    # How long the API (and the container's migration step) keeps trying when the database
    # does not answer at startup, in seconds. 60 fits inside Render's start-up allowance; 0
    # tries once (api/startup.py).
    db_wait_seconds: float = Field(default=60, ge=0, le=300)
    # Requests with a bigger body get 413 before anything is parsed (64 KB).
    max_body_bytes: int = Field(default=64 * 1024, ge=1)

    # The researcher token: required (in the X-Researcher-Token header) by the studies list
    # whenever a loaded study is `mode: live`. A SecretStr so it never shows in a repr or log.
    # Unset while a study is live: those routes refuse everyone (fail closed).
    researcher_token: SecretStr | None = None
    # The agent token: needed in the X-Agent-Token header by the agent routes (declared bots
    # and, later, LLM agents). Separate from the researcher token and from session tokens.
    # Unset: the agent routes refuse everyone (fail closed).
    agent_token: SecretStr | None = None
    # Session starts per hour from one address on the agent routes (a cap, section 12 of the
    # design: agent routes are limited too). Unset: 500 for a demo study (one script starts
    # many) and a stricter 60 for a live study; a value set here applies to both.
    agent_starts_per_hour: int | None = Field(default=None, ge=1)
    # How often the demo cleanup runs while the API is up (it also runs once at startup).
    # Demo sessions are kept 24 hours (api/cleanup.py), so this is how late a deletion can be.
    demo_cleanup_interval_minutes: int = Field(default=15, ge=1)
    # Load the shared demo dataset (simulated people and labelled bots, shown by the demo's Data
    # and Export sections) into the database after startup, for each `mode: demo` study that
    # has none yet. Never for live studies. On by default; set LOAD_DEMO_DATASET=false to turn
    # it off (api/demo_dataset.py, docs/deploy.md).
    load_demo_dataset: bool = True
    # Simulation runs per hour from one address on the dashboard's simulation route (the work
    # is real CPU time on a small server, so it is limited; see api/routes_dashboard.py).
    simulations_per_hour: int = Field(default=60, ge=1)
    # Small on-demand power curves per hour from one address (the dashboard's Power section;
    # each run is far heavier than a simulation, so the limit is tighter; api/routes_power.py).
    power_runs_per_hour: int = Field(default=6, ge=1)
    # Data page loads and export downloads per hour from one address (they read every session
    # of a study, so they are limited too; see api/routes_dashboard.py).
    reads_per_hour: int = Field(default=30, ge=1)
    # How the client address (the per-address rate-limit key; never stored) is found. See
    # api/clientip.py and docs/deploy.md. `direct`: the socket peer, headers ignored (safe for
    # a single machine or docker compose with nothing in front). `forwarded_rightmost`:
    # X-Forwarded-For, counting TRUSTED_PROXIES proxies from the right. `header`: the header
    # named in CLIENT_IP_HEADER, which the hosting edge must set itself (Render: CF-Connecting-IP);
    # if it is missing, the right-most X-Forwarded-For entry (TRUSTED_PROXIES counts here too),
    # then the socket peer.
    client_ip_mode: Literal["direct", "forwarded_rightmost", "header"] = "direct"
    trusted_proxies: int = Field(default=1, ge=1, le=10)
    client_ip_header: str = Field(default="CF-Connecting-IP", pattern=r"^[A-Za-z0-9-]{1,64}$")
    # Mixed into the key of every completion code (api/completion.py), so codes cannot be
    # worked out from a copy of the database alone. Required when any study is `mode: live`
    # (the app refuses to start without it); a demo copy may leave it unset (a warning is
    # logged). Changing it changes every code, so set it once before the study starts.
    completion_secret: SecretStr | None = None
    # Where the code of this copy lives, shown in "About this copy".
    source_url: str = "https://github.com/billygphillips/ai-materials-study"

    @field_validator("researcher_token", "agent_token", "completion_secret", mode="before")
    @classmethod
    def _clean_token(cls, value: object, info: ValidationInfo) -> object:
        """Blank or whitespace-only means unset; a set token must be at least 16 characters."""
        raw = value.get_secret_value() if isinstance(value, SecretStr) else value
        if raw is None:
            return None
        if not isinstance(raw, str):
            return raw
        raw = raw.strip()
        if not raw:
            return None
        if len(raw) < MIN_TOKEN_CHARS:
            name = (info.field_name or "token").upper()
            raise ValueError(
                f"{name} is too short: use at least {MIN_TOKEN_CHARS} characters "
                "(a long random value, see docs/deploy.md)"
            )
        return raw

    def agent_start_limit(self, mode: str) -> int:
        """Agent starts per hour per address: the setting, else the default for the mode."""
        if self.agent_starts_per_hour is not None:
            return self.agent_starts_per_hour
        return LIVE_AGENT_STARTS_PER_HOUR if mode == "live" else DEMO_AGENT_STARTS_PER_HOUR

    @property
    def study_config_list(self) -> list[str]:
        return [p.strip() for p in self.study_configs.split(",") if p.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]
