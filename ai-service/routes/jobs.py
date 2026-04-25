"""
Celery job status (result backend).
"""

from __future__ import annotations

import logging

from fastapi import APIRouter
from celery.result import AsyncResult

from celery_entry import celery_app
from deps import CurrentUser
from models import JobStatusResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/jobs", tags=["jobs"])


def _status_for_result(r: AsyncResult) -> JobStatusResponse:
    st = r.state
    if st == "PENDING":
        return JobStatusResponse(job_id=r.id, status="pending", result=None, error=None)
    if st == "STARTED":
        return JobStatusResponse(job_id=r.id, status="started", result=None, error=None)
    if st == "SUCCESS":
        return JobStatusResponse(
            job_id=r.id,
            status="completed",
            result=r.result,
            error=None,
        )
    if st == "FAILURE":
        err = str(r.info) if r.info is not None else "failure"
        return JobStatusResponse(
            job_id=r.id,
            status="failed",
            result=None,
            error=err,
        )
    return JobStatusResponse(
        job_id=r.id,
        status=str(st).lower(),
        result=None,
        error=None,
    )


@router.get(
    "/{job_id}/status",
    response_model=JobStatusResponse,
    summary="Poll a background job (ingest / doc generation) by Celery id",
)
async def get_job_status(
    job_id: str,
    _user: CurrentUser,
) -> JobStatusResponse:
    r = AsyncResult(job_id, app=celery_app)
    return _status_for_result(r)
