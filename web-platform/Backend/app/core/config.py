"""
Pydantic settings for application configuration
"""
import os
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings


def _parse_cors_origins(v: str | List[str]) -> List[str]:
    """Accept comma-separated string or list (e.g. from env)."""
    if isinstance(v, list):
        return v
    return [x.strip() for x in str(v).split(",") if x.strip()]


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.
    All sensitive values should be provided via .env file.
    """

    # MongoDB Configuration
    MONGODB_URL: str
    DATABASE_NAME: str

    # MongoDB Connection Pool Settings (optional, with sensible defaults)
    MONGODB_MAX_POOL_SIZE: int = 100
    MONGODB_MIN_POOL_SIZE: int = 10
    MONGODB_CONNECT_TIMEOUT_MS: int = 20000
    MONGODB_SERVER_SELECTION_TIMEOUT_MS: int = 20000

    # JWT Configuration
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Application Settings
    API_V1_PREFIX: str = "/api/v1"
    DEBUG: bool = True
    PROJECT_NAME: str = "Opportunity Platform"

    # Default admin user (seeded on startup if not present). Set in .env; do not commit real credentials.
    ADMIN_SEED_EMAIL: str = "admin@example.com"
    ADMIN_SEED_PASSWORD: str = "admin123"

    # CORS Settings (env: comma-separated, e.g. "http://localhost,http://localhost:3000")
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:5173"]

    # CV Parsing Service Configuration
    CV_PARSING_SERVICE_URL: str = "http://localhost:8001"
    CV_PARSING_TIMEOUT: int = 30

    # NER Service Configuration
    NER_SERVICE_URL: str = "http://localhost:8002"
    NER_SERVICE_TIMEOUT: int = 30

    # NEL Service Configuration
    NEL_SERVICE_URL: str = "http://localhost:8003"
    NEL_SERVICE_TIMEOUT: int = 30

    # Matching Service Configuration
    MATCHING_SERVICE_URL: str = "http://127.0.0.1:8005"
    MATCHING_SERVICE_TIMEOUT: int = 60

    model_config = {"env_file": os.getenv("ENV_FILE", ".env"), "case_sensitive": True}

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        return _parse_cors_origins(v) if v is not None else v


settings = Settings()
