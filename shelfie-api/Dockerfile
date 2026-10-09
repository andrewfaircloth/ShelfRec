FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# CPU-only torch (much smaller than the default CUDA build)
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY bookshelf_scanner ./bookshelf_scanner

# bookshelf_scanner locates its project root by looking for pyproject.toml,
# so leave a stub next to the package, plus the folders it writes to
RUN echo '[tool.poetry]' > /app/pyproject.toml \
    && mkdir -p bookshelf_scanner/logs bookshelf_scanner/data/results bookshelf_scanner/images

ENV PYTHONPATH=/app

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]