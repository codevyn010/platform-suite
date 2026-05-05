"""
NER (Named Entity Recognition) Service client.
Handles communication with the NER service running on port 8002.
Extracts entities (skills, etc.) from text.
"""
from typing import Dict, Any, List

from app.services.base import BaseServiceClient
from app.core.config import settings
from app.core.logger import get_logger, info_log, debug_log

logger = get_logger(__name__)


class NERService(BaseServiceClient):
    """
    Client for NER Service.
    Service endpoint: POST /v1/ner
    """
    
    def __init__(self):
        """Initialize NER Service client."""
        super().__init__(
            base_url=settings.NER_SERVICE_URL,
            timeout=settings.NER_SERVICE_TIMEOUT
        )
    
    async def extract_entities(
        self,
        text: str,
        entity_types: List[str] = ["skill"]
    ) -> Dict[str, Any]:
        """
        Extract entities (skills) from text.
        
        Args:
            text: Text to extract entities from
            entity_types: List of entity types to extract (default: ["skill"])
        
        Returns:
            Extracted entities from service
        
        Raises:
            httpx.HTTPStatusError: If service returns error
            httpx.RequestError: If network error occurs
        """
        payload = {
            "text": text,
            "entity_types": entity_types
        }
        
        info_log(f"Extracting entities from text ({len(text)} chars)", logger)
        debug_log(f"   Entity types: {entity_types}", logger)
        debug_log(f"   Service URL: {self.base_url}/v1/ner", logger)
        
        response = await self._make_request(
            method='POST',
            endpoint='/v1/ner',
            json=payload
        )
        
        info_log(f"Entity extraction successful", logger)
        return response
