"""
NEL (Named Entity Linking) Service client.
Handles communication with the NEL service running on port 8003.
Maps entities (skills) to taxonomy (ESCO).
"""
from typing import Dict, Any, List

from app.services.base import BaseServiceClient
from app.core.config import settings
from app.core.logger import get_logger, info_log, debug_log

logger = get_logger(__name__)


class NELService(BaseServiceClient):
    """
    Client for NEL Service.
    Service endpoint: POST /v1/nel
    Maps entities to taxonomy (ESCO).
    """
    
    def __init__(self):
        """Initialize NEL Service client."""
        super().__init__(
            base_url=settings.NEL_SERVICE_URL,
            timeout=settings.NEL_SERVICE_TIMEOUT
        )
    
    async def link_entities(
        self,
        entities: List[Dict[str, Any]],
        options: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        Link entities to taxonomy (ESCO).
        
        Args:
            entities: List of entities in format [{"text": "...", "entity_type": "skill"}]
            options: Optional parameters like {"top_k": 5, "min_similarity": 0}
        
        Returns:
            Mapped entities from service
        
        Raises:
            httpx.HTTPStatusError: If service returns error
            httpx.RequestError: If network error occurs
        """
        if options is None:
            options = {
                "top_k": 5,
                "min_similarity": 0
            }
        
        payload = {
            "entities": entities,
            "options": options
        }
        
        info_log(f"Linking {len(entities)} entities to taxonomy", logger)
        debug_log(f"   Options: {options}", logger)
        debug_log(f"   Service URL: {self.base_url}/v1/nel", logger)
        
        response = await self._make_request(
            method='POST',
            endpoint='/v1/nel',
            json=payload
        )
        
        info_log(f"Entity linking successful", logger)
        return response
