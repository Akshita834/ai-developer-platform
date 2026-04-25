"""Custom application exceptions and HTTP error mapping.

These errors are converted to proper JSON responses in :mod:`main`.
"""

from __future__ import annotations


class AppException(Exception):
    """Base for domain errors; carries a safe client-facing message and HTTP code."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        self.message: str = message
        self.status_code: int = status_code
        super().__init__(message)


class ConflictError(AppException):
    """Resource already exists (e.g. email taken)."""

    def __init__(self, message: str = "Resource already exists") -> None:
        super().__init__(message, status_code=409)


class NotFoundError(AppException):
    """Resource not found."""

    def __init__(self, message: str = "Not found") -> None:
        super().__init__(message, status_code=404)


class UnauthorizedError(AppException):
    """Invalid credentials or token."""

    def __init__(self, message: str = "Could not validate credentials") -> None:
        super().__init__(message, status_code=401)


class ForbiddenError(AppException):
    """Action not allowed for this user."""

    def __init__(self, message: str = "Forbidden") -> None:
        super().__init__(message, status_code=403)
