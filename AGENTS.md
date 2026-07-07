# Vriddhi — Agent Guide

## Project scope
NSE EoD data pipeline (download → parse → load → API → React frontend). Phase 0–3 complete: foundation, async downloader, parsers, loaders, IngestionPipeline orchestrator, and FastAPI endpoints. Phase 4 (frontend) not yet started per `roadmap.html`.

## Quick start
```bash
cd backend
cp .env.example .env.dev                        # create dev env (edit if needed)
cp .env.example .env                            # docker-compose interpolation vars
docker compose up -d                            # start Postgres
```
Then:
```bash
uv run alembic upgrade head                     # create tables
uv run seed                                     # seed trading calendar
uv run pytest                                   # verify everything works
```

## Commands (run from `backend/`)

| Action | Command |
|---|---|
| Install deps | `uv sync` |
| Run all tests | `uv run pytest` |
| Unit tests only | `uv run pytest tests/unit/` |
| With coverage | `uv run pytest --cov=app --cov-report=term-missing` |
| Type check | `uv run pyright app/` |
| Lint | `uv run ruff check .` |
| Format | `uv run ruff format .` |
| Migrate | `uv run alembic upgrade head` |
| Seed calendar | `uv run seed` |
| Start API | `uv run uvicorn app.api.app:create_app --factory --host 0.0.0.0 --port 8000 --loop uvloop` |
| Backfill | `uv run backfill --from 2005-01-01 --to today --concurrency 8` |

Lint before typecheck: `uv run ruff check . && uv run pyright app/`

## Architecture

One-way dependency: `core → db → ingestion → api`. Nothing in a lower layer imports from a higher one.

- `app/core/` — config (Pydantic `BaseSettings`), enums (`FileKey`, `DownloadStatus`, etc.), exceptions — zero imports from outside `core`
- `app/db/` — `Base` (SQLAlchemy `DeclarativeBase`), mixins, async session, `copy_dataframe()` (asyncpg COPY bulk loader)
- `app/ingestion/downloader/` — `NSESession` (`curl_cffi.requests.AsyncSession` wrapper for anti-scraping), `FileFetcher`, `FileWriter` (aiofiles, atomic writes via .tmp), `FileExtractor` (asyncio.to_thread), `DownloadService`
- `app/ingestion/parsers/` — `BaseParser` ABC + 4 parsers (CM bhavcopy, FO bhavcopy, participant OI, index snapshot)
- `app/ingestion/loaders/` — `BaseLoader` ABC + 4 loaders, `copy_dataframe()` via asyncpg COPY
- `app/ingestion/pipeline.py` — `IngestionPipeline` orchestrator (download → parse → load per date)
- `app/api/` — FastAPI factory, routers (`cm`, `fo`, `indices`, `pipeline`), Pydantic schemas.
- `frontend/` — **not yet created** (Phase 4)

## Key conventions

- **Python 3.14** with `uv` (not pip/poetry). Lockfile: `uv.lock`.
- **Settings** loaded from `.env.dev` by default (see `app/core/config.py:11`). Uses `pydantic-settings`. DB params built via `@computed_field`.
- **`DB_NAME` and `TEST_DB_NAME` must differ** — validated by `Settings.validate_db_names_differ`. Tests use `TEST_DATABASE_URL`.
- **Alembic** migrations in `app/migrations/`. Ruff post-write hook enabled in `alembic.ini`.
- **pytest** config: `asyncio_mode = "auto"`, `log_cli_level = "DEBUG"`, `--tb=short`, `--strict-markers`.
- **Test DB fixture**: session-scoped `create_schema` (creates all tables once), function-scoped `connection` (transaction rollback), `session` with `create_savepoint`. See `tests/fixtures/db.py`.
- **HTTP mocking**: `make_response()` / `make_mock_session()` in `tests/fixtures/http.py`. `make_mock_session()` creates an `AsyncMock` with `.get` and `.client.get` returning responses in sequence (or raising Timeout/ConnectionError via `error=` kwarg), and `.refresh_cookies` as a no-op `AsyncMock`. Do NOT account for seed requests — `make_mock_session` default handler returns 200 for every request including seeds. For tests wrapped in `NSESession`, override `mock.get` (not `mock.client.get`) after entering the context manager.
- **Ruff** lint: `line-length = 88`, target `py314`. Selected rulesets: E, F, B, C4, SIM, I, UP, PIE, PGH, PYI, RUF. Ignores: B011, E501.
- **Pyright** type checking: configured via `basedPyright` in `pyproject.toml`. `standard` mode, excludes `tests/`. Various `report*` warnings suppressed.

## Important files

- `app/core/config.py` — all env vars, computed DSNs, NSE timing constants
- `app/core/enums.py` — `FileKey` (all NSE report types), `DownloadStatus`, `ParseStatus`, `LoadStatus`, `MarketSegment`, `HolidaySource`
- `app/db/bulk.py` — `copy_dataframe()` using asyncpg COPY protocol
- `app/ingestion/downloader/url_builder.py` — NSE URL construction, UDiFF/legacy cutover at 2024-07-01
- `app/ingestion/pipeline.py` — `IngestionPipeline` orchestrator
- `docs/decisions/` — ADRs covering framework / driver choices

## Gotchas

- **No `__init__.py` in most app packages**. Namespace packages only where explicit exports needed (`app/ingestion/downloader/__init__.py`, `app/ingestion/loaders/__init__.py`).
- **`main.py`** uses `factory=True` with lazy string import path; env var overrides `HOST`, `PORT`, `LOG_LEVEL`, `RELOAD`.
- **API module** lives in `app/api/` — routers and schemas are defined with Pydantic and FastAPI dependencies.
- **No frontend directory exists**. The `roadmap.html` describes Phase 4.
- **`PYTHONPATH`** issues: `pyproject.toml` sets `tool.pytest.ini_options.pythonpath = ["."]` — tests import relative to `backend/`.
- **docker compose** runs from `backend/` and interpolates variables from `backend/.env`. The container itself is passed `env_file: .env.dev`. The `backend/scripts/init-test-db.sh` init script auto-creates `TEST_DB_NAME` on first Postgres startup.
- **.gitignore** ignores `.env`, `.env.dev`, `.venv`, `.idea`.
