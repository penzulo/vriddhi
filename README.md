# vriddhi

> *वृद्धि — Sanskrit for growth, increase.*

A self-hosted NSE end-of-day data pipeline, archive, and screener. Vriddhi downloads every EoD report published by NSE, structures twenty years of market data into a queryable PostgreSQL archive, and serves it through a typed REST API consumed by a React screener dashboard.

Built to replace a fragile, monolithic Dash application with a maintainable, tested, async-first pipeline.

---

## What it does

- Downloads NSE EoD reports — CM bhavcopy, F&O bhavcopy, participant OI, index snapshots
- Backfills historical data from 2005 using an async concurrent downloader with NSE holiday awareness
- Parses raw CSVs and ZIP archives into typed, validated DataFrames and bulk-loads them into Postgres using asyncpg's binary COPY protocol
- Exposes a FastAPI REST API with Redis-backed task queue (arq) for pipeline orchestration
- Provides a React screener dashboard with filters, OHLCV charts, F&O OI, and participant data

---

## Architecture

```
NSE website
    │  curl_cffi.AsyncSession + retry/backoff
    ▼
app/ingestion/downloader/     ← async download via curl-impersonate
    │  raw files on disk (data/raw/YYYYMMDD/)
    ▼
app/ingestion/parsers/        ← pandas: CSV → typed DataFrame
    │
    ▼
app/ingestion/loaders/        ← asyncpg COPY: DataFrame → Postgres
    │
    ▼
PostgreSQL                    ← Alembic-managed schema, BRIN-indexed
    ▲
    │  Redis + arq (job queue)
app/api/                      ← FastAPI: SQLAlchemy 2.0 async reads, uvloop
    │  OpenAPI schema → orval → typed axios + TanStack Query hooks
    ▼
frontend/                     ← React + Vite screener dashboard
```

Dependency flow is strictly one-way: `core → db → ingestion → api`. Nothing in a lower layer imports from a higher one.

---

## Tech stack

| Layer | Choice | Why |
|---|---|---|
| Runtime | Python 3.14, uv | Fast installs, deterministic lockfile |
| Event loop | uvloop | libuv-backed, significant I/O throughput gains |
| HTTP client | curl-cffi | Browser-impersonation, bypasses NSE anti-scraping |
| DB driver (writes) | asyncpg + COPY | Fastest bulk insert path into Postgres |
| ORM (reads) | SQLAlchemy 2.0 async | Type-safe queries for the API read path |
| Migrations | Alembic | Autogenerate, upgrade + downgrade scripts |
| Data wrangling | pandas | CSV parsing, type coercion, transform |
| Job queue | arq + Redis | Lightweight async task queue for pipeline orchestration |
| API framework | FastAPI + Pydantic v2 | OpenAPI generation, typed request/response |
| Frontend | React 19 + Vite | |
| Routing | TanStack Router | File-based, type-safe routing |
| UI | shadcn/ui + Tailwind v4 | Radix primitives, CSS variables |
| API client | orval + TanStack Query + axios | Generated typed hooks from OpenAPI schema |
| Charts | Recharts | |

---

## Project structure

```
vriddhi/
├── backend/
│   ├── app/
│   │   ├── core/             # config (pydantic-settings), enums, exceptions, logging
│   │   ├── db/               # SQLAlchemy models, asyncpg bulk loader, session
│   │   │   └── models/
│   │   ├── ingestion/
│   │   │   ├── downloader/   # NSESession (curl_cffi), fetcher, writer, extractor, service
│   │   │   ├── parsers/      # one per FileKey, BaseParser ABC (4 registered)
│   │   │   ├── loaders/      # one per table, BaseLoader ABC (4 registered)
│   │   │   ├── pipeline.py   # IngestionPipeline — orchestrates all three stages
│   │   │   ├── arq_worker.py # arq worker — runs pipeline jobs from Redis queue
│   │   │   ├── backfill.py   # CLI entrypoint (uv run backfill)
│   │   │   └── seed_calendar.py  # CLI entrypoint (uv run seed)
│   │   ├── api/
│   │   │   ├── routers/      # cm, fo, indices, pipeline, pipeline_ws
│   │   │   └── schemas/      # Pydantic request/response models
│   │   └── migrations/       # Alembic versions
│   ├── scripts/              # init-test-db.sh
│   ├── tests/
│   │   ├── unit/
│   │   ├── integration/
│   │   └── api/
│   ├── docs/decisions/       # Architecture Decision Records
│   ├── docker-compose.yml    # Postgres + Redis + arq-worker
│   └── Dockerfile
└── frontend/
    ├── src/
    │   ├── routes/            # TanStack Router file-based routes
    │   ├── components/        # shadcn/ui components
    │   ├── lib/api/           # orval-generated API client
    │   └── ...
    ├── orval.config.ts
    └── components.json        # shadcn/ui config
```

---

## Getting started

### Prerequisites

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)
- PostgreSQL 16+
- Docker + Docker Compose (for Postgres + Redis)
- Node.js 20+ (frontend)

### Backend

```bash
cd backend

# Configure environment
cp .env.example .env.dev
# edit .env.dev — set DB_USER, DB_PASSWORD, DB_NAME

# Start Postgres + Redis
docker compose up -d

# Install dependencies
uv sync

# Run migrations
uv run alembic upgrade head

# Seed the trading calendar (2005 → ~2027)
uv run seed

# Start the API
uv run uvicorn app.api.app:create_app --factory --host 0.0.0.0 --port 8000 --loop uvloop
```

### Backfill historical data

```bash
# Full backfill from 2005
uv run backfill --from 2005-01-01 --to today --concurrency 8
```

### Trigger via API (with Redis + arq-worker running)

```bash
# Single date
curl -X POST -H 'Content-Type: application/json' \
  -d '{"trade_date":"2026-07-06"}' \
  localhost:8000/api/v1/pipeline/trigger

# Date range
curl -X POST -H 'Content-Type: application/json' \
  -d '{"from_date":"2026-07-01","to_date":"2026-07-06","concurrency":4}' \
  localhost:8000/api/v1/pipeline/trigger/range
```

### Frontend

```bash
cd frontend
npm install

# Generate typed API client from running backend
npx orval

# Start dev server
npm run dev
```

---

## Environment variables

Configured via `backend/.env.dev` (`pydantic-settings`).

| Variable | Required | Description |
|---|---|---|
| `DB_HOST` | Yes | Postgres host |
| `DB_PORT` | Yes | Postgres port |
| `DB_USER` | Yes | Postgres user |
| `DB_PASSWORD` | Yes | Postgres password |
| `DB_NAME` | Yes | Postgres database name |
| `TEST_DB_NAME` | Yes | Separate DB for tests (validated ≠ `DB_NAME`) |
| `REDIS_URL` | No | Default `redis://localhost:6379/0` |
| `RAW_DATA_DIR` | No | Path for raw downloaded files (default `data/raw`) |
| `NSE_TIMEOUT_TOTAL` | No | HTTP timeout in seconds (default 30) |
| `NSE_MAX_RETRIES` | No | Download retry limit (default 3) |
| `PIPELINE_CONCURRENCY` | No | Backfill concurrent connections (default 8) |
| `LOG_FILE` | No | Path for JSONL log file (optional) |
| `CORS_ORIGINS` | No | Comma-separated list (default `http://localhost:5173`) |

---

## Data coverage

| Market | Source files |
|---|---|
| Cash Market | CM UDiFF bhavcopy |
| Futures & Options | F&O UDiFF bhavcopy, participant OI |
| Indices | Index snapshots |

4 of ~20 `FileKey`s are registered with parsers + loaders. Unregistered keys are silently skipped.

Historical coverage from 2005-01-01. Pre-July 2024 files use legacy bhavcopy format; post-July 2024 use NSE's UDiFF format. Both handled transparently.

---

## Development

```bash
# Run all tests
uv run pytest

# Unit tests only (no DB required)
uv run pytest tests/unit/

# With coverage
uv run pytest --cov=app --cov-report=term-missing

# Lint + typecheck
uv run ruff check . && uv run pyright app/

# Format
uv run ruff format .

# New migration
uv run alembic revision --autogenerate -m "..."
```

### Frontend

```bash
cd frontend
npm run dev          # dev server
npm run build        # production build
npm run check        # biome lint + format
npm run api:gen      # regenerate API client from OpenAPI
```

### Architecture Decision Records

Design decisions are documented in `backend/docs/decisions/`. Read these before making structural changes.

---

## Caveats

- NSE's website requires browser-like headers and valid session cookies. The downloader uses `curl_cffi` (curl-impersonate) to handle this, but NSE can change anti-scraping measures at any time.
- Only 4 of ~20 NSE file keys are currently parsed and loaded. The remaining keys (bulk deals, block deals, short selling, ETF, SPAN, etc.) are downloaded but silently skipped.
- This project is for personal research and educational use. Comply with NSE's terms of service.

---

## Acknowledgement

Originally conceived by my father as a personal market research tool after a job loss. This rewrite exists to make that work survive and be maintainable. The URL patterns, file format research, and domain knowledge are entirely his.
