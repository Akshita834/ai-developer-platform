"""
Google Gemini (``google-generativeai``) client: generate, stream, and count tokens.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
from typing import Any, AsyncIterator, TypeVar

import google.generativeai as genai
from google.api_core import exceptions as google_exceptions
from pydantic import BaseModel, ValidationError

from config import Settings, get_settings
from exceptions import UpstreamError

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


def _configure(settings: Settings | None = None) -> None:
    s = settings or get_settings()
    genai.configure(api_key=s.gemini_api_key)


def _get_model(settings: Settings | None = None) -> genai.GenerativeModel:
    s = settings or get_settings()
    _configure(s)
    return genai.GenerativeModel(s.gemini_model)


def _unwrap_text(response: Any) -> str:
    try:
        return (response.text or "").strip()
    except (ValueError, AttributeError) as e:
        logger.warning("Gemini response had no text part: %s", e)
        return ""


def _parse_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    m = re.search(r"\{[\s\S]*\}", text)
    if m:
        text = m.group(0)
    return json.loads(text)


async def generate_text(prompt: str, settings: Settings | None = None) -> str:
    """
    Run a one-shot text generation (blocking client → thread pool).
    """
    s = settings or get_settings()
    m = _get_model(s)

    def _call() -> str:
        res = m.generate_content(prompt)
        return _unwrap_text(res)

    try:
        return await asyncio.to_thread(_call)
    except google_exceptions.GoogleAPIError as e:
        raise UpstreamError(f"Gemini API error: {e!s}") from e
    except Exception as e:  # noqa: BLE001
        logger.exception("Unexpected Gemini error")
        raise UpstreamError(f"Gemini request failed: {e!s}") from e


async def generate_json(
    prompt: str, response_model: type[T], settings: Settings | None = None
) -> T:
    """
    Ask Gemini to return **only** JSON, then validate with the given Pydantic model.
    """
    s = settings or get_settings()
    m = _get_model(s)
    full = f"{prompt}\n\nReturn **only** a single JSON object, no markdown fences."

    def _call() -> T:
        res = m.generate_content(full)
        raw = _unwrap_text(res)
        if not raw:
            msg = "Empty model output"
            raise UpstreamError(msg)
        data = _parse_json_object(raw)
        return response_model.model_validate(data)

    try:
        return await asyncio.to_thread(_call)
    except (json.JSONDecodeError, ValidationError) as e:
        raise UpstreamError(f"Invalid JSON from model: {e!s}") from e
    except google_exceptions.GoogleAPIError as e:
        raise UpstreamError(f"Gemini API error: {e!s}") from e
    except UpstreamError:
        raise
    except Exception as e:  # noqa: BLE001
        raise UpstreamError(f"Model output error: {e!s}") from e


async def count_tokens_for_prompt(
    text: str, settings: Settings | None = None
) -> int:
    """Return token count (Gemini ``count_tokens``) in a background thread."""
    s = settings or get_settings()
    m = _get_model(s)

    def _count() -> int:
        return int(m.count_tokens(text).total_tokens)  # type: ignore[union-attr]

    try:
        return await asyncio.to_thread(_count)
    except Exception as e:  # noqa: BLE001
        logger.debug("count_tokens failed: %s", e)
        return 0


async def stream_generate(
    prompt: str, settings: Settings | None = None
) -> AsyncIterator[str]:
    """
    Stream from Gemini (``stream=True``) and yield one word at a time for SSE.

    A background thread runs the blocking iterator and forwards chunks to an
    :class:`asyncio.Queue` so the event loop is not blocked for the full turn.
    """
    s = settings or get_settings()
    m = _get_model(s)
    loop = asyncio.get_running_loop()
    q: asyncio.Queue[object] = asyncio.Queue(maxsize=256)
    _end = object()

    def _put(item: object) -> None:
        fut = asyncio.run_coroutine_threadsafe(q.put(item), loop)
        fut.result(timeout=120.0)

    def _worker() -> None:
        try:
            for part in m.generate_content(prompt, stream=True):
                if part.text:  # type: ignore[union-attr]
                    _put(str(part.text))
        except BaseException as e:  # noqa: BLE001
            _put(e)
        finally:
            _put(_end)

    threading.Thread(target=_worker, name="gemini-stream", daemon=True).start()
    while True:
        item = await q.get()
        if item is _end:
            break
        if isinstance(item, UpstreamError):
            raise item
        if isinstance(item, BaseException):
            if isinstance(item, google_exceptions.GoogleAPIError):
                raise UpstreamError(f"Gemini stream error: {item!s}") from item
            raise UpstreamError(f"Stream failed: {item!s}") from item
        for word in str(item).split(" "):
            if word:
                yield word + " "


# noqa: the queue holds heterogenous sentinel / error / str chunks


__all__ = [
    "count_tokens_for_prompt",
    "generate_json",
    "generate_text",
    "stream_generate",
    "_get_model",  # tests may patch
]
