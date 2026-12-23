from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Read from environment variables, then from ../.env when run from backend/."""

    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str = "postgresql+psycopg://psisight:change-me@localhost:5432/psisight"
    # Separate database the test suite may wipe. Tests skip if it is unset or unreachable.
    test_database_url: str | None = None
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883


@lru_cache
def get_settings() -> Settings:
    return Settings()
