# Vriddhi — Agent Guide

## Project scope
NSE EoD data pipeline (download → parse → load → API → React frontend). Phase 0–2 complete: foundation, async downloader, 4 parsers, 4 loaders, and IngestionPipeline orchestrator. Phase 3 (FastAPI) and Phase 4 (frontend) not yet started per `roadmap.html`.

## Quick start
```bash
cp .env.example .env                           # docker-compose interpolation vars
docker compose up -d                            # start Postgres
cd backend && cp .env.example .env.dev           # create dev env (edit if needed)
```
Then:
```bash
uv run alembic upgrade head                     # create tables
uv run python scripts/seed_calendar.py          # seed trading calendar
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
| Seed calendar | `uv run python scripts/seed_calendar.py` |
| Start API | `uv run uvicorn app.api.app:create_app --factory --host 0.0.0.0 --port 8000 --loop uvloop` |
| Backfill | `uv run python scripts/backfill.py --from 2005-01-01 --to today --concurrency 8` |

Lint before typecheck: `uv run ruff check . && uv run pyright app/`

## Architecture

One-way dependency: `core → db → ingestion → api`. Nothing in a lower layer imports from a higher one.

- `app/core/` — config (Pydantic `BaseSettings`), enums (`FileKey`, `DownloadStatus`, etc.), exceptions — zero imports from outside `core`
- `app/db/` — `Base` (SQLAlchemy `DeclarativeBase`), mixins, async session, `copy_dataframe()` (asyncpg COPY bulk loader)
- `app/ingestion/downloader/` — `NSESession` (httpx.AsyncClient wrapper), `FileFetcher`, `FileWriter` (aiofiles, atomic writes via .tmp), `FileExtractor` (asyncio.to_thread), `DownloadService`
- `app/ingestion/parsers/` — `BaseParser` ABC + 4 parsers (CM bhavcopy, FO bhavcopy, participant OI, index snapshot)
- `app/ingestion/loaders/` — `BaseLoader` ABC + 4 loaders, `copy_dataframe()` via asyncpg COPY
- `app/ingestion/pipeline.py` — `IngestionPipeline` orchestrator (download → parse → load per date)
- `app/api/` — **not yet implemented** (Phase 3)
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
- **Pyright** type checking: `standard` mode, excludes `tests/`, tolerates untyped stubs for `pyjwt`, `pydantic`, `sqlalchemy`, `asyncpg`. Various `report*` warnings suppressed.

## Important files

- `app/core/config.py` — all env vars, computed DSNs, NSE timing constants
- `app/core/enums.py` — `FileKey` (all NSE report types), `DownloadStatus`, `ParseStatus`, `LoadStatus`, `MarketSegment`, `HolidaySource`
- `app/db/bulk.py` — `copy_dataframe()` using asyncpg COPY protocol
- `app/ingestion/downloader/url_builder.py` — NSE URL construction, UDiFF/legacy cutover at 2024-07-01
- `app/ingestion/pipeline.py` — `IngestionPipeline` orchestrator
- `docs/decisions/` — ADRs covering httpx vs aiohttp, asyncpg COPY vs ORM writes

## Gotchas

- **No `__init__.py` in most app packages**. Namespace packages only where explicit exports needed (`app/ingestion/downloader/__init__.py`, `app/ingestion/loaders/__init__.py`).
- **`main.py`** uses `factory=True` with lazy string import path; env var overrides `HOST`, `PORT`, `LOG_LEVEL`, `RELOAD`.
- **API module** lives in `app/api/` — FastAPI factory, routers (`cm`, `fo`, `indices`, `pipeline`), Pydantic schemas with `Annotated[type, Field(...)]` metadata, `SessionDep` type alias.
- **No frontend directory exists**. The `roadmap.html` describes Phase 4.
- **`PYTHONPATH`** issues: `pyproject.toml` sets `tool.pytest.ini_options.pythonpath = ["."]` — tests import relative to `backend/`.
- **docker compose** reads `.env` at repo root for variable interpolation (not `backend/.env.dev`). Create root `.env` from `.env.example`. The `backend/scripts/init-test-db.sh` init script auto-creates `TEST_DB_NAME` on first Postgres startup.
- **.gitignore** ignores `.env`, `.env.dev`, `.venv`, `.idea`.

## Nushell Guidelines

You have access to a `nushell` MCP server. Prefer it over bash for any structured data work.

### Command Equivalents

**Search (ripgrep alternative)**
Use `rg --json "pattern" | lines | each { from json } | where type == "match"` for structured search results.
Avoid parsing raw rg text output — always use `--json` flag and pipe into nu.

**File finding (find alternative)**
- `ls **/*.ts` — find files by extension
- `ls **/* | where type == dir` — find directories
- `ls **/* | where size > 1mb` — find by size
- `ls **/* | where modified > ((date now) - 1day)` — find recently modified

**Glob expansion**
- `glob **/*.ts` — returns a structured `list<string>`
- `glob src/**/*.{ts,tsx}` — multi-extension glob
- `glob **/*.rs --exclude ["target/**"]` — with exclusions
- Pipe glob output directly: `glob **/*.json | each { open $in }`

**HTTP (curl alternative)**
- `http get <url>` — GET request, returns parsed structured data
- `http post <url> $data` — POST request
- No need for curl unless you need raw control over headers/auth

**Error handling (2>/dev/null alternative)**
- `try { some-command }` — swallow errors
- `try { open config.json } catch { {} }` — swallow with fallback value
- Never use `2>/dev/null` redirection in nushell

### General Rules

- Always prefer `ls`, `glob`, `http get/post`, and `try` over their bash equivalents
- Pipeline outputs from these commands are structured tables — use `where`, `select`, `get` to filter instead of grep/awk/sed
- Only fall back to bash for operations nushell genuinely cannot handle
