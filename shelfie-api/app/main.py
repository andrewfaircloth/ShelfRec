from fastapi import BackgroundTasks, FastAPI, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from .jobs import create_job, get_job, run_scan_job
from .schemas import JobStatus, ScanJobResponse, ScanResultResponse

app = FastAPI(title="Shelfie API")

# Lock this down to your actual website domain(s) before going live.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://yourwebsite.com"],
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/scan", response_model=ScanJobResponse)
async def scan(file: UploadFile, background_tasks: BackgroundTasks) -> ScanJobResponse:
    if file.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(status_code=400, detail="Upload a JPEG, PNG, or WebP image")

    image_bytes = await file.read()
    job_id = create_job()

    # For real traffic, replace this with a Celery/RQ task so long-running
    # scans don't tie up the API server's worker processes.
    background_tasks.add_task(run_scan_job, job_id, image_bytes)

    return ScanJobResponse(job_id=job_id, status=JobStatus.queued)


@app.get("/status/{job_id}", response_model=ScanResultResponse)
def status(job_id: str) -> ScanResultResponse:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown job id")
    return job