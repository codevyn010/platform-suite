"""Structured client-facing errors from the CV parser."""


from typing import Any


class CVParserClientError(Exception):
    """Raised for predictable validation/document errors; maps to HTTP 4xx with stable ``code``."""

    def __init__(self, code: str, message: str, **extra: Any):
        super().__init__(message)
        self.code = code
        self.message = message
        self.extra = extra
