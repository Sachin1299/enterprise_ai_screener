# 🌐 Module 4: API Routing, Middleware & Observability

## 1. Overview & Responsibility
This module exposes the application capabilities to clients and manages runtime observability:
1. **FastAPI Application:** RESTful endpoints with OpenAPI/Swagger documentation.
2. **Modular Routers:** Clean separation between Candidate Ingestion, Screening Evaluation, and Recruiter Actions.
3. **Observability & Tracing:** Deep integration with **Langfuse** to track LLM token counts, latency, monetary cost, and RAG Triad scores (Faithfulness & Answer Relevancy).
4. **Resilience Middleware:** Exponential backoff with full jitter (via `tenacity`) for handling upstream LLM API rate limits (HTTP 429).

---

## 2. Architecture & Data Flow

```mermaid
flowchart LR
    Client[HTTP Client / Recruiter Portal] --> FastAPI["FastAPI Application (app/main.py)"]
    
    subgraph MiddlewareLayer ["Middleware & Guards"]
        FastAPI --> CORS[CORS Middleware]
        FastAPI --> RetryGuard["Retry with Exponential Backoff + Full Jitter"]
        FastAPI --> Handlers[Global Exception Handlers]
    end
    
    subgraph Routers ["Modular APIRouters"]
        RetryGuard --> R1["/candidates (Upload & Ingestion)"]
        RetryGuard --> R2["/screening (Trigger AI Evaluation)"]
        RetryGuard --> R3["/actions (HITL Approvals & Resumes)"]
    end
    
    subgraph Observability ["Langfuse Tracing"]
        R1 & R2 & R3 -.-> LangfuseHandler["Langfuse Callback Handler"]
        LangfuseHandler --> CloudDashboard["Langfuse Tracing Dashboard (Latency, Tokens, Cost, Evals)"]
    end
```

---

## 3. Files & Current Implementation Status

| File | Status | Description |
| :--- | :---: | :--- |
| [`app/main.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/main.py) | **COMPLETED** | Application factory `create_app()`, `lifespan` manager, CORS middleware, `/` and `/health` endpoints. |
| [`app/core/observability.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/core/observability.py) | **COMPLETED** | Thread-safe `LangfuseV2CallbackHandler` (Langfuse v2 REST client `langfuse==2.60.10` + LangChain 1.x), `log_screening_scores()` (`overall_match_score`, `skills_score`, `experience_score`, `domain_score`), and `flush_langfuse()`. Returns `[]` cleanly when keys aren't set. |
| `app/routers/candidates.py` | **PLANNED** (Phase 4) | Resume PDF upload, validation, and storage. |
| [`app/routers/screening.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/routers/screening.py) | **COMPLETED** | `POST /api/v1/screening/evaluate` (`multipart/form-data`: PDF `resume` + JSON `job_spec` + optional `candidate_name`). Validates PDF, saves under UUID filename, runs ingestion → 4-node LangGraph with Langfuse callbacks → returns `ScreeningResult`. |
| `app/routers/actions.py` | **PLANNED** (Phase 4) | Recruiter decision endpoints (`/approve`, `/reject`) to resume LangGraph HITL checkpoints. |
| `app/core/resilience.py` | **PLANNED** (Phase 4) | Retry decorators using `tenacity` configured with exponential backoff and randomized full jitter. |

---

## 4. Current Standing & Working Notes
* **Current State:** **Phase 1 API & Observability complete** (`app/main.py`, `app/core/observability.py`, `app/routers/screening.py` wired with Langfuse flush on shutdown).
* **Next Steps (Phase 2):**
  * Add `app/routers/candidates.py` (separate upload/list endpoints) and `app/routers/actions.py` (HITL `/approve`, `/reject` resume endpoints).
  * Add `app/core/resilience.py` retry decorators with `tenacity` (exponential backoff + full jitter).

---

## 5. Senior Interview Defense
* **What is Exponential Backoff with Full Jitter and why is it needed?**
  * Under heavy concurrent load or rate limit spikes (HTTP 429), fixed retry delays cause requests to retry at the exact same time ("thundering herd problem"). Full jitter randomizes the sleep interval: $t = \text{random}(0, \min(M, B \cdot 2^i))$, spreading traffic evenly and smoothing out traffic spikes.
* **How do you monitor production GenAI pipelines?**
  * We use Langfuse to trace every request: from raw user input, retrieval latency, token consumption, prompt versions, to output evaluations (RAG Triad scores for Faithfulness and Groundedness).

