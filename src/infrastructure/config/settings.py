from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HHH_DATAMINER_")

    port: int = 8008
    log_level: str = "DEBUG"

    uex_api_base_url: str = "https://api.uexcorp.space/2.0"
    uex_api_token: str = ""
    uex_request_delay: float = 0.5

    events_mongo_uri: str = "mongodb://localhost:27017/?replicaSet=rs0&readPreference=nearest"
    events_db: str = "hhh_events"

    # CORS — comma-separated list of allowed origins
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:3001"]

    # No HHH_DATAMINER_ prefix — shared across all Hexadian services
    jwt_secret: str = Field("change-me-in-production", validation_alias="HEXADIAN_AUTH_JWT_SECRET")
