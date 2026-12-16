import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware

from .config import ALLOWED_ORIGINS, API_KEY, MAX_UPLOAD_MB
from .jobs import JobManager, QueueFullError
from .pipeline import ScanPipeline
from .schemas import JobStatus, ScanJob

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("shelfie.api")

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}
MAX_UPLOAD_BYTES = int(MAX_UPLOAD_MB * 1024 * 1024)
MAX_WAIT_SECONDS = 300

state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the YOLO model, EasyOCR and the 76k-book index once, before the
    # server starts accepting requests. Takes ~10-30s on a cold start.
    log.info("Loading scan pipeline...")
    pipeline = await asyncio.to_thread(ScanPipeline)
    state["jobs"] = JobManager(pipeline)
    yield
    state["jobs"].shutdown()


app = FastAPI(
    title="Shelfie API",
    description="Upload a photo of a bookshelf and get back the books on it.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def require_api_key(x_api_key: str | None = Header(default=None)):
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing X-API-Key")


def jobs() -> JobManager:
    return state["jobs"]


@app.get("/")
def root() -> dict:
    return {"name": "Shelfie API", "docs": "/docs", "health": "/health"}


@app.get("/health")
def health() -> dict:
    return {"status": "ok" if "jobs" in state else "loading"}


@app.post(
    "/scan",
    response_model=ScanJob,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
)
async def create_scan(
    file: UploadFile = File(..., description="Photo of a bookshelf (JPEG, PNG or WebP)"),
    wait: bool = Query(
        False,
        description=f"Hold the request open until the scan finishes (up to {MAX_WAIT_SECONDS}s) "
        "instead of returning immediately. Handy for quick tests.",
    ),
) -> ScanJob:
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Upload a JPEG, PNG, WebP or HEIC image")

    image_bytes = await _read_limited(file)

    try:
        job = jobs().submit(image_bytes)
    except QueueFullError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if wait:
        job = await _wait_for(job.job_id)
    return job


@app.get("/scan/{job_id}", response_model=ScanJob, dependencies=[Depends(require_api_key)])
def get_scan(job_id: str) -> ScanJob:
    job = jobs().get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown or expired job id")
    return job


async def _read_limited(file: UploadFile) -> bytes:
    chunks, size = [], 0
    while chunk := await file.read(1024 * 1024):
        size += len(chunk)
        if size > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail=f"Image is larger than {MAX_UPLOAD_MB:g} MB")
        chunks.append(chunk)
    if size == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    return b"".join(chunks)


async def _wait_for(job_id: str) -> ScanJob:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + MAX_WAIT_SECONDS
    while True:
        job = jobs().get(job_id)
        if job.status in (JobStatus.done, JobStatus.failed) or loop.time() > deadline:
            return job
        await asyncio.sleep(0.5)
