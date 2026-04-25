"""
Local ``sentence-transformers`` embeddings (``all-MiniLM-L6-v2``, 384-dim).
"""

from __future__ import annotations

import asyncio
import logging
import threading

import numpy as np
from config import get_settings
from sentence_transformers import SentenceTransformer

from exceptions import UpstreamError

logger = logging.getLogger(__name__)

_model: SentenceTransformer | None = None
_model_lock: threading.Lock = threading.Lock()


def _load_model() -> SentenceTransformer:
    global _model  # noqa: PLW0603
    with _model_lock:
        if _model is not None:
            return _model
        s = get_settings()
        logger.info(
            "Loading SentenceTransformer %s (first call may take a while).",
            s.embedding_model,
        )
        _model = SentenceTransformer(
            s.embedding_model,
            device="cpu",
        )
        return _model


def _encode_sync(texts: list[str], normalize: bool) -> list[list[float]]:
    m = _load_model()
    ar = m.encode(  # type: ignore[no-untyped-call]
        texts,
        convert_to_numpy=True,
        normalize_embeddings=normalize,
        show_progress_bar=False,
    )
    if not isinstance(ar, np.ndarray):
        ar = np.asarray(ar)
    return [a.astype(float).tolist() for a in ar]


async def encode_texts(
    texts: list[str], *, normalize: bool = True
) -> list[list[float]]:
    if not texts:
        return []
    for t in texts:
        if not t or not t.strip():
            msg = "encode_texts: empty string in list"
            raise UpstreamError(msg)
    try:
        return await asyncio.to_thread(
            _encode_sync,
            [t[:50_000] for t in texts],  # bound memory
            normalize,
        )
    except Exception as e:  # noqa: BLE001
        raise UpstreamError(f"Embedding failed: {e!s}") from e


async def encode_one(text: str) -> list[float]:
    v = await encode_texts([text], normalize=True)
    return v[0]


__all__ = ["encode_one", "encode_texts", "_load_model"]
