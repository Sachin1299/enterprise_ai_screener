from datetime import date
import json
import shutil
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.candidate import (
    PageCitation,
    RecommendedAction,
    ScreeningResult,
    SkillMatch,
    SkillMatchStatus,
)
from app.models.job_spec import JobSpecification, StrictnessLevel
from app.services.agent import graph as graph_module
from app.services.llm.evaluator import (
    DomainEvaluation,
    ExperienceEvaluation,
    SkillsEvaluation,
)
from app.services.rag.hybrid import reciprocal_rank_fusion
from app.services.rag.ingestion import chunk_pages, get_chroma_collection
from app.services.rag.reranker import ChunkRelevance, RerankOutput, rerank_chunks
from app.services.rag.retrievers import RetrievedChunk, sparse_bm25_search
from app.services.scoring import compute_screening_result


def _make_fake_llm(return_by_schema: dict):
    """Creates a minimal fake LLM compatible with `.with_structured_output(schema)`."""
    return SimpleNamespace(
        with_structured_output=lambda schema: SimpleNamespace(
            invoke=lambda _msgs: return_by_schema[schema]
        )
    )


def _sample_evaluations():
    skills = SkillsEvaluation(
        skill_matches=[
            SkillMatch(
                skill_name="Java",
                status=SkillMatchStatus.FOUND,
                citations=[PageCitation(page_number=1, exact_quote="3.5 yrs Java 21")],
                reasoning="Strong Java experience.",
            ),
            SkillMatch(
                skill_name="Kafka",
                status=SkillMatchStatus.FOUND,
                citations=[PageCitation(page_number=2, exact_quote="Kafka 50k msg/s")],
                reasoning="Production Kafka experience.",
            ),
            SkillMatch(
                skill_name="AWS",
                status=SkillMatchStatus.MISSING,
                citations=[],
                reasoning="Not found.",
            ),
        ]
    )
    exp = ExperienceEvaluation(
        total_experience_years=3.5,
        reasoning="Explicitly listed.",
        citations=[PageCitation(page_number=1, exact_quote="3.5 yrs Java 21")],
    )
    domain = DomainEvaluation(
        status=SkillMatchStatus.PARTIAL,
        strengths=["Event-driven backend"],
        concerns=["No AWS listed"],
        reasoning="Moderate domain fit.",
    )
    return skills, exp, domain


def test_chunk_pages_preserves_metadata():
    docs = chunk_pages(
        pages=[(1, "Java developer"), (2, "AWS Kafka architect")],
        candidate_id="cand_42",
        file_name="resume.pdf",
    )
    assert len(docs) == 2
    assert docs[0].metadata["candidate_id"] == "cand_42"
    assert docs[0].metadata["page_number"] == 1
    assert docs[1].metadata["page_number"] == 2
    assert docs[0].metadata["source_file"] == "resume.pdf"


def test_sparse_bm25_handles_tiny_two_chunk_resume():
    temp_dir = tempfile.mkdtemp()
    try:
        col = get_chroma_collection(temp_dir)
        col.upsert(
            ids=["c1", "c2"],
            documents=["Built Kafka consumers in Java 21", "React frontend developer"],
            embeddings=[[0.1, 0.2], [0.9, 0.8]],
            metadatas=[
                {"candidate_id": "u1", "page_number": 1},
                {"candidate_id": "u1", "page_number": 2},
            ],
        )
        hits = sparse_bm25_search("Java Kafka", "u1", top_k=2, persist_directory=temp_dir)
        assert [h.chunk_id for h in hits] == ["c1"]
        assert hits[0].source == "sparse"
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def test_rrf_fuses_and_deduplicates():
    a = RetrievedChunk(chunk_id="A", text="Java Kafka", score=0.9, source="dense")
    b = RetrievedChunk(chunk_id="B", text="Spring Boot", score=0.8, source="dense")
    c = RetrievedChunk(chunk_id="C", text="AWS Lambda", score=3.1, source="sparse")

    fused = reciprocal_rank_fusion([[a, b], [c, a]], k=60, top_k=3)
    assert [r.chunk_id for r in fused] == ["A", "C", "B"]
    assert all(r.source == "rrf" for r in fused)


def test_reranker_orders_short_circuits_and_falls_back():
    chunks = [
        RetrievedChunk(chunk_id="c1", text="React UI", score=0.02, source="rrf"),
        RetrievedChunk(chunk_id="c2", text="Java Kafka", score=0.019, source="rrf"),
        RetrievedChunk(chunk_id="c3", text="Spring Boot", score=0.018, source="rrf"),
    ]
    fake_llm = _make_fake_llm(
        {
            RerankOutput: RerankOutput(
                scores=[
                    ChunkRelevance(chunk_id="c1", relevance_score=0.1),
                    ChunkRelevance(chunk_id="c2", relevance_score=0.95),
                    ChunkRelevance(chunk_id="c3", relevance_score=0.7),
                ]
            )
        }
    )
    reranked = rerank_chunks("Java Kafka", chunks, top_n=2, llm=fake_llm)
    assert [r.chunk_id for r in reranked] == ["c2", "c3"]

    short = rerank_chunks("Java", chunks[:2], top_n=4)
    assert [r.chunk_id for r in short] == ["c1", "c2"]

    def _boom(_msgs):
        raise RuntimeError("API 429")

    broken_llm = SimpleNamespace(
        with_structured_output=lambda _s: SimpleNamespace(invoke=_boom)
    )
    fallback = rerank_chunks("Java Kafka", chunks, top_n=2, llm=broken_llm)
    assert [r.chunk_id for r in fallback] == ["c1", "c2"]


def test_scoring_balanced_vs_strict_vs_lenient():
    skills, exp, domain = _sample_evaluations()

    balanced_job = JobSpecification(
        title="Java Dev",
        min_experience_years=3.0,
        must_have_skills=["Java", "Kafka", "AWS"],
        strictness_level=StrictnessLevel.BALANCED,
    )
    strict_job = balanced_job.model_copy(update={"strictness_level": StrictnessLevel.STRICT})
    lenient_job = balanced_job.model_copy(update={"strictness_level": StrictnessLevel.LENIENT})

    res_bal = compute_screening_result("u1", balanced_job, skills, exp, domain)
    res_str = compute_screening_result("u1", strict_job, skills, exp, domain)
    res_len = compute_screening_result("u1", lenient_job, skills, exp, domain)

    assert res_bal.recommended_action == RecommendedAction.INVITE
    assert res_str.recommended_action == RecommendedAction.REJECT
    assert res_len.recommended_action == RecommendedAction.INVITE
    assert res_bal.missing_critical_skills == ["AWS"]
    assert res_bal.overall_match_score == 73.34
    assert res_bal.detected_experience_years == 3.5
    assert res_bal.score_breakdown.skills_score == 66.67
    assert res_bal.score_breakdown.experience_score == 100.0
    assert res_bal.score_breakdown.domain_score == 50.0


def test_experience_prompt_injects_current_date_and_deduplicates_substring_citations():
    from app.services.llm.evaluator import evaluate_experience

    captured_prompts = []

    def _capture(msgs):
        captured_prompts.append(" ".join(m.content for m in msgs))
        return ExperienceEvaluation(total_experience_years=3.5, reasoning="ok")

    fake_llm = SimpleNamespace(
        with_structured_output=lambda _s: SimpleNamespace(invoke=_capture)
    )
    job = JobSpecification(title="Java Dev", min_experience_years=3.0, must_have_skills=["Java"])
    chunks = [
        RetrievedChunk(
            chunk_id="c1",
            text="12/2025 - Present",
            metadata={"page_number": 1},
            score=0.9,
            source="reranked",
        )
    ]

    evaluate_experience(chunks, job, llm=fake_llm, current_date=date(2026, 12, 24))
    assert "2026-12-24" in captured_prompts[0]

    # Verify shorter substring citation on the same page is absorbed by the longer quote
    skills = SkillsEvaluation(
        skill_matches=[
            SkillMatch(
                skill_name="Kafka",
                status=SkillMatchStatus.FOUND,
                citations=[
                    PageCitation(page_number=1, exact_quote="Apache Kafka"),
                    PageCitation(
                        page_number=1,
                        exact_quote="Languages & Backend: Java, Apache Kafka",
                    ),
                ],
                reasoning="Found.",
            )
        ]
    )
    exp = ExperienceEvaluation(
        total_experience_years=3.5,
        reasoning="ok",
        citations=[PageCitation(page_number=1, exact_quote="apache   kafka")],
    )
    domain = DomainEvaluation(status=SkillMatchStatus.FOUND, reasoning="ok")
    res = compute_screening_result("u1", job, skills, exp, domain)
    assert len(res.citations_summary) == 1
    assert res.citations_summary[0].exact_quote == "Languages & Backend: Java, Apache Kafka"


def test_langgraph_four_node_workflow():
    skills, exp, domain = _sample_evaluations()
    fake_llm = _make_fake_llm(
        {
            SkillsEvaluation: skills,
            ExperienceEvaluation: exp,
            DomainEvaluation: domain,
        }
    )
    fake_chunks = [
        RetrievedChunk(
            chunk_id="c1",
            text="3.5 yrs Java Kafka",
            metadata={"page_number": 1},
            score=0.9,
            source="rrf",
        )
    ]
    job = JobSpecification(
        title="Java Dev",
        min_experience_years=3.0,
        must_have_skills=["Java", "Kafka", "AWS"],
        strictness_level=StrictnessLevel.BALANCED,
    )

    with patch.object(graph_module, "hybrid_search", return_value=fake_chunks):
        result = graph_module.run_screening(
            candidate_id="u1",
            candidate_name="Rahul",
            job_spec=job,
            llm=fake_llm,
        )

    assert isinstance(result, ScreeningResult)
    assert result.candidate_name == "Rahul"
    assert result.overall_match_score == 73.34
    assert result.recommended_action == RecommendedAction.INVITE


def test_screening_endpoint_happy_path_and_validation():
    skills, exp, domain = _sample_evaluations()
    job = JobSpecification(
        title="Java Dev",
        min_experience_years=3.0,
        must_have_skills=["Java", "Kafka", "AWS"],
    )
    expected_result = compute_screening_result("cand_1", job, skills, exp, domain, "Rahul")

    with TestClient(app) as client:
        # 1. Non-PDF rejected with 400
        bad_file = client.post(
            "/api/v1/screening/evaluate",
            files={"resume": ("notes.txt", b"not a pdf", "text/plain")},
            data={"job_spec": job.model_dump_json()},
        )
        assert bad_file.status_code == 400
        assert bad_file.json()["error"]["code"] == "RESUME_PARSING_FAILED"

        # 2. Malformed JSON rejected with 422
        bad_json = client.post(
            "/api/v1/screening/evaluate",
            files={"resume": ("resume.pdf", b"%PDF-1.4 dummy", "application/pdf")},
            data={"job_spec": "{bad json"},
        )
        assert bad_json.status_code == 422
        assert bad_json.json()["error"]["code"] == "INVALID_JOB_SPECIFICATION"

        # 3. Happy path (mock ingestion, callbacks, and LangGraph execution)
        with (
            patch("app.routers.screening.ingest_resume_pdf") as mock_ingest,
            patch("app.routers.screening.get_langfuse_callbacks", return_value=[]),
            patch("app.routers.screening.run_screening", return_value=expected_result) as mock_run,
        ):
            response = client.post(
                "/api/v1/screening/evaluate",
                files={"resume": ("resume.pdf", b"%PDF-1.4 dummy", "application/pdf")},
                data={
                    "job_spec": json.dumps(
                        {
                            "title": "Java Dev",
                            "min_experience_years": 3.0,
                            "must_have_skills": ["Java", "Kafka", "AWS"],
                        }
                    ),
                    "candidate_name": "Rahul",
                },
            )
        assert response.status_code == 200
        body = response.json()
        assert body["overall_match_score"] == 73.34
        assert body["recommended_action"] == "invite"
        assert body["missing_critical_skills"] == ["AWS"]
        mock_ingest.assert_called_once()
        mock_run.assert_called_once()

