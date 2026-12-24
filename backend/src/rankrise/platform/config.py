from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, HttpUrl, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from rankrise.platform.version import package_version

Environment = Literal["dev", "staging", "prod"]


class Settings(BaseSettings):
    """Process configuration, read from environment variables (docs/plan.md section 4).

    Only settings every command needs are required here. A command checks the extra
    ones it needs itself, e.g. `rankrise bot` needs the Telegram token.
    """

    # Empty values in .env count as unset.
    model_config = SettingsConfigDict(
        env_file=".env", env_ignore_empty=True, extra="ignore", frozen=True
    )

    env: Environment = "dev"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    database_url: str = Field(min_length=1)
    default_timezone: str = "UTC"
    telegram_bot_token: SecretStr | None = None
    admin_telegram_user_id: int | None = None
    deletion_hash_salt: SecretStr | None = Field(default=None, min_length=16)
    hc_ping_heartbeat: HttpUrl | None = None
    hc_ping_backup: HttpUrl | None = None
    r2_account_id: str | None = None
    r2_access_key_id: str | None = None
    r2_secret_access_key: SecretStr | None = None
    r2_bucket: str | None = None
    app_version: str = Field(default_factory=package_version)
    git_commit: str = "unknown"

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("database_url")
    @classmethod
    def _psycopg_url(cls, value: str) -> str:
        if not value.startswith("postgresql+psycopg://"):
            raise ValueError("must start with postgresql+psycopg://")
        return value

    @field_validator("default_timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown timezone {value!r}") from exc
        return value

    @property
    def is_dev(self) -> bool:
        return self.env == "dev"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # required values come from the environment


def describe_errors(exc: ValidationError) -> str:
    """One line per bad setting, without echoing the values (they may be secrets)."""
    lines = []
    for error in exc.errors(include_input=False, include_url=False):
        name = ".".join(str(part) for part in error["loc"]).upper()
        lines.append(f"{name}: {error['msg']}")
    return "; ".join(lines)
