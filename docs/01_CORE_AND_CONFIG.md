# ⚙️ Module 1: Core Foundation & Configuration

## 1. Overview & Responsibility
This module handles all foundational infrastructure for the application:
* Environment variable loading and fail-fast startup validation.
* Dual-mode structured logging (Human-readable colored logs for local dev, JSON for cloud log aggregators like CloudWatch/Datadog).
* Centralized, domain-driven exception handling producing consistent RFC 7807-compliant JSON error responses.

---

## 2. Architecture & Data Flow

```mermaid
flowchart TD
    Env[".env File"] --> Config["app/core/config.py (Pydantic BaseSettings)"]
    Config --> Singleton["Cached Settings Instance (@lru_cache)"]
    
    Singleton --> AppStartup["app/main.py (lifespan)"]
    AppStartup --> LoggerInit["app/core/logger.py (setup_logging)"]
    
    AppStartup --> ErrorHandler["app/core/exceptions.py (register_exception_handlers)"]
    
    subgraph ExceptionLifecycle ["Global Error Interception"]
        Req[Incoming Request] --> Router[API Endpoint]
        Router -->|Throws BaseAppException| Handlers[register_exception_handlers]
        Handlers -->|Standard JSON| Client[Caller HTTP Response]
    end
```

---

## 3. Files & Current Implementation Status

| File | Status | Description |
| :--- | :---: | :--- |
| [`app/core/config.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/core/config.py) | **COMPLETED** | `Settings` model using `pydantic-settings`. Reads `.env`, validates types, and caches via `@lru_cache()`. |
| [`app/core/logger.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/core/logger.py) | **COMPLETED** | `JSONFormatter` for prod, `ColoredConsoleFormatter` for local dev. Silences noisy third-party libraries. |
| [`app/core/exceptions.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/core/exceptions.py) | **COMPLETED** | `BaseAppException` hierarchy + `register_exception_handlers` mapping domain errors to HTTP 400, 404, 422, 429, 500, 502. |
| [`app/__init__.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/__init__.py) | **COMPLETED** | Package root defining `__version__ = "1.0.0"`. |
| [`.env.example`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/.env.example) | **COMPLETED** | Configuration template documenting all required environment variables. |

---

## 4. Current Standing & Working Notes
* **Current State:** 100% complete and fully verified by unit tests in `tests/test_health.py`.
* **Verified Behavior:**
  * Application fails fast if settings are malformed.
  * Logging format switches automatically based on `APP_ENV` (`development` vs `production`).
  * Custom exceptions output consistent `{ "success": false, "error": { "code": "...", "message": "...", "details": {} } }`.

---

## 5. Senior Interview Defense
* **Why Pydantic Settings instead of `os.environ.get()`?** 
  * `os.environ.get()` fails late at runtime inside nested request loops. Pydantic Settings validates types and existence on application boot, preventing silent configuration drifts.
* **Why Structured JSON logging?**
  * Plain-text logs require brittle regular expressions to parse in log aggregators. JSON allows indexing by `trace_id`, `candidate_id`, and `level` directly in CloudWatch or Datadog.

