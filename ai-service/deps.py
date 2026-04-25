"""
Auth dependencies: validate JWT (same format as the identity service).
"""

from __future__ import annotations

import logging
import uuid
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from database import DocumentStore
from exceptions import UnauthorizedError
from models import AccessTokenPayload
from services.jwt_decode import decode_access_token

logger = logging.getLogger(__name__)

bearer = HTTPBearer(auto_error=False)


def get_doc_store(request: Request) -> DocumentStore:
    return request.app.state.doc_store  # type: ignore[no-any-return]


async def get_token_payload(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> AccessTokenPayload:
    if creds is None or not creds.credentials:
        raise UnauthorizedError("Not authenticated")
    from config import get_settings  # local import to avoid cycles at import time

    s = get_settings()
    try:
        return decode_access_token(
            creds.credentials, secret=s.jwt_secret, algorithm=s.jwt_algorithm
        )
    except UnauthorizedError:
        raise


def get_user_id(
    p: Annotated[AccessTokenPayload, Depends(get_token_payload)]
) -> uuid.UUID:
    return uuid.UUID(p.sub)


CurrentUser = Annotated[AccessTokenPayload, Depends(get_token_payload)]
UserId = Annotated[uuid.UUID, Depends(get_user_id)]
DocStoreDep = Annotated[DocumentStore, Depends(get_doc_store)]


__all__ = [
    "CurrentUser",
    "DocStoreDep",
    "UserId",
    "get_doc_store",
    "get_token_payload",
]
