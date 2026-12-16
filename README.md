# ShelfRec

Take a photo of your bookshelf and get back a list of the books on it, then import your Goodreads library to build recommendations. **Work in progress.**

## How it works

```
website/  (Next.js)  ──►  shelfie-api/  (FastAPI in Docker)
   │                          photo → YOLO spine detection → OCR on each spine
   │                          → fuzzy match against ~59k known titles → book list
   └──►  Supabase (Postgres) — your library, imported from a Goodreads CSV
         Hardcover API — book lookup and metadata
```

| Folder | What it is |
| --- | --- |
| `shelfie-api/` | FastAPI service that wraps the scanner; Dockerized and set up to deploy on Render (`render.yaml`). See [`shelfie-api/README.md`](shelfie-api/README.md). |
| `website/` | Next.js front end, Goodreads CSV import and book search |

## Security

The scanner API is built to be exposed to the internet:

- **API key** required on scan endpoints (`X-API-Key`), compared in constant time
- **CORS allow-list**, so only approved front ends can call it from a browser
- **Upload limits**: images only (JPEG, PNG, WebP, HEIC), 15 MB max, checked while streaming
- **Capped job queue**, so it can't be flooded with scans
- **Non-root container user** and a health check in the Dockerfile
- **Secrets in environment variables** only; `.env` files are git-ignored (see `.env.example`)

## Run it locally

```bash
# Scanner API
cd shelfie-api
docker build -t shelfie-api .
docker run --rm -p 8000:8000 -e ALLOWED_ORIGINS=http://localhost:3000 shelfie-api

# Website (new terminal)
cd website
cp ../.env.example .env.local   # then fill in the keys
npm install
npm run dev
```

## Credits

The bookshelf scanner (`shelfie-api/bookshelf_scanner/`) is the open-source
[shelfie](https://github.com/Jybbs/shelfie) project by Jybbs, used under the
GPL-3.0 license. ShelfRec adds the API service, Docker packaging, deployment
setup and the website.

## Author

**Andrew Faircloth**, Computer Science, University of Florida ·
[LinkedIn](https://www.linkedin.com/in/afaircloth) · [GitHub](https://github.com/andrewfaircloth)