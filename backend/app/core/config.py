"""Process configuration."""
from typing import Literal

from pydantic import Field, SecretStr
from sqlalchemy import URL
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ACCESSTWIN_", env_file=None, frozen=True, hide_input_in_errors=True
    )

    log_level: Literal["INFO", "WARNING", "ERROR"] = "INFO"


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ACCESSTWIN_DB_", env_file=None, frozen=True, hide_input_in_errors=True
    )

    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = Field(default=5433, ge=1, le=65535)
    name: Literal["accesstwin"] = "accesstwin"
    user: Literal["accesstwin_app"] = "accesstwin_app"
    password: SecretStr = Field(min_length=1, repr=False)

    def url(self) -> URL:
        return URL.create(
            "postgresql+psycopg", username=self.user, password=self.password.get_secret_value(),
            host=self.host, port=self.port, database=self.name,
        )
