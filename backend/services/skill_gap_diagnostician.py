from typing import Literal

from pydantic import BaseModel, Field

from backend.services.answer_evaluator import AnswerEvaluation

SkillGapStatus = Literal["needs_improvement", "developing", "strong"]


class SkillGapDiagnosis(BaseModel):
    competency: str
    average_score: float = Field(ge=0, le=5)
    status: SkillGapStatus
    low_scoring_dimensions: dict[str, int]
    rationale: str


def classify_competency_score(average_score: float) -> SkillGapStatus:
    if average_score < 3:
        return "needs_improvement"
    if average_score < 4:
        return "developing"
    return "strong"


def diagnose_skill_gap(
    competency: str,
    evaluation: AnswerEvaluation,
) -> SkillGapDiagnosis:
    scores = {
        "correctness": evaluation.correctness_score,
        "completeness": evaluation.completeness_score,
        "relevance": evaluation.relevance_score,
        "clarity": evaluation.clarity_score,
        "technical terminology": evaluation.technical_terminology_score,
    }
    average_score = round(sum(scores.values()) / len(scores), 2)
    low_scoring_dimensions = {
        dimension: score for dimension, score in scores.items() if score < 3
    }

    status = classify_competency_score(average_score)
    if status == "needs_improvement":
        level_reason = "the mean is below 3/5"
    elif status == "developing":
        level_reason = "the mean is from 3/5 up to, but not including, 4/5"
    else:
        level_reason = "the mean is at least 4/5"

    if low_scoring_dimensions:
        evidence = ", ".join(
            f"{dimension}={score}/5"
            for dimension, score in low_scoring_dimensions.items()
        )
        dimension_reason = f" Dimensions below 3/5: {evidence}."
    else:
        dimension_reason = " No individual dimension is below 3/5."

    rationale = (
        f"{competency} has a mean rubric score of {average_score:.2f}/5; "
        f"status is {status} because {level_reason}.{dimension_reason}"
    )
    return SkillGapDiagnosis(
        competency=competency,
        average_score=average_score,
        status=status,
        low_scoring_dimensions=low_scoring_dimensions,
        rationale=rationale,
    )
