from enum import Enum
from typing import Optional

from pydantic import BaseModel


class JobStatus(str, Enum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"


class BookMatch(BaseModel):
    spine_index: int
    extracted_text: str
    matched_title: Optional[str] = None
    match_score: Optional[float] = None


class ScanJobResponse(BaseModel):
    job_id: str
    status: JobStatus


class ScanResultResponse(BaseModel):
    job_id: str
    status: JobStatus
    matches: list[BookMatch] = []
    error: Optional[str] = None