"""Pydantic models for CV extraction."""

from pydantic import BaseModel, Field, field_validator


class CVClassificationResult(BaseModel):
    """JSON payload from the pre-extraction CV vs non-CV LLM classifier."""

    is_likely_cv: bool
    document_type: str = Field(
        ...,
        description="cv | job_posting | cover_letter | technical_article | academic_notes | other",
    )
    confidence: float = Field(ge=0.0, le=1.0)
    brief_reason: str = ""
    primary_language: str | None = Field(
        default=None,
        description="ISO 639-1 code for the main document language, e.g. en, es, de",
    )

    @field_validator("document_type", mode="before")
    @classmethod
    def lowercase_document_type(cls, v: object) -> str:
        if v is None:
            return "other"
        return str(v).strip().lower() or "other"

    @field_validator("primary_language", mode="before")
    @classmethod
    def normalize_primary_language(cls, v: object) -> str | None:
        if v is None:
            return None
        s = str(v).strip().lower()
        if not s:
            return None
        return s.split("-")[0].split("_")[0][:2] or None


class CVStructuredExperience(BaseModel):
    """Structured experience data extracted from CV."""
    experience_title: str = Field(description="Job title or role")
    company: str | None = Field(default=None, description="Company or organization name")
    location: str | None = Field(default=None, description="Work location")
    start_date: str | None = Field(default=None, description="Start date")
    end_date: str | None = Field(default=None, description="End date")
    work_type: str | None = Field(default=None, description="Type of work (paid, volunteer, etc.)")
    description: str | None = Field(default=None, description="Experience description")
    experience_markdown: str | None = Field(
        default=None,
        description="Raw markdown snippet for this experience, including title and bullets",
    )


class CVStructuredExtractionResponse(BaseModel):
    """Response from enhanced CV extraction LLM."""
    experiences: list[CVStructuredExperience] = Field(default_factory=list)


class ResponsibilitiesData(BaseModel):
    """Responsibilities extraction data."""
    responsibilities: list[str] = Field(default_factory=list)
    non_responsibilities: list[str] = Field(default_factory=list)
    other_peoples_responsibilities: list[str] = Field(default_factory=list)
    extracted_entities: list[str] = Field(default_factory=list)
    irrelevant_entities: list[str] = Field(default_factory=list)


class ExperienceEntity(BaseModel):
    """Experience entity with responsibilities."""
    experience_title: str
    company: str | None
    location: str | None
    start_date: str | None
    end_date: str | None
    work_type: str | None
    responsibilities: ResponsibilitiesData


class CVExtractionResult(BaseModel):
    """Final extraction result."""
    experiences: list[ExperienceEntity]
    extraction_metadata: dict
