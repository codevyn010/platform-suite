# Multi-Service Job Intelligence Platform

This repository contains a set of Python and web services for:
- ingesting job listings,
- parsing CVs into structured work history,
- extracting and linking skills/occupations,
- ranking job records with LLM-assisted enrichment,
- serving backend and frontend APIs for an end-user application.

The codebase is organized as independent services that can be run separately during development.

## Repository Layout

- `web-platform/Backend` - main FastAPI backend (auth, seeker/admin routes, orchestration).
- `web-platform/Frontend` - React + Vite frontend.
- `cv-service` - FastAPI CV parsing service (Vertex/Gemini based).
- `text-classifier/backend/ner` - NER service.
- `text-classifier/backend/nel` - NEL service.
- `text-classifier/backend/classify` - classify/orchestration API.
- `ranking-service` - ranking pipeline (API + batch mode).
- `job-ingestion` - country-aware job scraping pipeline.

## Prerequisites

- Python 3.10+ (some services may work on nearby versions, but 3.10+ is recommended)
- Node.js 18+ and npm (for frontend apps)
- MongoDB instance
- Access credentials for external model providers where required

## Quick Start (Recommended Order)

1. Start NER and NEL services.
2. Start classify service.
3. Start CV parser.
4. Start reranker API (or batch runner).
5. Start main backend.
6. Start frontend.
7. Optionally run the job-ingestion.

## 1) Run NER Service

```bash
cd "text-classifier/backend/ner"
python -m venv .venv
source .venv/bin/activate
pip install -e .
python -m ner.main
```

Default port: `5002`

Useful env vars:
- `NER_MODEL` (default: `org/roberta-base-job-ner`)
- `MAX_TEXT_LENGTH`

## 2) Run NEL Service

```bash
cd "text-classifier/backend/nel"
python -m venv .venv
source .venv/bin/activate
pip install -e .
python -m nel.main
```

Default port: `5003`

Useful env vars:
- `LINKER_MODEL` (default: `all-MiniLM-L6-v2`)
- `NEL_FILES_PATH`
- `MAX_TOP_K`

## 3) Run Classify Service

```bash
cd "text-classifier/backend/classify"
python -m venv .venv
source .venv/bin/activate
pip install -e .
python -m classify.main
```

Default port: `5001`

Required/important env vars:
- `NER_API_URL` (for example `http://localhost:5002`)
- `NEL_API_URL` (for example `http://localhost:5003`)
- `APPLICATION_MONGODB_URI`
- `MONGODB_DB_NAME`

## 4) Run CV Parser

```bash
cd "cv-service"
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Default port: `8000` unless overridden.

Required/important env vars:
- `GOOGLE_APPLICATION_CREDENTIALS`
- `GCP_PROJECT_ID`
- optional `GCP_LOCATION`

## 5) Run LLM Reranker API

```bash
cd "ranking-service"
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn api:app --host 0.0.0.0 --port 8000
```

Required/important env vars:
- `GEMINI_API_KEY`
- MongoDB source/target collection settings (see `ranking-service/app/config.py`)

Batch mode:

```bash
cd "ranking-service"
source .venv/bin/activate
python main.py --limit 100
```

## 6) Run Main Backend

```bash
cd "web-platform/Backend"
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Required env vars:
- `MONGODB_URL`
- `DATABASE_NAME`
- `JWT_SECRET_KEY`

Service URL env vars (optional overrides):
- `CV_PARSING_SERVICE_URL` (default `http://localhost:8001`)
- `NER_SERVICE_URL`
- `NEL_SERVICE_URL`
- `MATCHING_SERVICE_URL`

## 7) Run Frontend

```bash
cd "web-platform/Frontend"
npm install
npm run dev
```

Default dev port: Vite standard (`5173` unless changed).

## 8) Run Scraper (Optional)

```bash
cd "job-ingestion"
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Useful env vars:
- `MONGODB_URI`
- `TARGET_COUNTRY` (`kenya` or `zambia`; unset to run all configured countries)

## Health Checks

- Main backend: `GET /health`
- Reranker API: `GET /health`
- NER: `GET /v1/health`
- NEL: `GET /v1/health`

## Notes

- This repository intentionally avoids hardcoded deployment secrets.
- Configure each service through environment variables in your local shell or `.env` files.
- If you run multiple APIs on localhost, ensure ports do not conflict.
