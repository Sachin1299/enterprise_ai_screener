from typing import Any, Dict, List, Optional

from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph

from app.core.config import get_settings
from app.core.logger import get_logger
from app.models.agent_state import ScreeningState
from app.models.candidate import ScreeningResult
from app.models.job_spec import JobSpecification
from app.services.llm.evaluator import (
    evaluate_domain,
    evaluate_experience,
    evaluate_skills,
)
from app.services.rag.hybrid import hybrid_search
from app.services.rag.reranker import rerank_chunks
from app.services.scoring import compute_screening_result

logger = get_logger("app.services.agent.graph")


def _retrieve_and_rerank(
    query: str,
    candidate_id: str,
    persist_directory: Optional[str] = None,
    llm: Optional[ChatGoogleGenerativeAI] = None,
    top_k: int = 10,
    top_n: int = 4,
):
    """
    Reusable faceted retrieval funnel:
      Hybrid Search (Dense + BM25 + RRF) -> Top `top_k` -> Rerank -> Top `top_n`.
    """
    fused = hybrid_search(
        query=query,
        candidate_id=candidate_id,
        top_k=top_k,
        persist_directory=persist_directory,
    )
    return rerank_chunks(query=query, chunks=fused, top_n=top_n, llm=llm)


def build_screening_graph(
    llm: Optional[ChatGoogleGenerativeAI] = None,
    checkpointer: Optional[Any] = None,
):
    """
    Builds and compiles the 4-node LangGraph Screening Workflow (Option A):

                     ┌─> skills_node     ─┐
        START ───────┼─> experience_node ─┼──> score_node ──> END
                     └─> domain_node     ─┘

    Why 3 parallel nodes?
      - Faceted retrieval: certifications/degrees on page 3 are never buried by skill bullets.
      - Clean per-node observability in Langfuse (latency, tokens, failures per facet).
      - `score_node` is pure Python (0 LLM calls, 100% deterministic math).
    """

    def skills_node(state: ScreeningState) -> Dict[str, Any]:
        job: JobSpecification = state["job_spec"]
        skills = job.must_have_skills + job.good_to_have_skills
        query = f"{job.title} technical skills: {', '.join(skills)}" if skills else job.title

        top_chunks = _retrieve_and_rerank(
            query=query,
            candidate_id=state["candidate_id"],
            persist_directory=state.get("persist_directory"),
            llm=llm,
        )
        skills_eval = evaluate_skills(chunks=top_chunks, job_spec=job, llm=llm)
        return {"skills_eval": skills_eval}

    def experience_node(state: ScreeningState) -> Dict[str, Any]:
        job: JobSpecification = state["job_spec"]
        query = (
            f"years of experience employment history job roles timeline "
            f"company duration for {job.title}"
        )

        top_chunks = _retrieve_and_rerank(
            query=query,
            candidate_id=state["candidate_id"],
            persist_directory=state.get("persist_directory"),
            llm=llm,
        )
        exp_eval = evaluate_experience(chunks=top_chunks, job_spec=job, llm=llm)
        return {"experience_eval": exp_eval}

    def domain_node(state: ScreeningState) -> Dict[str, Any]:
        job: JobSpecification = state["job_spec"]
        dept = job.department or ""
        query = (
            f"certifications education degree industry domain {dept} "
            f"relevant to {job.title}"
        ).strip()

        top_chunks = _retrieve_and_rerank(
            query=query,
            candidate_id=state["candidate_id"],
            persist_directory=state.get("persist_directory"),
            llm=llm,
        )
        domain_eval = evaluate_domain(chunks=top_chunks, job_spec=job, llm=llm)
        return {"domain_eval": domain_eval}

    def score_node(state: ScreeningState) -> Dict[str, Any]:
        result = compute_screening_result(
            candidate_id=state["candidate_id"],
            candidate_name=state.get("candidate_name"),
            job_spec=state["job_spec"],
            skills_eval=state["skills_eval"],
            exp_eval=state["experience_eval"],
            domain_eval=state["domain_eval"],
        )
        return {"result": result}

    builder = StateGraph(ScreeningState)

    # Register nodes
    builder.add_node("skills_node", skills_node)
    builder.add_node("experience_node", experience_node)
    builder.add_node("domain_node", domain_node)
    builder.add_node("score_node", score_node)

    # Parallel fan-out from START
    builder.add_edge(START, "skills_node")
    builder.add_edge(START, "experience_node")
    builder.add_edge(START, "domain_node")

    # Fan-in to deterministic score_node -> END
    builder.add_edge("skills_node", "score_node")
    builder.add_edge("experience_node", "score_node")
    builder.add_edge("domain_node", "score_node")
    builder.add_edge("score_node", END)

    return builder.compile(checkpointer=checkpointer)


def run_screening(
    candidate_id: str,
    job_spec: JobSpecification,
    candidate_name: Optional[str] = None,
    persist_directory: Optional[str] = None,
    callbacks: Optional[List[Any]] = None,
    llm: Optional[ChatGoogleGenerativeAI] = None,
    thread_id: Optional[str] = None,
) -> ScreeningResult:
    """
    Executes the full LangGraph screening workflow for one candidate + job specification.
    Enforces `recursion_limit` circuit breaker and accepts Langfuse callbacks.
    """
    settings = get_settings()
    graph = build_screening_graph(llm=llm)

    initial_state: ScreeningState = {
        "candidate_id": candidate_id,
        "candidate_name": candidate_name,
        "job_spec": job_spec,
        "persist_directory": persist_directory,
    }

    config: Dict[str, Any] = {
        "recursion_limit": settings.max_recursion_limit,
    }
    if callbacks:
        config["callbacks"] = callbacks
    if thread_id:
        config["configurable"] = {"thread_id": thread_id}

    logger.info(
        f"Starting LangGraph screening for candidate '{candidate_id}'",
        extra={"candidate_id": candidate_id, "job_title": job_spec.title},
    )

    final_state = graph.invoke(initial_state, config=config)
    return final_state["result"]

