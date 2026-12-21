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
| `app/models/agent_state.py` | **PLANNED** (Phase 3) | Typed Pydantic state definition tracking evidence, match scores, gaps, and approval status. |
| `app/services/agent/tools.py` | **PLANNED** (Phase 3) | Distinct toolsets: Safe read tools vs. mutating communication tools. |
| `app/services/agent/graph.py` | **PLANNED** (Phase 3) | `StateGraph` definition with checkpointer (`MemorySaver`), routing logic, and `interrupt_before`. |

---

## 4. Current Standing & Working Notes
* **Current State:** Architecture and exception contracts established.
* **Next Steps (Phase 3):**
  * Define `AgentState` schema using Pydantic and TypedDict.
  * Implement safe tools (`benchmark_salary`, `taxonomy_check`).
  * Implement mutating tools (`draft_invite`, `draft_rejection`).
  * Assemble `StateGraph` with interrupt hooks for Human-in-the-Loop sign-off.

---

## 5. Senior Interview Defense
* **Why LangGraph instead of autonomous CrewAI or AutoGPT?**
  * Enterprise recruiting has strict legal compliance requirements (EEOC, bias audits). Autonomous agents can wander into non-deterministic loops or trigger unauthorized communications. LangGraph provides deterministic graph topology, explicit state persistence, cycle limits, and checkpoint resumes.
* **How does HITL work in production?**
  * The graph halts before mutating nodes using `interrupt_before=["draft_invite", "draft_rejection"]`. The state is serialized to a persistent checkpointer using a unique `thread_id`. The recruiter inspects the draft via an API call; once approved, the execution resumes by invoking `graph.invoke(None, config={"configurable": {"thread_id": ...}})`.

