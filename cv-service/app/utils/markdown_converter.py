"""Convert CV file bytes to markdown using MarkItDown."""

import logging
from io import BytesIO
from typing import Union

from markitdown import MarkItDown


_converter: MarkItDown | None = None
_converter_factory_ref: type | None = None


def _get_markitdown() -> MarkItDown:
    """Get or create MarkItDown converter instance."""
    global _converter, _converter_factory_ref
    if _converter is None or _converter_factory_ref is not MarkItDown:
        _converter = MarkItDown()
        _converter_factory_ref = MarkItDown
    return _converter


def convert_cv_bytes_to_markdown(
    file_bytes: Union[bytes, BytesIO],
    filename: str,
    logger: logging.Logger,
) -> str:
    """Convert CV bytes to Markdown using MarkItDown. Accepts raw bytes or BytesIO; filename is used to infer file type."""
    logger.info("Converting file to markdown {filename='%s'}", filename)
    stream = file_bytes if isinstance(file_bytes, BytesIO) else BytesIO(file_bytes)
    converter = _get_markitdown()
    logger.debug("Using converter: %s", type(converter).__name__)
    result = converter.convert_stream(stream, filename=filename)
    markdown_text = getattr(result, "markdown", None) or getattr(result, "text_content", "")
    markdown_text = markdown_text or ""
    logger.info("Markdown conversion done {length_chars=%s}", len(markdown_text))
    logger.debug("Markdown conversion success {filename='%s', length_chars=%s}", filename, len(markdown_text))
    return markdown_text
