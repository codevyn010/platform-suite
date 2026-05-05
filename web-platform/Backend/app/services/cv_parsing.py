"""
CV Parsing Service client.
Handles communication with the CV parsing service running on port 8001.
"""
from typing import Dict, Any

from app.services.base import BaseServiceClient
from app.core.config import settings
from app.core.logger import get_logger, info_log, debug_log

logger = get_logger(__name__)


class CVParsingService(BaseServiceClient):
    """
    Client for CV Parsing Service.
    Service endpoint: POST /extract
    """
    
    def __init__(self):
        """Initialize CV Parsing Service client."""
        super().__init__(
            base_url=settings.CV_PARSING_SERVICE_URL,
            timeout=settings.CV_PARSING_TIMEOUT
        )
    
    async def extract_cv(self, file_content: bytes, filename: str) -> Dict[str, Any]:
        """
        Extract and parse CV content.
        
        Args:
            file_content: CV file content as bytes
            filename: Original filename
        
        Returns:
            Parsed CV data from service
        
        Raises:
            httpx.HTTPStatusError: If service returns error
            httpx.RequestError: If network error occurs
        """
        files = {
            'file': (filename, file_content, 'application/pdf')
        }
        
        info_log(f"📄 Extracting CV: {filename} ({len(file_content)} bytes)", logger)
        debug_log(f"   Service URL: {self.base_url}/extract", logger)
        
        response = await self._make_request(
            method='POST',
            endpoint='/extract',
            files=files
        )
        
        info_log(f"CV extraction successful for {filename}", logger)
        return response
