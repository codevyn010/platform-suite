"""
Matching Service client.
Handles communication with the Matching API running on port 8005.
Provides job recommendations based on user profiles and available jobs.
"""
from typing import Dict, Any, List

from app.services.base import BaseServiceClient
from app.core.config import settings
from app.core.logger import get_logger, info_log, debug_log

logger = get_logger(__name__)


class MatchingService(BaseServiceClient):
    """
    Client for Matching Service.
    Service endpoint: POST /match
    """

    def __init__(self):
        """Initialize Matching Service client."""
        super().__init__(
            base_url=settings.MATCHING_SERVICE_URL,
            timeout=settings.MATCHING_SERVICE_TIMEOUT
        )

    async def get_recommendations(
        self,
        user_profile: Dict[str, Any],
        available_jobs: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Get job recommendations for a user profile.

        Args:
            user_profile: User profile with youth_id, city, province, skills_vector, etc.
            available_jobs: List of available job opportunities

        Returns:
            Recommendations response from matching service

        Raises:
            httpx.HTTPStatusError: If service returns error
            httpx.RequestError: If network error occurs
        """
        payload = {
            "user_profile": user_profile,
            "available_jobs": available_jobs
        }

        info_log(f"Getting job recommendations for user: {user_profile.get('youth_id')}", logger)
        debug_log(f"   Matching request: {len(available_jobs)} jobs", logger)
        debug_log(f"   Service URL: {self.base_url}/match", logger)

        response = await self._make_request(
            method='POST',
            endpoint='/match',
            json=payload
        )

        recommendations_count = len(response.get("opportunity_recommendations", []))
        info_log(f"Received {recommendations_count} job recommendations", logger)
        return response
