# 🤖 Module 3: LangGraph Agentic Screening & HITL Engine

## 1. Overview & Responsibility
This module governs the autonomous screening and evaluation lifecycle:
1. **LangGraph State Machine:** A deterministic ReAct workflow evaluating a candidate's profile against a Job Description.
2. **Separation of Concerns:** Clear boundary between safe read-only tools and mutating side-effect tools.
3. **Human-in-the-Loop (HITL) Gate:** Checkpoints the execution state before executing any high-stakes mutating actions (sending interview invitations or rejection emails) and waits for recruiter approval.
4. **Resilience & Circuit Breakers:** Recursion depth limit (`max_recursion_limit=10`) preventing infinite tool loops.

---

## 2. Architecture & Data Flow

```mermaid
flowchart TD
    Start([Start Screening]) --> StateInit["Initialize State (candidate_id, job_spec, thread_id)"]
    StateInit --> Reasoner["Gemini 2.5/3.5 Reasoning Node"]
    Reasoner --> Router{"Tool Decision Router"}
    
    Router -->|Read-Only Action| ReadTools["Read Tools (Skill Taxonomy, Compensation Benchmark)"]
    ReadTools --> Reasoner
    
    Router -->|Mutating Action| HITL["🚨 HITL Approval Gate (interrupt_before)"]
    
    subgraph RecruiterApproval ["Human Recruiter Review"]
        HITL --> Checkpoint[State Saved to Checkpointer]
        Checkpoint --> RecruiterUI[Recruiter Dashboard Review]
        RecruiterUI -->|Approve / Modify / Reject| ResumeSignal[Resume Execution with thread_id]
    end
    
    ResumeSignal --> MutateTools["Execute Mutating Tool (Draft Invite / Send Rejection)"]
    MutateTools --> FinalReport["Generate Audit-Ready ScreeningResult"]
    FinalReport --> End([End Workflow])
```

---

## 3. Files & Current Implementation Status

| File | Status | Description |
| :--- | :---: | :--- |
| [`app/core/exceptions.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/core/exceptions.py) | **COMPLETED** | Includes `AgentRecursionLimitError` for tripping circuit breakers when recursion depth exceeds threshold. |
| [`app/services/llm/evaluator.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/services/llm/evaluator.py) | **COMPLETED** | Structured Gemini evidence extractors (`evaluate_skills`, `evaluate_experience` with injected `current_date`, `evaluate_domain`) with XML prompt-injection defense and zero score math. |
| [`app/services/scoring.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/services/scoring.py) | **COMPLETED** | Pure Python deterministic weighted scorer (`ScoreBreakdown`, `detected_experience_years`, `decide_action`, substring-deduplicated `citations_summary`). |
| [`app/models/agent_state.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/models/agent_state.py) | **COMPLETED** | `ScreeningState(TypedDict, total=False)` holding serializable inputs, 3 distinct parallel node outputs, and final `ScreeningResult`. |
| [`app/services/agent/graph.py`](file:///c:/Users/DELL/Desktop/Programs/Python/enterprise_ai_screener/app/services/agent/graph.py) | **COMPLETED** | 4-node Phase 1 `StateGraph` (`START` → parallel `skills_node`, `experience_node`, `domain_node` → `score_node` → `END`) with `recursion_limit` & Langfuse `callbacks` hook. |
| `app/services/agent/tools.py` | **PLANNED** (Phase 2 HITL) | Safe read tools vs. mutating communication tools (`draft_invite`, `draft_rejection`) with `interrupt_before` approval gates. |

---

## 4. Current Standing & Working Notes
* **Current State:** **Phase 1 Screening Workflow is complete** (`evaluator.py`, `scoring.py`, `agent_state.py`, `graph.py`).
* **Design Decision (Option A vs Option B):** Chosen **Option A** (3 separate LangGraph evaluation nodes with independent faceted retrieval + 3 focused LLM calls) for clear multi-node LangGraph showcase and per-node Langfuse debugging. In cost/rate-limit-constrained production systems, **Option B** (3 targeted retrievals → deduplicate → 1 combined LLM call) is noted as the practical optimization.
* **Next Steps:**
  * Step 5: Add Langfuse tracing hook (`app/core/observability.py`).
  * Step 6: Wire FastAPI router (`app/routers/screening.py`) + automated tests.
  * Phase 2 (later): Add HITL email drafting/approval tools (`interrupt_before` + `MemorySaver` / SQLite checkpointer).

---

## 5. Senior Interview Defense
* **Why LangGraph instead of autonomous CrewAI or AutoGPT?**
  * Enterprise recruiting has strict legal compliance requirements (EEOC, bias audits). Autonomous agents can wander into non-deterministic loops or trigger unauthorized communications. LangGraph provides deterministic graph topology, explicit state persistence, cycle limits, and checkpoint resumes.
* **How does HITL work in production?**
  * The graph halts before mutating nodes using `interrupt_before=["draft_invite", "draft_rejection"]`. The state is serialized to a persistent checkpointer using a unique `thread_id`. The recruiter inspects the draft via an API call; once approved, the execution resumes by invoking `graph.invoke(None, config={"configurable": {"thread_id": ...}})`.

