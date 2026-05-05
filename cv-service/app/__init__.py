"""CV Parser Service application package."""

from app.config import settings
from app.main import app
from app.models import CVExtractionResult
from app.parser_service import CVParserService

__all__ = ["app", "settings", "CVParserService", "CVExtractionResult"]
