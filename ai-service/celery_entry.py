"""
Celery application for the AI worker (kept separate from FastAPI to avoid heavy imports).
"""

from __future__ import annotations

import logging
import os
import sys

from celery import Celery

# Ensure project root is on path when running ``celery -A celery_entry:celery_app``
_BASE = os.path.dirname(os.path.abspath(__file__))
if _BASE not in sys.path:
    sys.path.insert(0, _BASE)

from config import get_settings  # noqa: E402

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))

_s = get_settings()
celery_app: Celery = Celery(
    "ai",
    broker=_s.celery_broker_url,
    backend=_s.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    result_extended=True,
)

# Register task modules after ``celery_app`` exists to avoid import cycles.
import tasks  # noqa: E402, F401, I001

__all__ = ["celery_app"]
