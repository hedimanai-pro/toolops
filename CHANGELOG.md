# Changelog

All notable changes to ToolOps are documented here.

Format: [Keep a Changelog](https://keepachangelog.com/en/1.0.0/)  
Versioning: [Semantic Versioning](https://semver.org/)

## [1.2.0] — 2026-12-23

Upgrading is recommended for every user: a decorated method could return the result of another object, such as another user's data.

### Security

- **Object isolation** — An argument that cannot be identified reliably (object, `self`, NumPy array, DataFrame) is no longer part of a cache key: the tool runs without cache and logs `cache_skipped`. Set `cache_key_params` to cache these calls.
- **Log masking** — Secrets nested in lists are masked.

### Changed

- **Logs** go to stderr instead of stdout, which they corrupted for the CLI and MCP servers in stdio mode.
- **`stale_if_error`** without `stale_ttl` serves the last good value for 24 hours after `cache_ttl`. It had no effect before.
- **Generators** decorated with a cache or `coalesce=True` raise `TypeError`: the second caller received an exhausted generator.
- **Arguments** passed twice or in excess raise `TypeError` instead of being ignored.
- `build_cache_key` raises `TypeError` for an argument it cannot identify. Keys change for arguments that are not JSON types.
- **MySQLCache** — New tables distinguish keys and tags that differ by case. Drop `toolops_cache_tags`, then `toolops_cache`, to recreate older tables.

### Fixed

- **Sync tools** share the connections of PostgresCache, ValkeyCache, RedisCache, MySQLCache and SQLiteCache across calls. Every call used to miss the cache.
- **Threads** — `coalesce=True` and `MemoryCache` work across threads.
- **MySQLCache** — Connects with the default authentication of MySQL 8: `cryptography` is now installed.
- **MySQLCache** — Concurrent writes no longer deadlock: sessions use the `READ COMMITTED` isolation level, unless you pass `init_command`.
- **SQLiteCache** — An unclosed cache no longer keeps the program running.
- **Expired entries** are removed from SQLite, Postgres, MySQL and file caches, and from Valkey tags.
- **FileCache** — A file is replaced in one step and never read half-written.
- **Tools** with `*args`, positional-only parameters or dictionaries with non-text keys can be called.
- **CLI** — `--app` finds modules in the current directory, backends are closed after each command, and invalid input gives a short error.
- **LangChain and LlamaIndex** — Async tools can be called synchronously while a loop is running.
- **LangGraph** — `*args` and `**kwargs` are not required in the state.
- `tool_success` logs `cached: true` for a result served by the cache.

## [1.1.1] — 2026-12-23

Documentation release: the code behaves as in 1.1.0. When upgrading from 1.0.0, read the 1.1.0 notes below.

### Fixed

- **Documentation** — `--app` goes before the command (`toolops --app my_app:setup_toolops stats`): the documented order was rejected. The CrewAI example now caches across calls and instances. The unmeasured "90% fewer LLM calls" figure is removed, and the README states that tool results are stored unencrypted.

## [1.1.0] — 2026-12-22

Upgrading is recommended for every user: this version fixes two data exposure issues. Cache keys change, so existing caches start empty.

### Security

- **Log masking** — Sensitive arguments are now masked in structured logs, including in nested dictionaries. The masking was documented since 0.2.0 but never applied. `sensitive_params` adds names to mask.
- **Credential isolation** — `sensitive_params` no longer removes values from the cache key. A result obtained with one credential is never served to another.
- **Tool isolation** — Tools sharing a name in different modules no longer share cache entries and circuit breakers. The unique identifier is available as `tool.__toolops__`, to use with `build_cache_key` and `toolops inspect-key --tool`.

### Added

- `MemoryCache(max_entries=10_000)` — Expired entries are removed first, then the oldest ones.
- `toolops --version`.
- `status="failed"` in `toolops_tool_calls_total`.
- `py.typed` marker (PEP 561).

### Changed

- **Pipeline order** — `CircuitBreakerMiddleware` now wraps `RetryMiddleware`. An open circuit blocks retries, and a call saved by a retry is not a failure.
- **Persistent caches** — A result that JSON would alter (tuples, integer keys, dates) is no longer stored, and a `cache_write_error` warning is logged. Calling `set()` directly raises `TypeError`.
- `toolops doctor` exits with code 1 when a backend is unreachable.

### Fixed

- **SemanticCache** — Questions are compared by meaning again: the embedder received a SHA-256 hash since 0.2.0. The tool and its other arguments must match exactly.
- **Deadlocks** — SQLite, Valkey and Redis used before `connect()`, sync tools called inside a running event loop, and coalesced calls whose first caller is cancelled.
- **PostgresCache** — Connects on first use instead of silently caching nothing.
- **Timeouts** — `timeout` applies to sync tools. The abandoned thread ends with the function.
- **Stale data** — A stale value served by an open circuit is no longer stored as fresh.
- **MemoryCache and SemanticCache** — Mutating a returned value no longer alters the cache.
- **Cache keys** — Omitting a default argument or passing it gives the same key.
- **FileCache** — Invalid JSON files are ignored.
- **MySQLCache** — Percent-encoded DSN credentials are decoded.
- **Prometheus** — Histogram buckets are correct, labels are escaped, and only actual retries are counted.
- **MCP** — Postponed, generic and optional annotations are resolved, and custom tool names are used.
- **CrewAI** — Compatible with current versions (`crewai.tools`).

## [1.0.0] — 2026-05-30

### Added
- **Unified Cache Backend Lifecycle** — All 7 cache backends (`MemoryCache`, `FileCache`, `SQLiteCache`, `PostgresCache`, `ValkeyCache`, `RedisCache`, `MySQLCache`, `SemanticCache`) now share identical lifecycle rules.
- **Closed State Validation** — Calling any operation on a closed backend now raises a clear `RuntimeError` instead of auto-reconnecting or throwing AttributeError.

### Changed
- **Default Batteries-Included Install** — Installing `toolops` now installs all standard drivers and backend dependencies (including SQL databases, Valkey/Redis client libraries, and vector encoders) by default.
- **Observability Exports** — Replaced deprecated `configure_otel` and `configure_prometheus` in documentation with `configure_opentelemetry` and `prometheus_metrics`. Exported `configure_opentelemetry` from the package root.

## [0.3.0] — 2026-05-30

### Added

- **Modular Cache Package** — `toolops/cache.py` has been refactored into a proper package (`toolops/cache/`). Each backend now lives in its own dedicated module (`base.py`, `memory.py`, `file.py`, `postgres.py`, `sqlite.py`, `valkey.py`, `mysql.py`, `semantic.py`). The public `toolops.cache` import surface is fully preserved — **zero breaking changes**.
- **`SQLiteCache`** — New lightweight persistent backend using `aiosqlite`. Two-table schema (`toolops_cache`, `toolops_cache_tags`) with full tag invalidation and `stale-while-revalidate` support. Install: `pip install toolops`.
- **`ValkeyCache`** — New distributed backend targeting [Valkey](https://valkey.io/) (Redis-compatible open-source fork). Uses `redis.asyncio` for full async connection pooling. Tag invalidation via Redis Sets. Install: `pip install toolops`.
- **`RedisCache`** — Alias of `ValkeyCache` for projects targeting Redis directly. Install: `pip install toolops`.
- **`MySQLCache`** — New persistent backend compatible with both MySQL 8+ and MariaDB 10.5+. Uses `aiomysql` with async connection pool and `INSERT ... ON DUPLICATE KEY UPDATE` upsert semantics. Supports DSN connection strings (`mysql://user:pass@host/db`). Install: `pip install toolops`.
- **Optional extras compatibility** — Legacy extras (`[sqlite]`, `[valkey]`, `[redis]`, `[mysql]`, `[all]`) remain available as empty compatibility aliases because all standard backends are installed by default.

### Changed

- **`toolops/cache/` package structure** — Internal refactor; `from toolops.cache import <Backend>` continues to work unchanged.
- **mypy strict** — All 9 cache modules pass `mypy --strict --ignore-missing-imports` with zero errors. `openai` and `aiomysql` `Any`-typed returns are now explicitly narrowed with `cast()` / `int()` at the boundary.

### Fixed

- **`SemanticCache.embed` return type** — `OpenAIEmbedder.embed` now correctly narrows the `Any`-typed `.embedding` field from the OpenAI stub to `list[float]` via `cast()`.
- **`MySQLCache.invalidate_tags` return type** — `cursor.rowcount` (typed `Any` by `aiomysql`) is now explicitly narrowed to `int` before returning.

---

## [0.2.0] — 2026-05-16

### Added

- **Middleware Pipeline Architecture** — Refactored monolithic `@tool` decorator into composable middlewares (`LoggingMiddleware`, `CacheMiddleware`, `CircuitBreakerMiddleware`, `RetryMiddleware`, `CoalescingMiddleware`, `FallbackMiddleware`). New `ToolExecutor` orchestrator and `ToolContext` shared state. Full backward compatibility — no breaking changes.
- **CI/CD Pipelines** — GitHub Actions: `ci.yml` (lint, typecheck, test matrix 3.9-3.12, coverage) and `release.yml` (build + auto-publish to PyPI on tag).
- **Docker Development Environment** — `Dockerfile` and `docker-compose.yml` with pre-configured PostgreSQL. One-command setup: `docker-compose up -d`.
- **Makefile** — Standardized dev commands: `test`, `lint`, `format`, `typecheck`, `coverage`, `clean`, `docker-up`, `docker-down`.
- **Community Files** — `CODE_OF_CONDUCT.md`, `SECURITY.md`, `CONTRIBUTING.md`, GitHub issue/PR templates.
- **`sensitive_params` parameter** — All decorators now accept `sensitive_params` to exclude specific parameter names from cache keys.

### Security

- **SHA-256 Cache Key Hashing** — All cache keys are now SHA-256 hashed. Prevents sensitive data (tokens, PII) from appearing in plaintext in cache keys and logs.
- **Automatic Log Masking** — Parameter values with known sensitive keywords (`token`, `api_key`, `password`, `secret`, etc.) are automatically masked as `***MASKED***` in structured logs.

### Fixed

- **PostgresCache.invalidate_tags()** — Was loading all cache entries into memory for Python-side tag matching (OOM risk on large tables). Now uses server-side filtering with GIN index + `jsonb @>` operator.
- **SemanticCache O(n) eviction** — `list.pop(0)` caused linear time complexity. Replaced with `collections.deque(maxlen=...)` for O(1) append and automatic LRU eviction.
- **MemoryCache race conditions** — Added `asyncio.Lock` protection for all critical sections under multi-threaded load.

### Changed

- **Packaging** — Removed `setup.py`, unified on `pyproject.toml` (PEP 621 compliant). Version bumped to `0.2.0`.

---

## [0.1.1] — 2026-05-10

### Fixed
- **README**: Fixed image display on PyPI by using absolute GitHub URLs.

### Added
- **MCP Integration**: Helper to convert ToolOps-decorated tools to Model Context Protocol definitions.
- **Enhanced Sync Support**: `sync_wrapper` now handles existing event loops via `asyncio.run_coroutine_threadsafe`.
- **Personal Branding**: Integrated [Hedi MANAI](https://hedimanai.vercel.app/) professional profiles and branding.
- **CLI & Operations**: Added a full-featured CLI (`toolops`) for system health checks (`doctor`), cache statistics (`stats`), metrics (`metrics`), and management (`clear`, `inspect-key`).

### Removed
- **Redis Backend**: Removed RedisCache and RedisRequestCoalescer to simplify the core SDK and focus on modern backends (Postgres, Semantic).

### Planned
- **Web Dashboard**: Real-time metrics, cost attribution, and hit rates UI.
- **Budget Control**: Hard limits on tool-induced API costs per hour/day.
- **Native MCP Server**: One-click deployment of ToolOps tools as a standalone host.
- **Streaming Middleware**: Support for streaming tool outputs in real-time.
- **New Backends**: MariaDB, ChromaDB, and Pinecone support.

---

## [0.1.0] — 2026-04-26

First public release of ToolOps. 🎉

### Added

**Core decorators**
- `@tool(...)` — universal decorator with full configuration
- `@readonly(...)` — shortcut for cached read-only tools
- `@sideeffect(...)` — shortcut for uncached side-effect tools
- `@stateful(...)` — shortcut for short-TTL stateful tools

**Cache backends**
- `MemoryCache` — in-process TTL cache, zero dependencies
- `PostgresCache` — PostgreSQL backend via `asyncpg` (`pip install toolops`)
- `FileCache` — file-system JSON cache, zero dependencies
- `SemanticCache` — similarity-based cache using cosine distance

**Semantic cache**
- `SentenceTransformerEmbedder` — local embedder via `sentence-transformers`
- `OpenAIEmbedder` — cloud embedder via OpenAI Embeddings API
- Pure-Python cosine similarity fallback (no numpy required)
- Configurable similarity threshold (default: 0.92)
- Automatic TTL expiry and capacity eviction

**Infrastructure**
- `CacheManager` — central registry, supports multiple named backends
- `RequestCoalescer` — collapses concurrent identical calls into one execution
- `ToolOpsLogger` — structured JSON logging (timestamp, event, tool, duration)
- Retry with configurable count, delay and exponential backoff
- Per-tool timeout via `asyncio.wait_for`
- Full async and sync function support

**Developer experience**
- Zero required dependencies for core usage
- Optional extras: `[postgres]`, `[semantic]`, `[openai]`, `[all]`
- Type hints throughout, mypy strict compatible
- pytest suite with asyncio support
- CI/CD via GitLab CI
- Apache 2.0 license

### Notes
- Python 3.9+ required
- All cache backends implement the abstract `CacheBackend` interface
- Custom backends can be added by subclassing `CacheBackend`
