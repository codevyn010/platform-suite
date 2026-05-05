"""Vertex AI Gemini LLM helpers."""

import logging
from typing import Optional

from vertexai.generative_models import GenerativeModel, GenerationConfig

from app.config import settings


async def call_gemini_llm(
    system_instructions: str,
    user_prompt: str,
    model_name: Optional[str] = None,
    temperature: Optional[float] = None,
    max_output_tokens: Optional[int] = None,
    logger: Optional[logging.Logger] = None,
) -> str:
    """Call Gemini LLM via Vertex AI. Uses config defaults when arguments are not provided."""
    _model = model_name if model_name is not None else settings.cv_parser_llm_model
    _temperature = temperature if temperature is not None else settings.cv_parser_llm_temperature
    _max_tokens = max_output_tokens if max_output_tokens is not None else settings.cv_parser_llm_max_output_tokens
    try:
        model = GenerativeModel(
            model_name=_model,
            system_instruction=system_instructions,
            generation_config=GenerationConfig(
                temperature=_temperature,
                max_output_tokens=_max_tokens,
                response_mime_type="application/json",
            ),
        )
        response = await model.generate_content_async(user_prompt)
        return response.text
    except Exception as e:
        if logger:
            logger.error("LLM call failed: %s", e)
        raise
