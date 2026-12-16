from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"


class OcrText(BaseModel):
    text: str
    confidence: float


class BookMatch(BaseModel):
    title: str
    author: str
    isbn13: Optional[str] = None
    score: float = Field(description="Fuzzy match score from 0 to 1")


class Spine(BaseModel):
    index: int = Field(description="Position on the shelf, left to right")
    bbox: list[int] = Field(description="[x1, y1, x2, y2] in the (resized) photo")
    detection_confidence: float
    ocr: list[OcrText]
    matches: list[BookMatch] = Field(description="Best guesses, highest score first")


class ScanResult(BaseModel):
    image_width: int
    image_height: int
    spines_detected: int
    spines_matched: int
    processing_seconds: float
    spines: list[Spine]


class ScanJob(BaseModel):
    job_id: str
    status: JobStatus
    created_at: datetime
    queue_position: Optional[int] = Field(
        default=None, description="Jobs ahead of this one; only set while queued"
    )
    result: Optional[ScanResult] = None
    error: Optional[str] = None
