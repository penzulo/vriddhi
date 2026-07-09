# Vriddhi — Agent Guide

NSE EoD data pipeline: download → parse → load → API → React frontend. Phases 0–4 complete. Phase 4 (frontend) has 6 route pages (CM screener, F&O contracts, participant OI, indices, pipeline, home) with shadcn sidebar layout, TanStack React Table + Query, and Orval-generated API client.

## Quick start (from `backend/`)

```bash
cp .env.example .env.dev         # edit DB creds if needed
cp .env.example .env             # docker-compose env
docker compose up -d             # Postgres
uv run alembic upgrade head      # tables
uv run seed                      # trading calendar (2005–2027, 8400 rows)
uv run pytest                    # 127 tests
```

| Action | Command |
|---|---|
| Install | `uv sync` |
| Unit tests | `uv run pytest tests/unit/ -v` |
| Integration tests | `uv run pytest tests/integration/ -v` |
| Coverage | `uv run pytest --cov=app --cov-report=term-missing` |
| Lint → typecheck | `uv run ruff check . && uv run pyright app/` |
| Format | `uv run ruff format .` |
| Migrate | `uv run alembic upgrade head` |
| New migration | `uv run alembic revision --autogenerate -m "..."` |
| Seed calendar | `uv run seed` |
| Start API | `uv run uvicorn app.api.app:create_app --factory --host 0.0.0.0 --port 8000 --loop uvloop` |
| Backfill | `uv run backfill --from 2005-01-01 --to today --concurrency 8` |
| Trigger single date | `curl -X POST -H 'Content-Type: application/json' -d '{"trade_date":"2026-07-06"}' localhost:8000/api/v1/pipeline/trigger` |
| Trigger date range | `curl -X POST -H 'Content-Type: application/json' -d '{"from_date":"2026-07-01","to_date":"2026-07-06","concurrency":4}' localhost:8000/api/v1/pipeline/trigger/range` |

## Architecture

One-way dependency: `core → db → ingestion → api`. Nothing in a lower layer imports from a higher one.

- `app/core/` — config (`BaseSettings` from `.env.dev`), enums (`FileKey`, `IngestStatus`, etc.), exceptions
- `app/db/` — `DeclarativeBase`, models, async session, `copy_dataframe()` (asyncpg COPY with staging-table idempotency)
- `app/ingestion/downloader/` — `NSESession` (`curl_cffi.AsyncSession`), `FileFetcher` (retry/backoff), `FileWriter` (aiofiles atomic), `FileExtractor` (to_thread), `DownloadService`
- `app/ingestion/parsers/` — `BaseParser` ABC + 4 parsers (CM bhavcopy, FO bhavcopy, participant OI, index snapshot)
- `app/ingestion/loaders/` — `BaseLoader` ABC + 4 loaders, each writes SUCCESS + row counts to `ingestion_log`
- `app/ingestion/pipeline.py` — `IngestionPipeline` orchestrator (download→parse→load per date), `_upsert_audit()` writes metadata + timings to `ingestion_log`
- `app/api/` — FastAPI factory, routers (`cm`, `fo`, `indices`, `pipeline`), Pydantic schemas

## Key conventions

- **Python 3.14** with `uv`. Lockfile: `uv.lock`
- **Namespace packages** (no `__init__.py`) except `app/ingestion/downloader/__init__.py` and `app/ingestion/loaders/__init__.py`
- **Settings** from `.env.dev` (`pydantic-settings`). `DB_NAME` ≠ `TEST_DB_NAME` enforced by validator. Tests use `TEST_DATABASE_URL` (auto-created by `scripts/init-test-db.sh`)
- **Alembic** migrations in `app/migrations/`. Ruff post-write hooks in `alembic.ini`. `prepend_sys_path = .`
- **pytest**: `asyncio_mode = "auto"`, `--tb=short`, `log_cli_level=DEBUG`. `pythonpath = ["."]` — imports relative to `backend/`
- **Test DB fixtures**: session-scoped `create_schema`, function-scoped `connection` (tx rollback), `session` (savepoint). See `tests/fixtures/db.py`
- **HTTP mocking**: `make_response()` / `make_mock_session()` in `tests/fixtures/http.py`. The mock has `.get` and `.client.get` — **override `.get`**, not `.client.get`, after entering `NSESession` context manager
- **Ruff**: `line-length=88`, target `py314`. Rules: E, F, B, C4, SIM, I, UP, PIE, PGH, PYI, RUF. Ignores: B011, E501
- **Pyright**: basedPyright config in `pyproject.toml`. `standard` mode, excludes `tests/`. Various `report*` set to `warning`/`none`
- **Write path** uses asyncpg COPY (bulk inserts). **Read path** uses SQLAlchemy 2.0 async (type-safe queries)
- **Registry pattern**: only 4 of ~20 `FileKey`s have parsers+loaders registered. Pipeline silently skips unregistered keys (no audit row). See `REGISTERED_KEYS` in `pipeline.py`
- **`ingestion_log`** tracks full lifecycle per (date, file_key): status (`IngestStatus`), row counts, timings, file metadata. Written progressively at each phase (DOWNLOADING→PARSING→LOADING→SUCCESS)
- **Data tables**: `cm_eod` (CM_BHAVCOPY_UDIFF), `fo_eod` (FO_BHAVCOPY_UDIFF), `fo_participant_oi` (FO_PARTICIPANT_OI), `index_snapshot` (INDEX_SNAPSHOT). All have BRIN index on `trade_date`. Price/volume columns nullable (NSE sends blanks for derived indices/contracts)
- **Trading calendar** (`trading_days`) is the source of truth for dates. Never derive from Python logic. Must be seeded before anything runs

## Gotchas

- `main.py` uses `factory=True` with lazy string import path; env var overrides `HOST`, `PORT`, `LOG_LEVEL`, `RELOAD`
- NSE URL cutover: UDiFF format since 2024-07-01, legacy before. See `app/ingestion/downloader/url_builder.py`
- `copy_dataframe()` uses staging table pattern (`CREATE TEMP TABLE … ON COMMIT DROP`) for idempotency. If a column is NOT NULL, NULL in data raises `NotNullViolationError` — make the column nullable or fill in the parser
- `docker compose` runs from `backend/`, interpolates vars from `backend/.env`. Container gets `env_file: .env.dev`. `init-test-db.sh` auto-creates `TEST_DB_NAME`
- `backend/data/` is gitignored — raw NSE files are reproducible via backfill
- Existing `docs/` only contains `pipeline-architecture.md`. No `docs/decisions/` directory
