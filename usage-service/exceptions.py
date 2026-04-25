"""Application-level errors (mapped to JSON in :mod:`main`)."""

from __future__ import annotations


class AppException(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        self.message: str = message
        self.status_code: int = status_code
        super().__init__(message)


class UnauthorizedError(AppException):
    """Invalid or missing JWT (HTTP 401)."""

    def __init__(self, message: str = "Could not validate credentials") -> None:
        super().__init__(message, 401)


class ForbiddenError(AppException):
    def __init__(self, message: str = "Forbidden") -> None:
        super().__init__(message, 403)


class NotFoundError(AppException):
    def __init__(self, message: str = "Not found") -> None:
        super().__init__(message, 404)


class RateLimitError(AppException):
    """HTTP 429 — daily quota exceeded; ``retry_after`` is seconds (Retry-After header)."""

    def __init__(self, message: str, retry_after: int) -> None:
        self.retry_after: int = max(0, int(retry_after))
        super().__init__(message, 429)
