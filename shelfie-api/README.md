# Shelfie API

Upload a photo of a bookshelf and get back the books on it. This wraps the
vendored [`bookshelf_scanner`](https://github.com/Jybbs/shelfie) package in a
FastAPI service that runs in Docker and deploys to Render.

**Pipeline:** photo → YOLO spine segmentation → EasyOCR on each spine →
fuzzy match against `books.duckdb` (~59k unique titles) → list of books.

Everything runs in memory: no temp files, and the models load once at startup.

## Run it locally

```bash
cd shelfie-api
docker build -t shelfie-api .
docker run --rm -p 8000:8000 -e ALLOWED_ORIGINS=http://localhost:3000 shelfie-api
```

The first build takes several minutes (it downloads PyTorch and the OCR weights). Once the
log says `Application startup complete`, open http://localhost:8000/docs to
try it in the browser, or:

```bash
curl -X POST "http://localhost:8000/scan?wait=true" \
  -F "file=@bookshelf_scanner/images/Bookcases/IMG_1538.JPG"
```

## API

| Method | Path | What it does |
| --- | --- | --- |
| `GET` | `/health` | `{"status": "ok"}` once models are loaded |
| `POST` | `/scan` | Multipart upload, field name `file` (JPEG/PNG/WebP/HEIC). Returns a job (`202`) |
| `GET` | `/scan/{job_id}` | Job status and, when `done`, the result |
| `GET` | `/docs` | Interactive Swagger UI |

A scan takes about **1–1.5 minutes on one CPU** for a full bookcase, so the
API is asynchronous: `POST /scan` returns immediately with a `job_id`, and
you poll `GET /scan/{job_id}` every few seconds until `status` is `done` or
`failed`. Scans run one at a time; `queue_position` tells you how many are
ahead. Add `?wait=true` to `POST /scan` to block until it finishes (up to 5
minutes), which is handy with curl but not recommended from a browser.

If `API_KEY` is set, send it as an `X-API-Key` header on `/scan` requests.

Example result (trimmed):

```json
{
  "job_id": "6f8a9431fe534040859fa6d64e20f74f",
  "status": "done",
  "result": {
    "image_width": 1800,
    "image_height": 2400,
    "spines_detected": 106,
    "spines_matched": 56,
    "processing_seconds": 77.4,
    "spines": [
      {
        "index": 17,
        "bbox": [612, 140, 655, 760],
        "detection_confidence": 0.91,
        "ocr": [{"text": "the BOMB", "confidence": 0.88}, {"text": "THEODORE", "confidence": 0.95}],
        "matches": [
          {"title": "The Bomb", "author": "Theodore Taylor", "isbn13": "9780152008673", "score": 1.0}
        ]
      }
    ]
  }
}
```

`matches` is sorted best first. Scores under ~0.7 are often wrong guesses, so
show those as "maybe" in the UI. `bbox` is in the coordinates of the photo
after resizing (see `image_width`/`image_height`), so you can draw boxes on it.

### Calling it from the Next.js site

```js
async function scanShelf(file) {
  const body = new FormData();
  body.append("file", file);
  const headers = { "X-API-Key": process.env.NEXT_PUBLIC_SHELFIE_API_KEY };
  const api = process.env.NEXT_PUBLIC_SHELFIE_API_URL;

  let job = await (await fetch(`${api}/scan`, { method: "POST", body, headers })).json();
  while (job.status === "queued" || job.status === "running") {
    await new Promise((r) => setTimeout(r, 3000));
    job = await (await fetch(`${api}/scan/${job.job_id}`, { headers })).json();
  }
  if (job.status === "failed") throw new Error(job.error);
  return job.result;
}
```

A key sent from the browser is visible to anyone who opens dev tools. For
real protection, call the API from a Next.js route handler instead and keep
the key in a server-only env var.

## Deploy to Render

1. Commit and push this folder and `render.yaml` (at the repo root) to GitHub.
   `books.duckdb` (70 MB) and the `.onnx` model must be committed, since
   Render builds from the repo.
2. In Render: **New + → Blueprint**, choose the repo. Render reads
   `render.yaml` and creates the `shelfie-api` web service.
3. When prompted, set `ALLOWED_ORIGINS` to your site's URL(s), comma-separated,
   e.g. `https://shelfie.vercel.app,http://localhost:3000`.
4. Wait for the first build and deploy (several minutes). Check
   `https://<service>.onrender.com/health`.
5. Copy the generated `API_KEY` from the service's **Environment** tab into
   the website's env vars, with the service URL.

To set it up by hand instead of using the blueprint: **New + → Web Service**,
pick the repo, choose **Docker** as the language, set **Dockerfile path** to
`shelfie-api/Dockerfile` and **Docker build context** to `shelfie-api`,
health check path `/health`, and add the env vars below.

**Instance size:** the loaded models need ~1.1 GB of RAM, so use the
**Standard** plan (2 GB) or larger. Free and Starter (512 MB) run out of memory.
Pro (2 CPUs) roughly halves scan time; set `OMP_NUM_THREADS=2` if you use it.

### Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `ALLOWED_ORIGINS` | `http://localhost:3000` | Comma-separated origins allowed by CORS (`*` for any) |
| `API_KEY` | unset | If set, required in the `X-API-Key` header |
| `MAX_UPLOAD_MB` | `15` | Reject larger uploads |
| `MAX_IMAGE_SIDE` | `2400` | Photos are shrunk to this longest side before scanning. Lower is faster but matches far fewer books (1600 px matched ~70% fewer on the sample) |
| `OMP_NUM_THREADS` | `1` | CPU threads for OCR; match your instance's CPU count |
| `JOB_TTL_SECONDS` | `3600` | How long finished results stay available |
| `PORT` | `8000` | Set automatically by Render |

## Tuning accuracy

OCR preprocessing (shadow removal, CLAHE, contrast, and so on) is configured
in `app/config.py` → `EXTRACTOR_CONFIG_OVERRIDE`, layered over
`bookshelf_scanner/config/extractor.yml`. All steps are off by default. To
find better values, run the scanner's `ConfigOptimizer` locally on your own
shelf photos, then copy the winning settings into that dict. Match strictness
is `FUZZY_MATCHER_CONFIG` in the same file.

## Notes and limits

- Jobs live in memory: a restart or redeploy drops in-flight scans and
  results. Run a single instance; to scale out, move the job store
  (`app/jobs.py`) to Redis or Postgres.
- `app/pipeline.py` calls the scanner's segmenter, OCR and matcher directly
  instead of its file-based CLI flow. It also fixes two segmenter issues for
  server use: a >4 GB memory spike from full-size masks, and books at the
  photo's edge being cropped from negative coordinates (which can produce empty images).
- `bookshelf_scanner/` is vendored unchanged from the upstream repo (GPL-3.0,
  see its `LICENSE`).
