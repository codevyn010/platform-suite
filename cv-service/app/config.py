"""
Application configuration. Loads from .env and environment variables.
"""

import json
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root (parent of app/)
ROOT_DIR = Path(__file__).resolve().parent.parent
_env_path = ROOT_DIR / ".env"

# ISO 639-1 codes → English exonyms for unsupported-language errors (fallback: uppercase code).
ISO639_1_PRIMARY_ENGLISH_NAME: dict[str, str] = {
    "ar": "Arabic",
    "bn": "Bengali",
    "cs": "Czech",
    "da": "Danish",
    "de": "German",
    "el": "Greek",
    "en": "English",
    "es": "Spanish",
    "et": "Estonian",
    "fa": "Persian",
    "fi": "Finnish",
    "fr": "French",
    "he": "Hebrew",
    "hi": "Hindi",
    "hu": "Hungarian",
    "id": "Indonesian",
    "it": "Italian",
    "ja": "Japanese",
    "ko": "Korean",
    "ms": "Malay",
    "nl": "Dutch",
    "no": "Norwegian",
    "pl": "Polish",
    "pt": "Portuguese",
    "ro": "Romanian",
    "ru": "Russian",
    "sv": "Swedish",
    "th": "Thai",
    "tr": "Turkish",
    "uk": "Ukrainian",
    "vi": "Vietnamese",
    "zh": "Chinese",
}


class Settings(BaseSettings):
    """Configuration loaded from environment and .env file."""

    model_config = SettingsConfigDict(
        env_file=_env_path if _env_path.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server
    host: str = Field(default="0.0.0.0", description="Bind host")
    port: int = Field(default=8000, description="Bind port")

    # GCP
    google_application_credentials: Optional[str] = Field(
        default=None,
        alias="GOOGLE_APPLICATION_CREDENTIALS",
    )
    gcp_project_id: Optional[str] = Field(default=None, alias="GCP_PROJECT_ID")
    gcp_location: str = Field(default="us-central1", alias="GCP_LOCATION")

    # LLM
    cv_parser_llm_model: str = Field(
        default="gemini-2.0-flash-001",
        alias="CV_PARSER_LLM_MODEL",
    )
    cv_parser_llm_temperature: float = Field(
        default=0.0,
        alias="CV_PARSER_LLM_TEMPERATURE",
    )
    cv_parser_llm_max_output_tokens: int = Field(
        default=3000,
        alias="CV_PARSER_LLM_MAX_OUTPUT_TOKENS",
    )
    cv_parser_responsibilities_temperature: float = Field(
        default=0.0,
        alias="CV_PARSER_RESPONSIBILITIES_TEMPERATURE",
    )

    # Parser
    cv_parser_max_markdown_chars: int = Field(
        default=5000,
        alias="CV_PARSER_MAX_MARKDOWN_CHARS",
    )
    cv_parser_extraction_max_retries: int = Field(
        default=3,
        alias="CV_PARSER_EXTRACTION_MAX_RETRIES",
    )
    cv_parser_min_cv_markdown_chars: int = Field(
        default=260,
        ge=0,
        alias="CV_PARSER_MIN_CV_MARKDOWN_CHARS",
        description="0 = disabled. Minimum characters of converted markdown before classification / extraction.",
    )
    cv_parser_min_cv_unique_words: int = Field(
        default=32,
        ge=0,
        alias="CV_PARSER_MIN_CV_UNIQUE_WORDS",
        description="0 = disabled. Minimum count of distinct word-like tokens.",
    )

    # CV vs non-CV gate (runs on a markdown head sample before full extraction)
    cv_parser_enable_cv_classification: bool = Field(
        default=True,
        alias="CV_PARSER_ENABLE_CV_CLASSIFICATION",
    )
    cv_parser_classification_sample_chars: int = Field(
        default=8000,
        ge=256,
        alias="CV_PARSER_CLASSIFICATION_SAMPLE_CHARS",
    )
    cv_parser_classification_max_output_tokens: int = Field(
        default=512,
        ge=64,
        le=8192,
        alias="CV_PARSER_CLASSIFICATION_MAX_OUTPUT_TOKENS",
    )
    cv_parser_classification_model: Optional[str] = Field(
        default=None,
        alias="CV_PARSER_CLASSIFICATION_MODEL",
    )
    cv_parser_require_english: bool = Field(
        default=True,
        alias="CV_PARSER_REQUIRE_ENGLISH",
        description="When true, reject CVs whose primary language is not English (requires classification).",
    )

    # App
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    def get_service_account_path(self) -> Optional[str]:
        """Resolve credentials path: env, then first .json in project root (excluding package.json)."""
        if self.google_application_credentials:
            return self.google_application_credentials
        for f in sorted(ROOT_DIR.glob("*.json")):
            if f.name not in ("package.json", "package-lock.json"):
                return str(f)
        return None

    def get_project_id(self, service_account_path: Optional[str] = None) -> Optional[str]:
        """Get GCP project ID from env or from service account JSON."""
        if self.gcp_project_id:
            return self.gcp_project_id
        path = service_account_path or self.get_service_account_path()
        if not path:
            return None
        try:
            with open(path, "r") as f:
                creds = json.load(f)
                return creds.get("project_id")
        except Exception:
            return None


settings = Settings()
