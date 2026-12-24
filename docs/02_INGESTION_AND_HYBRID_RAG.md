# 📄 Module 2: Ingestion & Hybrid RAG Retrieval Engine

## 1. Overview & Responsibility
This module handles:
1. **Resume Ingestion:** Parsing PDF resumes with exact page-level text extraction (`[Page X]`).
2. **Job Requirement Normalization:** Transforming raw text, job URLs, or structured forms into a canonical `JobSpecification` with weighted rubrics.
3. **Hybrid Retrieval:** Dual indexing using dense vector embeddings (ChromaDB) and sparse lexical search (BM25).
4. **Rank Fusion & Reranking:** Merging retrieval streams via Reciprocal Rank Fusion (RRF) and filtering top passages through a Cross-Encoder reranker.

---

## 2. Architecture & Data Flow

```mermaid
flowchart TD
    subgraph ResumeIngestion ["Resume Ingestion"]
        PDF["Candidate PDF Resume"] --> PyPDF["Page-Aware PDF Parser"]
        PyPDF --> Chunks["Text Chunks + Metadata (page_number)"]
        Chunks --> DenseStore["ChromaDB Vector Store (Embeddings)"]
        Chunks --> SparseStore["BM25 Lexical Index (Keywords)"]
    end

    subgraph JobIngestion ["Job Requirement Ingestion"]
        JD["Raw Text / Form / Job URL"] --> JDAdapter["Job Normalizer Adapter"]
        JDAdapter --> CanonicalJD["JobSpecification Model (Rubrics & Weights)"]
    end

    subgraph HybridSearch ["Hybrid Retrieval & Reranking"]
        CanonicalJD --> QueryBuilder["Targeted Query Builder"]
        QueryBuilder --> DenseRetrieval["ChromaDB Top-K"]
        QueryBuilder --> SparseRetrieval["BM25 Top-K"]
        DenseRetrieval & SparseRetrieval --> RRF["Reciprocal Rank Fusion (RRF)"]
        RRF --> CandidatePassages["Fused Candidate Passages (Top 15)"]
        CandidatePassages --> Reranker["Cross-Encoder Reranker"]
        Reranker --> FinalContext["Top 3-4 High-Precision Passages with Page Citations"]
    end
```

---

## 3. Files & Current Implementation Status

| File | Status | Description |
| :--- | :---: | :--- |
| [`app/models/job_spec.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/models/job_spec.py) | **COMPLETED** | `JobSpecification`, `RubricWeights` (with sum=1.0 validator), `StrictnessLevel`, and `JobIngestRequest`. |
| [`app/models/candidate.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/models/candidate.py) | **COMPLETED** | `PageCitation`, `SkillMatch`, `CandidateMetadata`, `ScoreBreakdown`, and `ScreeningResult` (including `detected_experience_years`). |
| [`app/services/rag/ingestion.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/services/rag/ingestion.py) | **COMPLETED** | Page-aware PyPDF extraction (`1-indexed`), overlapping chunking with `candidate_id` + `page_number` metadata, Gemini embeddings, and ChromaDB `upsert()`. |
| [`app/services/rag/retrievers.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/services/rag/retrievers.py) | **COMPLETED** | `RetrievedChunk` shared model, `tokenize()`, `dense_search()` (ChromaDB cosine similarity filtered by `candidate_id`), and `sparse_bm25_search()` (in-memory `BM25Okapi` reusing ChromaDB raw texts). |
| [`app/services/rag/hybrid.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/services/rag/hybrid.py) | **COMPLETED** | Pure-Python `reciprocal_rank_fusion()` ($k=60$) and `hybrid_search()` orchestrating Dense + BM25 retrievers for a single `candidate_id`. |
| [`app/services/rag/reranker.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/services/rag/reranker.py) | **COMPLETED** | Cloud API listwise reranker (`rerank_chunks()`) using Gemini structured output, XML prompt-injection delimiters, short-circuit bypass, and graceful fallback to RRF order. |

---

## 4. Current Standing & Working Notes
* **Current State:** **Phase 2 (Ingestion & Hybrid RAG) is 100% complete** (`ingestion.py`, `retrievers.py`, `hybrid.py`, `reranker.py`).
* **Next Steps (Phase 3):**
  * Build structured LLM evaluator + deterministic Python scorer.
  * Wire the LangGraph screening workflow.

---

## 5. Senior Interview Defense
* **Why Hybrid Search instead of pure Vector Search?**
  * Dense vector embeddings excel at semantic concepts but fail on exact technical acronyms, certifications (e.g. *"AWS SAP-C02"*, *"CKA"*), and version numbers (e.g. *"Python 3.13"*). BM25 guarantees keyword matches, while dense embeddings capture conceptual relevance.
* **Why Cross-Encoder Reranker?**
  * Bi-encoders compute embeddings for query and document independently to allow fast vector indexing. However, they miss fine-grained semantic interactions. A cross-encoder performs full cross-attention over `(Query, Passage)`, filtering out irrelevant chunks and cutting LLM token costs by ~60%.

