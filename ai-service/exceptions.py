"""
Domain exceptions mapped to HTTP by :mod:`main`.
"""

from __future__ import annotations


class AppException(Exception):
    """Error with a public ``message`` and ``status_code`` for JSON responses."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        self.message: str = message
        self.status_code: int = status_code
        super().__init__(message)


class UnauthorizedError(AppException):
    def __init__(self, message: str = "Could not validate credentials") -> None:
        super().__init__(message, status_code=401)


class BadRequestError(AppException):
    def __init__(self, message: str = "Bad request") -> None:
        super().__init__(message, status_code=400)


class NotFoundError(AppException):
    def __init__(self, message: str = "Not found") -> None:
        super().__init__(message, status_code=404)


class UpstreamError(AppException):
    """Gemini, embedding model, or database failure (generic 502)."""

    def __init__(self, message: str = "Upstream service error") -> None:
        super().__init__(message, status_code=502)
