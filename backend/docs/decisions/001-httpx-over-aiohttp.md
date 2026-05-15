# Architecture Decision Record (ADR): HTTP Client for Historical Data Ingestion

## Status
**Accepted**

## Context
Our data ingestion pipeline is responsible for backfilling historical stock market data (NSE reports) dating back to 2005. This requires a robust HTTP client to download thousands of reports reliably. We evaluated `aiohttp` (traditionally known for maximum async throughput) and `httpx` (a modern, fully typed HTTP client). 

To prevent overwhelming the upstream API and to manage local system resources, the pipeline enforces a strict concurrency limit using an `asyncio.Semaphore(8)`.

## Decision
We will use **`httpx`** (specifically `httpx.AsyncClient`) as the primary HTTP client for the data backfill pipeline, explicitly passing over `aiohttp`.

## Rationale

1. **Developer Experience (DX) and Pythonic API:**
   `httpx` offers a clean, highly intuitive API modeled after the ubiquitous `requests` library. It natively supports standard asynchronous context managers (`__aenter__` and `__aexit__`), ensuring clean connection setup and teardown without the heavy boilerplate required by `aiohttp` client sessions.

2. **First-Class Typing and Tooling:**
   Unlike `aiohttp`, which relies on older, heavily retrofitted type hints, `httpx` was built from the ground up for modern Python typing. This provides flawless Language Server Protocol (LSP) support, meaning IDE autocomplete, static analysis (MyPy), and refactoring tools work perfectly, drastically reducing runtime errors.

3. **Concurrency Limits Negate `aiohttp`'s Edge:**
   `aiohttp` is optimized for raw throughput at massive scale (e.g., thousands of concurrent requests). Because our ingestion pipeline is throttled by a concurrency limit of 8 requests at a time, the network latency and upstream rate limits are the true bottlenecks. The theoretical CPU overhead saved by `aiohttp` at this scale is negligible. 

4. **Sync/Async API Parity (Future-Proofing):**
   `httpx` exposes identical APIs for both synchronous (`httpx.Client`) and asynchronous (`httpx.AsyncClient`) execution. If architectural constraints ever require moving the download step to a purely synchronous worker pool, the code can be migrated with minimal refactoring.

5. **Advanced Connection Pooling & HTTP/2 Support:**
   `httpx` handles connection pooling elegantly out of the box and includes opt-in support for HTTP/2. If the upstream servers support multiplexing, this allows us to reuse the same TCP connection for multiple sequential historical reports, further reducing handshake latency.

## Consequences
* **Positive:** Faster feature development, highly readable codebase, and fewer typing-related bugs.
* **Negative:** Slightly higher memory footprint per request compared to `aiohttp`, which is entirely mitigated by our low semaphore limit.
