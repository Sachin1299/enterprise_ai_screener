import json
import os
import shutil
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, UploadFile, status
from pydantic import ValidationError

from app.core.config import get_settings
from app.core.exceptions import InvalidJobSpecificationError, ResumeParsingError
from app.core.logger import get_logger
from app.core.observability import get_langfuse_callbacks, log_screening_scores
from app.models.candidate import ScreeningResult
from app.models.job_spec import JobSpecification
from app.services.agent.graph import run_screening
from app.services.rag.ingestion import ingest_resume_pdf

logger = get_logger("app.routers.screening")

router = APIRouter(prefix="/api/v1/screening", tags=["Screening"])


@router.post(
    "/evaluate",
    response_model=ScreeningResult,
    status_code=status.HTTP_200_OK,
    summary="Upload candidate resume + job requirement and return grounded match verdict",
)
def evaluate_candidate(
    resume: UploadFile = File(..., description="Candidate resume PDF file"),
    job_spec: str = Form(
        ...,
        description=(
            'JSON string matching JobSpecification, e.g. '
            '{"title":"Java Dev","min_experience_years":3,"must_have_skills":["Java","Kafka"]}'
        ),
    ),
    candidate_name: Optional[str] = Form(default=None, description="Optional candidate display name"),
) -> ScreeningResult:
    """
    Phase 1 End-to-End Screening Endpoint (sync `def` so FastAPI runs blocking PDF/DB/LLM
    I/O cleanly in a threadpool without blocking the asyncio event loop).
    """
    settings = get_settings()

    # 1. Validate PDF file upload
    original_name = Path(resume.filename or "resume.pdf").name
    if not original_name.lower().endswith(".pdf"):
        raise ResumeParsingError(
            file_name=original_name,
            reason="Only PDF resume files are supported in Phase 1.",
        )

    # 2. Parse & validate JobSpecification JSON string
    try:
        parsed_json = json.loads(job_spec)
        validated_job = JobSpecification.model_validate(parsed_json)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise InvalidJobSpecificationError(reason=str(exc))

    # 3. Save PDF with UUID filename (prevents path traversal & name collisions)
    candidate_id = str(uuid.uuid4())
    os.makedirs(settings.upload_directory, exist_ok=True)
    saved_path = os.path.join(settings.upload_directory, f"{candidate_id}.pdf")

    with open(saved_path, "wb") as buffer:
        shutil.copyfileobj(resume.file, buffer)

    logger.info(
        f"Received screening request for candidate '{candidate_id}'",
        extra={"candidate_id": candidate_id, "job_title": validated_job.title},
    )

    # 4. Ingest PDF -> chunks -> Gemini embeddings -> ChromaDB
    ingest_resume_pdf(
        file_path=saved_path,
        candidate_id=candidate_id,
        file_name=original_name,
    )

    # 5. Execute 4-node parallel LangGraph workflow with Langfuse tracing
    callbacks = get_langfuse_callbacks(
        session_id=candidate_id,
        user_id="hr_portal",
        tags=["phase1", validated_job.strictness_level.value],
    )
    try:
        result = run_screening(
            candidate_id=candidate_id,
            candidate_name=candidate_name,
            job_spec=validated_job,
            callbacks=callbacks,
            thread_id=candidate_id,
        )
        log_screening_scores(callbacks, result)
        return result
    finally:
        for cb in callbacks:
            if hasattr(cb, "flush"):
                cb.flush()

