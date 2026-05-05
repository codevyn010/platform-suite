"""
Pydantic models for user profile updates (preferences, location, etc.)
"""
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List


class PreferenceVector(BaseModel):
    """User job preferences (0.0 to 1.0 scale)"""
    earnings_per_month: float = Field(..., ge=0.0, le=1.0, description="Preference for earnings (0=low, 1=high)")
    task_content: float = Field(..., ge=0.0, le=1.0, description="Preference for task content (0=routine, 1=creative)")
    physical_demand: float = Field(..., ge=0.0, le=1.0, description="Preference for physical demand (0=light, 1=heavy)")
    work_flexibility: float = Field(..., ge=0.0, le=1.0, description="Preference for work flexibility (0=fixed, 1=high)")
    social_interaction: float = Field(..., ge=0.0, le=1.0, description="Preference for social interaction (0=alone, 1=people-oriented)")
    career_growth: float = Field(..., ge=0.0, le=1.0, description="Preference for career growth (0=low, 1=high)")
    social_meaning: float = Field(..., ge=0.0, le=1.0, description="Preference for social meaning (0=low, 1=high)")


class UserProfileUpdate(BaseModel):
    """Model for updating user profile information"""
    city: Optional[str] = Field(None, description="User's city")
    province: Optional[str] = Field(None, description="User's province")
    preference_vector: Optional[PreferenceVector] = Field(None, description="User job preferences")
    skill_groups_origin_uuids: Optional[List[str]] = Field(None, description="Skill group UUIDs")


class UserProfileResponse(BaseModel):
    """Response model for user profile"""
    city: Optional[str] = None
    province: Optional[str] = None
    preference_vector: Optional[Dict[str, float]] = None
    skill_groups_origin_uuids: Optional[List[str]] = None
    has_mapped_skills: bool = False
    mapped_skills_count: int = 0
    has_skills_vector: bool = False
    skills_vector_count: int = 0
    # Actual skill labels for display
    mapped_skill_labels: List[str] = Field(default_factory=list, description="Labels from CV-mapped skills")
    top_skill_labels: List[str] = Field(default_factory=list, description="Labels from skills vector")
