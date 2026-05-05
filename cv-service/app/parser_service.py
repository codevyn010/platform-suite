"""
CV Parser Service: extracts structured experience data from CV files (PDF/Docx).
"""

import json
import logging
import re
from io import BytesIO
from typing import Optional, Union
from textwrap import dedent

import vertexai
from google.oauth2 import service_account

from app.config import ISO639_1_PRIMARY_ENGLISH_NAME, settings
from app.errors import CVParserClientError
from app.models import (
    CVClassificationResult,
    CVExtractionResult,
    CVStructuredExperience,
    CVStructuredExtractionResponse,
    ExperienceEntity,
    ResponsibilitiesData,
)
from app.utils import call_gemini_llm, convert_cv_bytes_to_markdown, sanitize_input


# Constants for prompt tag filtering
_TAGS_TO_FILTER_STRUCTURED = [
    "CV Markdown",
    "System Instructions",
    "User's Last Input",
    "Conversation History",
]
_TAGS_TO_FILTER_RESPONSIBILITIES = ["system instructions", "user's last input", "conversation history"]

_TAGS_TO_FILTER_CV_CLASSIFICATION = [
    *_TAGS_TO_FILTER_STRUCTURED,
    "Document Text Sample",
]


def _truncate_markdown_head_for_classification(full_markdown: str, max_chars: int) -> str:
    """Use the start of converted text for classification; bounds tokens on large files."""
    s = full_markdown.strip()
    if len(s) <= max_chars:
        return s
    return s[:max_chars]


_WORD_TOKEN_RE = re.compile(r"[A-Za-z0-9']+")


def _unique_word_count(text: str) -> int:
    """Count distinct word-like tokens (lowercased) for a cheap substance heuristic."""
    tokens = _WORD_TOKEN_RE.findall(text.lower())
    return len(set(tokens)) if tokens else 0


def _raise_if_markdown_too_thin(strip_md: str) -> None:
    """Reject minimal / toy text that is not a substantive CV (0 disables each check)."""
    min_chars = settings.cv_parser_min_cv_markdown_chars
    min_words = settings.cv_parser_min_cv_unique_words
    if min_chars <= 0 and min_words <= 0:
        return
    n_chars = len(strip_md)
    n_unique = _unique_word_count(strip_md)
    if min_chars > 0 and n_chars < min_chars:
        raise CVParserClientError(
            "INSUFFICIENT_CV_CONTENT",
            "This file has too little information. "
            "Please upload a full resume with roles, skills and experiences.",
            min_chars_required=min_chars,
            actual_chars=n_chars,
            min_unique_words_required=(min_words if min_words > 0 else None),
            actual_unique_words=n_unique,
        )
    if min_words > 0 and n_unique < min_words:
        raise CVParserClientError(
            "INSUFFICIENT_CV_CONTENT",
            "This file does not contain enough distinct content to process as a CV. "
            "Please upload a detailed résumé with employment history and concrete achievements.",
            min_chars_required=(min_chars if min_chars > 0 else None),
            actual_chars=n_chars,
            min_unique_words_required=min_words,
            actual_unique_words=n_unique,
        )


def _primary_language_human_label(code: str) -> str:
    """Short English description for ISO 639-1 primary languages (fallback: uppercase code)."""
    k = code.strip().lower()[:2] if code else ""
    return ISO639_1_PRIMARY_ENGLISH_NAME.get(k, k.upper() if k else "unknown")


class CVDocumentClassifier:
    """Single LLM call before structured extraction to reject obvious non-CV uploads."""

    def __init__(self, logger: logging.Logger):
        self._logger = logger

    async def classify(self, markdown_sample: str) -> CVClassificationResult:
        truncated = markdown_sample.strip()
        if not truncated:
            return CVClassificationResult(
                is_likely_cv=False,
                document_type="other",
                confidence=1.0,
                brief_reason="Empty sample",
                primary_language=None,
            )
        prompt = self._create_cv_classification_prompt(truncated)
        text = await call_gemini_llm(
            system_instructions=self._create_cv_classification_system_instructions(),
            user_prompt=prompt,
            temperature=0.0,
            max_output_tokens=settings.cv_parser_classification_max_output_tokens,
            logger=self._logger,
            model_name=settings.cv_parser_classification_model,
        )
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            self._logger.warning("CV classifier returned non-JSON, allowing parse: %s", text[:300])
            return CVClassificationResult(
                is_likely_cv=True,
                document_type="cv",
                confidence=0.0,
                brief_reason="Classifier response could not be parsed; defaulted to accepting document",
                primary_language=None,
            )
        try:
            return CVClassificationResult.model_validate(parsed)
        except Exception as e:
            self._logger.warning("CV classifier JSON invalid (%s): %s", e, text[:400])
            return CVClassificationResult(
                is_likely_cv=True,
                document_type="cv",
                confidence=0.0,
                brief_reason="Classifier output invalid; defaulted to accepting document",
                primary_language=None,
            )

    def _create_cv_classification_system_instructions(self) -> str:
        """System instructions for CV vs non-CV classification."""
        return dedent("""
            <System Instructions>
            You classify whether a document is a PERSON's CV/résumé/Curriculum Vitae versus other document types.

            A CV typically includes one or more of:
            - Work experience / employment history with roles, employers, dates
            - Education (often shorter than body of CV)
            - Skills summary paired with identifiable person career narrative
            - First-person accomplishment bullets ("I...", "Responsible for...", past tense achievements)

            NOT a CV (reject as not likely CV):
            - Job posting / vacancy: hiring language ("We are seeking", "Requirements:", "Nice to have",
              describing an open role rather than someone's past roles)
            - Technical article, README, RFC, textbook or lecture/class notes without resume structure
            - Pure marketing/brochure or policy text with no identifiable individual employment timeline
            - Job description pasted as prose without first-person applicant history — still classify as job_posting

            If the text mixes CV-like lines with unrelated content but the MAIN purpose is someone's professional
            history as a candidate, classify as CV. If it's mainly a JD, specs, tutorial, or notes → not CV.

            Language (required fields):
            - Set "primary_language" to the ISO 639-1 two-letter lowercase code for the MAIN language of the prose
              (e.g. "en", "es", "de", "fr"). Prefer the language used for headings and bullet body.
            - A Spanish résumé is still "is_likely_cv": true when it reads like a CV; set primary_language to "es".
              Downstream logic will reject non-English separately.
            - If the résumé is genuinely mixed but English clearly dominates professionally, use "en".

            Respond with JSON only, matching this schema:
            {
              "is_likely_cv": boolean,
              "document_type": "cv" | "job_posting" | "cover_letter" | "technical_article" | "academic_notes" | "other",
              "confidence": number between 0 and 1,
              "brief_reason": short string explaining decision,
              "primary_language": ISO 639-1 two-letter string (e.g. "en")
            }
            </System Instructions>
            """)

    def _create_cv_classification_prompt(self, markdown_sample: str) -> str:
        """Wrap classified text in tagged user prompt."""
        clean = sanitize_input(markdown_sample, _TAGS_TO_FILTER_CV_CLASSIFICATION)
        return dedent(f"""\
            <Document Text Sample — may be truncated from the beginning of the file>
            {clean}
            </Document Text Sample>

            Classify this document.""")


class CVStructuredExperienceExtractor:
    """Extracts structured experience data from CV markdown and builds experience entities with responsibilities."""

    def __init__(self, logger: logging.Logger, service_account_path: str, project_id: str, location: str = "us-central1"):
        self._logger = logger
        self._service_account_path = service_account_path
        self._project_id = project_id
        self._location = location
        credentials = service_account.Credentials.from_service_account_file(service_account_path)
        vertexai.init(project=project_id, location=location, credentials=credentials)

    async def extract_structured_experiences(self, markdown_cv: str) -> CVExtractionResult:
        """Structured JSON extraction plus responsibilities extraction per experience."""
        self._logger.info("Starting enhanced CV extraction pipeline")
        self._logger.debug("Stage 1: Extracting structured experiences")
        structured_experiences = await self._extract_structured_experiences(markdown_cv)
        self._logger.info("Extracted %d structured experiences", len(structured_experiences))
        self._logger.debug("Stage 2: Extracting responsibilities")
        experience_entities = []
        for i, experience in enumerate(structured_experiences):
            self._logger.debug("Processing experience %d: %s", i + 1, experience.experience_title)
            self._logger.debug(
                "Extracted dates for '%s': start_date=%s, end_date=%s",
                experience.experience_title,
                experience.start_date,
                experience.end_date,
            )
            responsibilities_input = (
                experience.experience_markdown
                or experience.description
                or f"{experience.experience_title} at {experience.company or 'Unknown'}"
            )
            responsibilities_data = await self._extract_responsibilities(responsibilities_input)
            self._logger.info(
                "Responsibilities extracted {title=%s, company=%s, count=%d}",
                experience.experience_title,
                experience.company,
                len(responsibilities_data.responsibilities),
            )
            if responsibilities_data.responsibilities:
                self._logger.debug(
                    "Responsibilities sample for '%s': %s",
                    experience.experience_title,
                    "; ".join(responsibilities_data.responsibilities[:5]),
                )
            experience_entity = ExperienceEntity(
                experience_title=experience.experience_title,
                company=experience.company,
                location=experience.location,
                start_date=experience.start_date,
                end_date=experience.end_date,
                work_type=experience.work_type,
                responsibilities=responsibilities_data,
            )
            experience_entities.append(experience_entity)
            self._logger.info(
                "ExperienceEntity built {title=%s, responsibilities=%d, start_date=%s, end_date=%s}",
                experience.experience_title,
                len(responsibilities_data.responsibilities),
                experience.start_date,
                experience.end_date,
            )
        self._logger.info("Enhanced extraction completed: %d experiences", len(experience_entities))
        return CVExtractionResult(
            experiences=experience_entities,
            extraction_metadata={"total_experiences": len(experience_entities)},
        )

    async def _extract_structured_experiences(self, markdown_cv: str) -> list[CVStructuredExperience]:
        """Extract structured experience data using LLM."""
        self._logger.info("Extracting structured experiences from markdown {md_length_chars=%s}", len(markdown_cv or ""))
        prompt = self._create_prompt((markdown_cv or "").strip())
        self._logger.debug("Prompt preview: %s", prompt[:200].replace("\n", " "))
        max_retries = settings.cv_parser_extraction_max_retries
        for attempt in range(max_retries):
            try:
                temperature = 0.0 + (0.3 * attempt / max_retries)
                response_text = await call_gemini_llm(
                    system_instructions=self._create_system_instructions(),
                    user_prompt=prompt,
                    temperature=temperature,
                    max_output_tokens=settings.cv_parser_llm_max_output_tokens,
                    logger=self._logger,
                )
                parsed = json.loads(response_text)
                response = CVStructuredExtractionResponse(**parsed)
                experiences = response.experiences or []
                if experiences:
                    self._logger.info("Structured experiences extracted {items=%s}", len(experiences))
                    self._logger.debug(
                        "Extraction preview: %s",
                        "; ".join([exp.experience_title for exp in experiences[:3]]),
                    )
                    return experiences
                self._logger.warning("LLM returned empty experiences list, attempt %d/%d", attempt + 1, max_retries)
            except Exception as e:
                self._logger.warning("LLM extraction attempt %d/%d failed: %s", attempt + 1, max_retries, e)
                if attempt == max_retries - 1:
                    raise
        self._logger.error("LLM extraction failed to produce structured experiences after retries")
        return []

    def _create_prompt(self, markdown_cv: str) -> str:
        """Create prompt for structured experience extraction."""
        clean_md = sanitize_input(markdown_cv, _TAGS_TO_FILTER_STRUCTURED)
        return f"""
<CV Markdown>
{clean_md}
</CV Markdown>
"""

    def _create_system_instructions(self) -> str:
        """Create system instructions for structured experience extraction."""
        return """
<System Instructions>
You are an expert CV parser that extracts structured work experience data.

Task: From the provided <CV Markdown> content, extract work experiences as structured JSON data.

JSON Output Schema (must strictly follow):
{
  "experiences": [
    {
      "experience_title": "string",
      "company": "string or null",
      "location": "string or null", 
      "start_date": "string or null",
      "end_date": "string or null",
      "work_type": "string or null",
      "description": "string or null",
      "experience_markdown": "string or null"
    }
  ]
}

Rules for extraction:
- Extract ALL work/livelihood experiences from the CV
- Each experience must have at least an experience_title
- Include company name if mentioned
- Include location if mentioned  
- Include start_date and end_date if they appear in the CV
- If end date says "Present", "Current", "Ongoing", or similar: use "Present" as end_date
- Include work type if determinable (e.g., "paid", "volunteer", "internship")
- Include description if there are responsibilities/tasks mentioned
- Provide experience_markdown as the raw markdown snippet for the experience (title + company + any bullet lists or sentences) exactly as it appears in the CV
- Do NOT include personal data (names, emails, phone numbers, addresses)
- Do NOT include education unless it's work-related
- Do NOT include skills sections unless they're part of a specific role

Examples:
- "Software Engineer at Google (2020-2023), Mountain View, CA" → experience_title: "Software Engineer", company: "Google", location: "Mountain View, CA", start_date: "2020", end_date: "2023"
- "Volunteered as tutor at local school" → experience_title: "Tutor", company: "Local School", work_type: "volunteer"
- If the CV contains:
  "- Software Engineer, TechCorp (2020-2023)\n  - Developed web applications\n  - Led team"
  then experience_markdown must contain the same lines with the same formatting.

Respond with JSON only.
</System Instructions>
"""

    async def _extract_responsibilities(self, experience_text: str) -> ResponsibilitiesData:
        """Extract and classify responsibilities from experience text using LLM."""
        system_instructions = self._create_responsibilities_system_instructions()
        prompt = self._create_responsibilities_prompt(experience_text)
        try:
            response_text = await call_gemini_llm(
                system_instructions=system_instructions,
                user_prompt=prompt,
                temperature=settings.cv_parser_responsibilities_temperature,
                max_output_tokens=settings.cv_parser_llm_max_output_tokens,
                logger=self._logger,
            )
            parsed = json.loads(response_text)
            return ResponsibilitiesData(**parsed)
        except Exception as e:
            self._logger.warning("Failed to extract responsibilities: %s", e)
            return ResponsibilitiesData()

    def _create_responsibilities_system_instructions(self) -> str:
        """Create system instructions for responsibilities extraction."""
        return dedent("""\
        <System Instructions>
        # Role
            You are an expert who extracts name entities for the user's experience and classifies them.
        
        # Name Entity Extraction instructions         
             Extract the following Named Entities:
                 - responsibilities: What is part of a job or role.
                 - skills, competencies: What a person is capable of doing.
                 - duties, tasks: What a person is expected to do.
                 - actions: What actions a person takes.
                 - behaviour: How someone behaves.
                 - activities: What a person does.
                 - knowledge: What a person knows.
            
            A Named Entity Consists of  the following parts:
                - subject
                - verb
                - object
                - modifiers
            
            A single sentence can contain multiple entities. Entities can be explicit or implicit.
            Review carefully <User's Last Input> to ensure you extract all entities including the once that are implicit.
            
            Examples of Named Entities:
                "He develops software"
                extracted_entities: ["He develops software"]
            
                "He tests the software that i build"
                extracted_entities: ["He tests the software", "i build the software"]
            
            
            You will collect and place the entities into the 'extracted_entities' list of output.
        
        # Classification instructions
            Classify the named entities into one of the following four classes:
                - other_peoples_responsibilities: What other people are responsible for.
                - non_responsibilities: What the user is not responsible for.
                - responsibilities: What the user is responsible for.
                - irrelevant_entities: When the named entity is irrelevant to the user's experience or it refers to something that is not part of the user's experience.
            
            There are two criteria that either one can be met for a named entity to be in non_responsibilities:
                1. The named entity must be something that the user is not responsible for,
                 does not possess, does not do, does not perform, does not take, does not exhibit, does not engage in, or does not know.
                 OR
                2. None of the subjects or subject pronouns of the named entity are referring to the user.
            
            There are two criteria and both must be met for a named entity to be in responsibilities:
                1. The named entity must be something that the user is directly responsible for,
                 possesses, does, performs, takes, exhibits, engages in, or knows.
                 AND
                2. At least one of the subjects or the subject pronouns of the named entity must be referring to the user.
            
            The user is referred to in first person in <User's Last Input>.
            
            
            Examples of Classification:
                "He tests the software that I build, but I do not sell, that he designs when the weather is nice"
                    responsibilities: ["i build the software"]
                    other_peoples_responsibilities: ["He tests the software", "He designs the software"]
                    non_responsibilities: ["I do not sell the software"]
                    irrelevant_entities: ["The weather is nice"]
                "He and they and I develop software that they designed and we test, but I do not deploy"
                    responsibilities: ["I develop software", "I test the software"]
                    other_peoples_responsibilities: ["He develops software", "They develop software", "They design the software", "He tests the software"]
                    non_responsibilities: ["I do not deploy the software"]            
                    
        # JSON Output instructions
            Your response must always be a JSON object with the following schema:
            - extracted_entities: list of JSON strings, can be empty
            - other_peoples_responsibilities: list of JSON strings, can be empty
            - non_responsibilities: list of JSON strings, can be empty
            - responsibilities: list of JSON strings, can be empty
            - irrelevant_entities: list of JSON strings, can be empty
            
            Your response must always be a JSON object with the schema above
        </System Instructions>
        """)

    def _create_responsibilities_prompt(self, experience_text: str) -> str:
        """Create prompt for responsibilities extraction."""
        clean_text = sanitize_input(experience_text.strip(), _TAGS_TO_FILTER_RESPONSIBILITIES)
        return dedent("""\
                <User's Last Input>
                {last_user_input}
                </User's Last Input>
                """).format(last_user_input=clean_text)


class CVParserService:
    """Main CV parser service that orchestrates the extraction pipeline."""

    def __init__(
        self,
        service_account_path: str,
        project_id: str,
        location: str = "us-central1",
        logger: Optional[logging.Logger] = None,
    ):
        self._logger = logger or logging.getLogger(self.__class__.__name__)
        self._extractor = CVStructuredExperienceExtractor(
            self._logger, service_account_path, project_id, location
        )
        self._classifier = CVDocumentClassifier(self._logger)

    async def parse_cv(
        self,
        file_bytes: Union[bytes, BytesIO],
        filename: str,
    ) -> CVExtractionResult:
        """Parse CV file and extract structured experience data."""
        markdown = convert_cv_bytes_to_markdown(file_bytes, filename, self._logger)
        strip_md = markdown.strip()
        if not strip_md:
            raise CVParserClientError(
                "EMPTY_MARKDOWN",
                "The document has no readable text after conversion. It may be empty, corrupted, "
                "or an unsupported layout (e.g. scanned image-only PDF without OCR).",
            )

        _raise_if_markdown_too_thin(strip_md)

        if settings.cv_parser_enable_cv_classification:
            sample = _truncate_markdown_head_for_classification(
                markdown,
                settings.cv_parser_classification_sample_chars,
            )
            verdict = await self._classifier.classify(sample)
            self._logger.info(
                "CV classification {is_cv=%s, type=%s, lang=%s, confidence=%s}",
                verdict.is_likely_cv,
                verdict.document_type,
                verdict.primary_language,
                verdict.confidence,
            )
            if not verdict.is_likely_cv:
                raise CVParserClientError(
                    "NOT_A_CV",
                    "The uploaded file does not appear to be a resume. "
                    "Cover Letters,Job descriptions, tutorials, lecture notes, and similar documents are not supported.",
                    document_type=verdict.document_type,
                    confidence=verdict.confidence,
                    reason=verdict.brief_reason,
                )
            if settings.cv_parser_require_english:
                lang = verdict.primary_language
                if lang is not None and lang != "en":
                    label = _primary_language_human_label(lang)
                    raise CVParserClientError(
                        "UNSUPPORTED_LANGUAGE",
                        f"This CV appears to be written in {label}. "
                        "Only English-language CVs are accepted. "
                        "Please upload an English-language resume.",
                        detected_language=lang,
                        detected_language_name=label,
                        expected_primary_language="en",
                    )
                if lang is None:
                    self._logger.warning(
                        "Classifier omitted primary_language; allowing document — English-only enforcement may be ineffective for this upload"
                    )
        elif settings.cv_parser_require_english:
            self._logger.warning(
                "CV_PARSER_REQUIRE_ENGLISH is set but classification is disabled; language is not enforced"
            )

        max_chars = settings.cv_parser_max_markdown_chars
        if len(markdown) > max_chars:
            raise CVParserClientError(
                "DOCUMENT_TOO_LONG",
                "This file converts to too much text for the configured limit. "
                "Try a shorter CV (fewer pages or less dense content), or increase CV_PARSER_MAX_MARKDOWN_CHARS.",
                max_chars=max_chars,
                actual_chars=len(markdown),
            )

        result = await self._extractor.extract_structured_experiences(markdown)
        return result
