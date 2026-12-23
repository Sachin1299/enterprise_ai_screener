from typing import Optional
from typing_extensions import TypedDict

from app.models.candidate import ScreeningResult
from app.models.job_spec import JobSpecification
from app.services.llm.evaluator import (
    DomainEvaluation,
    ExperienceEvaluation,
    SkillsEvaluation,
)


class ScreeningState(TypedDict, total=False):
    """
    Shared state passed across every node in the LangGraph screening workflow.

    Design note:
      - `total=False` allows nodes to start with only inputs (`candidate_id`, `job_spec`)
        and return partial dict updates (e.g. `{"skills_eval": ...}`).
      - Each parallel node writes to its own distinct key so LangGraph merges cleanly
        with zero key conflicts.
      - Only serializable data lives in state (never LLM/DB client objects) so
        checkpointers can safely persist state in Phase 2 HITL workflows.
    """
    # Inputs
    candidate_id: str
    candidate_name: Optional[str]
    job_spec: JobSpecification
    persist_directory: Optional[str]

    # Parallel evaluation outputs (1 distinct key per node)
    skills_eval: SkillsEvaluation
    experience_eval: ExperienceEvaluation
    domain_eval: DomainEvaluation

    # Final deterministic output
    result: ScreeningResult

