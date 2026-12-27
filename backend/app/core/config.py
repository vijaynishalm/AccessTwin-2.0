"""Non-sensitive process configuration."""
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ACCESSTWIN_", env_file=None, frozen=True, hide_input_in_errors=True
    )

    log_level: Literal["INFO", "WARNING", "ERROR"] = "INFO"
