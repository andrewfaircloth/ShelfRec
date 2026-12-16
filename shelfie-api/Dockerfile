# Shelfie API: FastAPI + the vendored bookshelf_scanner package.
# Build:  docker build -t shelfie-api .
# Run:    docker run -p 8000:8000 shelfie-api

FROM python:3.12-slim

# Where pip gets torch from. The default CPU-only index keeps the image ~1.5 GB
# smaller than the CUDA build; override only if that index is unreachable.
ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    EASYOCR_MODULE_PATH=/opt/easyocr \
    OMP_NUM_THREADS=1 \
    PORT=8000

# libglib is needed by OpenCV even in its headless build.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN pip install torch==2.6.0 torchvision==0.21.0 --index-url ${TORCH_INDEX_URL}

COPY requirements.txt ./
RUN pip install -r requirements.txt

# Download EasyOCR's detector + English recognizer at build time, so a cold
# start on Render doesn't fetch ~100 MB of weights from GitHub every time.
RUN python -c "import easyocr; easyocr.Reader(['en'], gpu=False, verbose=False)" \
    && chmod -R a+rX /opt/easyocr

COPY bookshelf_scanner ./bookshelf_scanner
COPY app ./app

# bookshelf_scanner finds its project root by looking for pyproject.toml, so
# leave a stub next to the package, plus the log folder it writes to.
RUN touch /app/pyproject.toml \
    && mkdir -p bookshelf_scanner/logs \
    && useradd --create-home --uid 1000 shelfie \
    && chown -R shelfie /app/bookshelf_scanner/logs

USER shelfie

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=90s \
    CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health', timeout=4)"

# Render injects $PORT. One worker on purpose: models load once and the job
# queue lives in memory (see app/jobs.py).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
