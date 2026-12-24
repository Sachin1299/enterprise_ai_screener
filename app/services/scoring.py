from typing import List, Optional, Tuple

from app.core.logger import get_logger
from app.models.candidate import (
    PageCitation,
    RecommendedAction,
    ScoreBreakdown,
    ScreeningResult,
    SkillMatch,
    SkillMatchStatus,
)
from app.models.job_spec import JobSpecification, StrictnessLevel
from app.services.llm.evaluator import (
    DomainEvaluation,
    ExperienceEvaluation,
    SkillsEvaluation,
)

logger = get_logger("app.services.scoring")

STATUS_TO_FACTOR = {
    SkillMatchStatus.FOUND: 1.0,
    SkillMatchStatus.PARTIAL: 0.5,
    SkillMatchStatus.MISSING: 0.0,
}

# Thresholds (0-100 composite score)
BALANCED_INVITE_THRESHOLD = 70.0
BALANCED_REVIEW_THRESHOLD = 50.0
LENIENT_INVITE_THRESHOLD = 55.0
LENIENT_REVIEW_THRESHOLD = 35.0


def calculate_skills_score(
    skill_matches: List[SkillMatch],
    job_spec: JobSpecification,
) -> Tuple[float, List[str]]:
    """
    Computes a deterministic 0-100 skills score and lists any missing must-have skills.
    Maps: FOUND = 1.0, PARTIAL = 0.5, MISSING = 0.0.
    """
    if not skill_matches:
        has_requirements = bool(job_spec.must_have_skills or job_spec.good_to_have_skills)
        return (0.0 if has_requirements else 100.0), list(job_spec.must_have_skills)

    total = sum(STATUS_TO_FACTOR.get(match.status, 0.0) for match in skill_matches)
    skills_score = round((total / len(skill_matches)) * 100.0, 2)

    status_by_skill = {match.skill_name.strip().lower(): match.status for match in skill_matches}
    missing_critical = [
        skill
        for skill in job_spec.must_have_skills
        if status_by_skill.get(skill.strip().lower(), SkillMatchStatus.MISSING)
        == SkillMatchStatus.MISSING
    ]

    return skills_score, missing_critical


def calculate_experience_score(
    total_years: Optional[float],
    min_required_years: float,
) -> Tuple[float, bool]:
    """
    Computes a deterministic 0-100 experience score and whether min YOE is satisfied.
    """
    if min_required_years <= 0:
        return 100.0, True

    if total_years is None:
        return 0.0, False

    if total_years >= min_required_years:
        return 100.0, True

    proportional = round((total_years / min_required_years) * 100.0, 2)
    return min(proportional, 99.99), False


def calculate_domain_score(domain_eval: DomainEvaluation) -> float:
    """
    Maps domain/education/certification fit status to a 0-100 score.
    """
    return round(STATUS_TO_FACTOR.get(domain_eval.status, 0.0) * 100.0, 2)


def decide_action(
    overall_score: float,
    experience_match: bool,
    missing_critical: List[str],
    strictness: StrictnessLevel,
) -> Tuple[RecommendedAction, str]:
    """
    Deterministic policy engine mapping score + hard constraints + strictness -> verdict.
    """
    if strictness == StrictnessLevel.STRICT:
        if missing_critical:
            return (
                RecommendedAction.REJECT,
                f"STRICT mode: missing required skills ({', '.join(missing_critical)}).",
            )
        if not experience_match:
            return (
                RecommendedAction.REJECT,
                "STRICT mode: candidate does not meet minimum required years of experience.",
            )
        if overall_score >= BALANCED_INVITE_THRESHOLD:
            return (
                RecommendedAction.INVITE,
                f"STRICT mode: all mandatory criteria met with score {overall_score:.1f}/100.",
            )
        return (
            RecommendedAction.REJECT,
            f"STRICT mode: score {overall_score:.1f}/100 below {BALANCED_INVITE_THRESHOLD} threshold.",
        )

    if strictness == StrictnessLevel.LENIENT:
        if overall_score >= LENIENT_INVITE_THRESHOLD:
            return (
                RecommendedAction.INVITE,
                f"LENIENT mode: score {overall_score:.1f}/100 meets {LENIENT_INVITE_THRESHOLD} threshold.",
            )
        if overall_score >= LENIENT_REVIEW_THRESHOLD:
            return (
                RecommendedAction.MANUAL_REVIEW,
                f"LENIENT mode: borderline score {overall_score:.1f}/100 flagged for recruiter review.",
            )
        return (
            RecommendedAction.REJECT,
            f"LENIENT mode: score {overall_score:.1f}/100 below {LENIENT_REVIEW_THRESHOLD} threshold.",
        )

    # Default: BALANCED
    if overall_score >= BALANCED_INVITE_THRESHOLD:
        return (
            RecommendedAction.INVITE,
            f"BALANCED mode: score {overall_score:.1f}/100 meets {BALANCED_INVITE_THRESHOLD} threshold.",
        )
    if overall_score >= BALANCED_REVIEW_THRESHOLD:
        return (
            RecommendedAction.MANUAL_REVIEW,
            f"BALANCED mode: borderline score {overall_score:.1f}/100 flagged for recruiter review.",
        )
    return (
        RecommendedAction.REJECT,
        f"BALANCED mode: score {overall_score:.1f}/100 below {BALANCED_REVIEW_THRESHOLD} threshold.",
    )


def _normalize_quote(text: str) -> str:
    """Collapses whitespace and lowercases text for duplicate/substring citation checks."""
    return " ".join(text.lower().split())


def _collect_unique_citations(
    skills_eval: SkillsEvaluation,
    exp_eval: ExperienceEvaluation,
    domain_eval: DomainEvaluation,
) -> List[PageCitation]:
    """
    Deduplicates exact AND overlapping substring citations on the same page.
    Example: if both 'Apache Kafka' and 'Languages & Backend: ..., Apache Kafka'
    appear on Page 1, only the longer quote is kept in `citations_summary`.
    """
    all_citations: List[PageCitation] = []
    for match in skills_eval.skill_matches:
        all_citations.extend(match.citations)
    all_citations.extend(exp_eval.citations)
    all_citations.extend(domain_eval.citations)

    # Sort longest quotes first per page so shorter substrings get absorbed cleanly.
    sorted_citations = sorted(
        all_citations,
        key=lambda c: len(_normalize_quote(c.exact_quote)),
        reverse=True,
    )

    kept_normalized_by_page: dict[int, List[str]] = {}
    kept: List[PageCitation] = []

    for citation in sorted_citations:
        norm = _normalize_quote(citation.exact_quote)
        if not norm:
            continue
        existing_on_page = kept_normalized_by_page.setdefault(citation.page_number, [])
        if any(norm in prev for prev in existing_on_page):
            continue
        existing_on_page.append(norm)
        kept.append(citation)

    # Present final audit list sorted by page number for easy reading.
    kept.sort(key=lambda c: c.page_number)
    return kept


def compute_screening_result(
    candidate_id: str,
    job_spec: JobSpecification,
    skills_eval: SkillsEvaluation,
    exp_eval: ExperienceEvaluation,
    domain_eval: DomainEvaluation,
    candidate_name: Optional[str] = None,
) -> ScreeningResult:
    """
    Combines LLM-extracted evidence with deterministic weighted math to produce
    an audit-ready ScreeningResult (0 LLM calls, 100% repeatable).
    """
    skills_score, missing_critical = calculate_skills_score(skills_eval.skill_matches, job_spec)
    exp_score, experience_match = calculate_experience_score(
        exp_eval.total_experience_years, job_spec.min_experience_years
    )
    domain_score = calculate_domain_score(domain_eval)

    weights = job_spec.scoring_weights
    overall_score = round(
        (skills_score * weights.skills)
        + (exp_score * weights.experience)
        + (domain_score * weights.domain_education),
        2,
    )

    action, justification = decide_action(
        overall_score=overall_score,
        experience_match=experience_match,
        missing_critical=missing_critical,
        strictness=job_spec.strictness_level,
    )

    logger.info(
        f"Computed screening result for '{candidate_id}': {action.value} ({overall_score}/100)",
        extra={
            "candidate_id": candidate_id,
            "skills_score": skills_score,
            "experience_score": exp_score,
            "domain_score": domain_score,
            "overall_match_score": overall_score,
            "action": action.value,
        },
    )

    return ScreeningResult(
        candidate_id=candidate_id,
        candidate_name=candidate_name,
        job_id=job_spec.id,
        job_title=job_spec.title,
        overall_match_score=overall_score,
        score_breakdown=ScoreBreakdown(
            skills_score=skills_score,
            experience_score=exp_score,
            domain_score=domain_score,
        ),
        detected_experience_years=exp_eval.total_experience_years,
        experience_match=experience_match,
        skill_matches=skills_eval.skill_matches,
        missing_critical_skills=missing_critical,
        strengths=domain_eval.strengths,
        concerns=domain_eval.concerns,
        recommended_action=action,
        action_justification=justification,
        citations_summary=_collect_unique_citations(skills_eval, exp_eval, domain_eval),
    )

