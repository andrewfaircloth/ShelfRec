import shutil
import uuid
from pathlib import Path
from typing import Dict

import cv2
from bookshelf_scanner import BookSegmenter, FuzzyMatcher, TextExtractor

from .config import EXTRACTOR_CONFIG_OVERRIDE, FUZZY_MATCHER_CONFIG
from .schemas import BookMatch, JobStatus, ScanResultResponse

JOBS_ROOT = Path("/tmp/shelfie_jobs")
JOBS_ROOT.mkdir(parents=True, exist_ok=True)

# In-memory job store. Fine for a single container / low traffic.
# Swap for Redis (or a DB row) once you run more than one worker process,
# so job status is visible across processes/instances.
_JOBS: Dict[str, ScanResultResponse] = {}

# Loaded once at import time so model weights aren't reloaded per request.
_segmenter = BookSegmenter()
_extractor = TextExtractor()


def create_job() -> str:
    job_id = str(uuid.uuid4())
    _JOBS[job_id] = ScanResultResponse(job_id=job_id, status=JobStatus.queued)
    return job_id


def get_job(job_id: str) -> ScanResultResponse | None:
    return _JOBS.get(job_id)


def run_scan_job(job_id: str, image_bytes: bytes) -> None:
    """
    Runs synchronously inside a FastAPI BackgroundTask (or a worker if you've
    wired up Celery/RQ). Chains segmentation -> OCR -> fuzzy matching.

    NOTE: shelfie's TextExtractor and FuzzyMatcher were built around reading
    and writing intermediate files on disk rather than passing data in-memory
    (the repo's own README flags this under "Future Work"). This function
    works WITH that by giving each job its own temp directory. Check
    bookshelf_scanner/core/text_extractor and /fuzzy_matcher for the exact
    constructor/method signatures in case they differ from what's used below
    -- the public README doesn't document every parameter.
    """
    job = _JOBS[job_id]
    job.status = JobStatus.running

    job_dir = JOBS_ROOT / job_id
    spines_dir = job_dir / "books"
    spines_dir.mkdir(parents=True, exist_ok=True)

    try:
        # 1. Decode the uploaded image and run spine segmentation in-memory.
        import numpy as np

        image_array = np.frombuffer(image_bytes, dtype=np.uint8)
        image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("Could not decode uploaded image")

        spines, bboxes, confidences = _segmenter.segment(image)

        # 2. Write each cropped spine to disk so TextExtractor can find it
        #    the same way it does in the repo's documented usage.
        for i, spine in enumerate(spines):
            cv2.imwrite(str(spines_dir / f"spine_{i:03d}.jpg"), spine)

        # 3. Run OCR in headless mode against this job's spine images.
        image_files = _extractor.find_image_files(subdirectory=str(spines_dir))
        _extractor.run_headless_mode(
            image_files=image_files,
            config_override=EXTRACTOR_CONFIG_OVERRIDE,
        )

        # 4. Fuzzy-match extracted text against the known-books database.
        matcher = FuzzyMatcher(**FUZZY_MATCHER_CONFIG)
        raw_results = matcher.match_books()  # adjust if this needs a path arg

        matches = [
            BookMatch(
                spine_index=i,
                extracted_text=r.get("text", ""),
                matched_title=r.get("matched_title"),
                match_score=r.get("score"),
            )
            for i, r in enumerate(raw_results or [])
        ]

        job.matches = matches
        job.status = JobStatus.done

    except Exception as exc:  # noqa: BLE001 - surface any failure to the client
        job.status = JobStatus.failed
        job.error = str(exc)

    finally:
        # Clean up the temp files for this job. Comment this out if you want
        # to inspect intermediate output while developing.
        shutil.rmtree(job_dir, ignore_errors=True)