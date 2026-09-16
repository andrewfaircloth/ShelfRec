your-project/
├── website/                      # your existing frontend (React, Next.js, static, whatever it is)
│   ├── src/
│   ├── package.json
│   └── ...
│
├── shelfie-api/                  # the API wrapper around the shelfie pipeline
│   ├── app/
│   │   ├── main.py               # FastAPI app, POST /scan, GET /status/{job_id}
│   │   ├── config.py             # fixed preprocessing params baked in from params.yml
│   │   ├── jobs.py               # background task / queue logic for async scans
│   │   └── schemas.py            # request/response Pydantic models
│   ├── bookshelf_scanner/        # the actual shelfie package, either vendored in or pip-installed from the repo
│   ├── weights/                  # YOLOv8 weights baked into the image
│   ├── data/
│   │   └── books.duckdb          # known-books database
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── poetry.lock
│
├── docker-compose.yml            # optional: spin up api + redis locally for dev
└── README.md