from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from rankrise.platform.version import package_version

Environment = Literal["dev", "staging", "prod"]


class Settings(BaseSettings):
    """Process configuration, read from environment variables (docs/plan.md section 4)."""

    # Empty values in .env count as unset.
    model_config = SettingsConfigDict(
        env_file=".env", env_ignore_empty=True, extra="ignore", frozen=True
    )

    env: Environment = "dev"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    telegram_bot_token: SecretStr
    admin_telegram_user_id: int
    app_version: str = Field(default_factory=package_version)
    git_commit: str = "unknown"

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value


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
