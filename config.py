from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración de MignaPay cargada desde variables de entorno (.env)."""

    pey_api_url: str = "https://api.pey.mx"
    pey_api_key: str = ""
    pey_webhook_secret: str = ""
    pey_bank_account_id: str = ""
    base_url: str = "http://localhost:8000"
    merchant_name: str = "MignaPay"
    database_url: str = "sqlite:///./mignapay.db"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
