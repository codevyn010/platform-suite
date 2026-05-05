"""Input sanitization for prompt templates."""

import re


def sanitize_input(input_str: str, tags_to_filter: list[str]) -> str:
    """Remove opening and closing tags (e.g. <tag>, </tag>) from the input string."""
    for tag in tags_to_filter:
        input_str = re.sub(re.escape(f"<{tag}>"), "", input_str, flags=re.IGNORECASE)
        input_str = re.sub(re.escape(f"</{tag}>"), "", input_str, flags=re.IGNORECASE)
    return input_str
