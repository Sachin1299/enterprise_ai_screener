# AI Engineer Transition — Progress Tracker

This document tracks current standing, completed modules, active sessions, and upcoming waves as defined in `AiEngineer_Plan.xlsx`.

---

## 📌 Overall Summary
- **Total Roadmap Topics:** 225
- **Already Learned / Marked Done:** 163 / 225 (~72%)
- **Active Wave:** Wave 3 — Ship and Operate
- **Primary Project:** [`enterprise_ai_screener`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener) (FastAPI + LangChain + LangGraph + ChromaDB + BM25 + Gemini + Langfuse)

---

## 🌊 Wave Breakdown & Status

### Wave 1: GenAI Fundamentals (Must) — *COMPLETED*
- [x] **1.1: How LLMs work + API parameters** *(Inference, tokens, context windows, temperature/sampling, max tokens)*
- [x] **1.2: Hallucination, grounding, model selection** *(Hallucination causes, grounding strategies, cost/latency tradeoffs, model tiers)*
- [x] **1.3: Production Prompt Engineering** *(Role, instruction, context design, delimiters, structured output, negative constraints)*
- [x] **1.4: Resilient LLM calls** *(Error handling, retries with exponential backoff + jitter, rate limits 429, auth fail-fast, FastAPI exception handlers)*

---

### Wave 2: RAG & Agent Depth (Must) — *COMPLETED*
- [x] **2.1: RAG answer quality** *(Citations, page-level attribution, BM25 vs Vector search trade-offs, Cross-Encoder reranking)*
- [x] **2.2: RAG evaluation & Langfuse evals** *(RAG Triad, Faithfulness, Answer Relevancy, Golden dataset, LLM-as-a-judge, Langfuse score logging)*
- [x] **2.3: LangGraph persistence** *(StateGraph, checkpointers, thread_id, interrupt_before for Human-in-the-Loop approvals)*
- [x] **2.4: LangGraph reliability** *(Error handling, cycle breakers, maximum recursion limits)*
- [x] **2.5: Agentic concepts & security** *(Agent vs deterministic DAG, planning/decomposition, prompt injection, guardrails)*
- [x] **2.6: Multi-Agent Systems & CrewAI** *(Sequential vs hierarchical processes, agent handoffs, failure modes)*
- [x] **2.7: Model Context Protocol (MCP)** *(MCP architecture, client-server lifecycle, tools, resources, and prompts)*

---

### Wave 3: Ship and Operate (Must) — *IN PROGRESS*
- [ ] **3.1: Python & FastAPI hygiene** *(Structured logging, config, exceptions, pytest baseline done; APIRouter modularization pending)*
- [ ] **3.2: Docker containerization** *(Multi-stage Dockerfile for FastAPI, compose networking, volume mounts)*
- [ ] **3.3: AWS Essentials** *(IAM least-privilege roles, Parameter Store/Secrets Manager, CloudWatch)*
- [ ] **3.4: CI/CD Pipelines** *(GitHub Actions automated test & Docker build/push)*
- [ ] **3.5: Capstone Deployment** *(Enterprise AI Screener deployed with Langfuse monitoring)*

---

### Wave 4: Interview Packaging (Must) — *QUEUED*
- [ ] **4.1: GenAI System Design** *(End-to-end whiteboard architecture of an enterprise RAG assistant)*
- [ ] **4.2: Mock Interview Drills** *(Resume walkthrough + 40 core GenAI technical questions)*

---

### Waves 5 & 6 (Should / Optional)
- [ ] **Wave 5: Model Ecosystem & Vector DBs** *(Ollama/Llama local models, Hugging Face Hub, Weaviate, Pinecone, Qwen/DeepSeek)*
- [ ] **Wave 6: Awareness & Enterprise Integrations** *(N8N, ServiceNow API, SharePoint integration, Postgres JSONB/SQS)*

---

## 📝 Codebase Mapping (`enterprise_ai_screener`)
| Phase / Module | Doc | Relevant File(s) in Repo | Status |
| :--- | :--- | :--- | :---: |
| **1. Core Foundation & Config** | [`docs/01_CORE_AND_CONFIG.md`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/docs/01_CORE_AND_CONFIG.md) | [`app/core/config.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/core/config.py), [`app/core/logger.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/core/logger.py), [`app/core/exceptions.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/core/exceptions.py), [`.env.example`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/.env.example) | **Completed** |
| **2. Ingestion & Hybrid RAG** | [`docs/02_INGESTION_AND_HYBRID_RAG.md`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/docs/02_INGESTION_AND_HYBRID_RAG.md) | [`job_spec.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/models/job_spec.py), [`candidate.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/models/candidate.py), [`ingestion.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/services/rag/ingestion.py), [`retrievers.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/services/rag/retrievers.py), [`hybrid.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/services/rag/hybrid.py), [`reranker.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/services/rag/reranker.py) | **Completed** |
| **3. LangGraph Screening Agent** | [`docs/03_LANGGRAPH_SCREENING_AGENT.md`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/docs/03_LANGGRAPH_SCREENING_AGENT.md) | [`evaluator.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/services/llm/evaluator.py), [`scoring.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/services/scoring.py), [`agent_state.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/models/agent_state.py), [`graph.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/services/agent/graph.py) | **Phase 1 Done** |
| **4. API & Observability** | [`docs/04_API_AND_OBSERVABILITY.md`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/docs/04_API_AND_OBSERVABILITY.md) | [`app/main.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/main.py), [`app/core/observability.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/core/observability.py), [`app/routers/screening.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/routers/screening.py) | **Phase 1 Done** |
| **5. Testing & Deployment** | [`docs/05_TESTING_AND_DEPLOYMENT.md`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/docs/05_TESTING_AND_DEPLOYMENT.md) | [`tests/test_health.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/tests/test_health.py), [`tests/test_phase1.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/tests/test_phase1.py) (`Dockerfile`, `docker-compose.yml`, CI planned) | **Tests Done** |

