"""
Base service client for external API integrations.
Provides common functionality for all service clients.
"""
import httpx
from typing import Optional, Dict, Any
from abc import ABC

from app.core.logger import get_logger, debug_log, info_log

logger = get_logger(__name__)


class BaseServiceClient(ABC):
    """
    Base class for all external service clients.
    Provides common error handling, retries, and logging.
    """
    
    def __init__(self, base_url: str, timeout: int = 30, api_key: Optional[str] = None):
        """
        Initialize service client.
        
        Args:
            base_url: Base URL of the service
            timeout: Request timeout in seconds
            api_key: Optional API key for authentication
        """
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.api_key = api_key
    
    def _get_headers(self, custom_headers: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        """
        Get headers for API requests.
        
        Args:
            custom_headers: Additional custom headers
        
        Returns:
            Dictionary of headers
        """
        headers = {}
        
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        if custom_headers:
            headers.update(custom_headers)
        
        return headers
    
    async def _make_request(
        self,
        method: str,
        endpoint: str,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Make HTTP request to external service.
        
        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint (without base URL)
            **kwargs: Additional arguments for httpx request
        
        Returns:
            Response data as dictionary
        
        Raises:
            httpx.HTTPStatusError: If request fails
            httpx.RequestError: If network error occurs
        """
        url = f"{self.base_url}{endpoint}"
        headers = self._get_headers(kwargs.pop('headers', None))
        
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                info_log(f"🔵 Calling {method} {url}", logger)
                debug_log(f"   Headers: {headers}", logger)
                if 'files' in kwargs:
                    debug_log(f"   Uploading file via multipart/form-data", logger)
                
                response = await client.request(
                    method=method,
                    url=url,
                    headers=headers,
                    **kwargs
                )
                
                info_log(f"Response received: {response.status_code}", logger)
                response.raise_for_status()
                
                # Try to parse as JSON, fallback to text
                try:
                    data = response.json()
                    debug_log(f"   Response data: {str(data)[:200]}...", logger)
                    return data
                except Exception:
                    text_data = {"text": response.text, "status_code": response.status_code}
                    debug_log(f"   Response text: {response.text[:200]}...", logger)
                    return text_data
        
        except httpx.HTTPStatusError as e:
            error_msg = f"HTTP error calling {url}: {e.response.status_code} - {e.response.text}"
            logger.error(error_msg)
            debug_log(error_msg, logger)
            raise
        
        except httpx.RequestError as e:
            error_msg = f"Request error calling {url}: {str(e)}"
            logger.error(error_msg)
            debug_log(error_msg, logger)
            raise
