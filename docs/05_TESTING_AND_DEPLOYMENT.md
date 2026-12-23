# 🚢 Module 5: Testing, Containerization & CI/CD

## 1. Overview & Responsibility
This module ensures enterprise software engineering rigor:
1. **Automated Testing:** Pytest unit and integration test suite covering configurations, data models, error handlers, and API endpoints.
2. **Containerization:** Lightweight, multi-stage Dockerfile ensuring zero dependency drift across environments.
3. **Orchestration:** `docker-compose.yml` for single-command spin-up of the FastAPI application and ChromaDB persistence.
4. **CI/CD Automation:** GitHub Actions pipeline executing linting, type checks, and tests on every push.

---

## 2. Architecture & CI/CD Pipeline

```mermaid
flowchart LR
    Dev[Developer Push] --> GH["GitHub Actions CI Pipeline"]
    
    subgraph CI ["Continuous Integration"]
        GH --> Lint["Code Quality & Linting (flake8/ruff)"]
        Lint --> Tests["Pytest Automated Test Suite"]
        Tests --> Build["Multi-Stage Docker Build"]
    end
    
    subgraph CD ["Continuous Deployment / Artifacts"]
        Build --> Registry["Container Registry / GHCR"]
        Registry --> Compose["docker-compose up (FastAPI + ChromaDB)"]
    end
```

---

## 3. Files & Current Implementation Status

| File | Status | Description |
| :--- | :---: | :--- |
| [`tests/test_health.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/tests/test_health.py) | **COMPLETED** | Integration tests for settings loading, rubric weight validation, and `/` + `/health` endpoints. |
| [`tests/test_phase1.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/tests/test_phase1.py) | **COMPLETED** | Mocked unit & integration tests covering chunking, BM25 IDF=0 edge case, RRF fusion, reranker fallback, scoring strictness modes, 4-node LangGraph execution, and `POST /api/v1/screening/evaluate`. |
| `Dockerfile` | **PLANNED** (Phase 5) | Multi-stage, non-root lightweight production Docker container. |
| `docker-compose.yml` | **PLANNED** (Phase 5) | Single-command deployment orchestrating FastAPI and volume mounts. |
| `.github/workflows/ci.yml` | **PLANNED** (Phase 5) | Automated test execution and container build pipeline. |

---

## 4. Current Standing & Working Notes
* **Current State:** Baseline health tests (`tests/test_health.py`) and full Phase 1 suite (`tests/test_phase1.py`) are implemented.
* **Next Steps:**
  * Build multi-stage `Dockerfile` using Python 3.13-slim.
  * Configure `docker-compose.yml` with persistent volume mounts for `./data`.
  * Add GitHub Actions workflow (`.github/workflows/ci.yml`) for PR verification.

---

## 5. Senior Interview Defense
* **Why Multi-Stage Docker builds?**
  * Single-stage builds carry build tools, compilers, and cache files into the final image, resulting in image sizes over 1.5 GB. Multi-stage builds compile dependencies in a builder stage and copy only wheels/binaries into a lean runtime image (~250 MB), drastically reducing attack surface and startup time.
* **How are external LLM calls tested in CI without incurring API costs?**
  * External API calls to Gemini and Langfuse are mocked using `pytest-mock` or `httpx.MockTransport`. This guarantees determinism, fast execution in under 5 seconds, and zero API costs during CI runs.

