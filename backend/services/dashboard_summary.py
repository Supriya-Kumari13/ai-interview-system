from collections import defaultdict

from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.models.interview import Answer, AnswerAssessment, InterviewSession
from backend.models.questions import Question
from backend.services.answer_evaluator import AnswerEvaluation
from backend.services.skill_gap_diagnostician import (
    SkillGapStatus,
    classify_competency_score,
    diagnose_skill_gap,
)


class CompetencySummary(BaseModel):
    competency: str
    average_score: float
    status: SkillGapStatus
    evaluation_count: int


class RecentEvaluationSummary(BaseModel):
    answer_id: int
    question: str
    competency: str
    overall_score: int
    status: SkillGapStatus
    low_scoring_dimensions: dict[str, int]


class DashboardSummary(BaseModel):
    total_interviews: int
    total_answers: int
    evaluated_answers: int
    average_overall_score: float | None
    needs_improvement_count: int
    competencies: list[CompetencySummary]
    recent_evaluations: list[RecentEvaluationSummary]


def build_dashboard_summary(db: Session) -> DashboardSummary:
    total_interviews = db.query(InterviewSession).count()
    total_answers = db.query(Answer).count()
    assessment_rows = (
        db.query(AnswerAssessment, Answer, Question)
        .join(Answer, Answer.id == AnswerAssessment.answer_id)
        .join(Question, Question.id == Answer.question_id)
        .order_by(Answer.id.desc())
        .all()
    )

    scores_by_competency: dict[str, list[float]] = defaultdict(list)
    names_by_competency: dict[str, str] = {}
    overall_scores: list[int] = []
    recent_evaluations: list[RecentEvaluationSummary] = []
    needs_improvement_count = 0

    for assessment, answer, question in assessment_rows:
        evaluation = AnswerEvaluation.model_validate(assessment.evaluation)
        competency = (
            question.competency or question.skill or "Unspecified competency"
        )
        diagnosis = diagnose_skill_gap(competency, evaluation)
        competency_key = competency.casefold()
        names_by_competency.setdefault(competency_key, competency)
        scores_by_competency[competency_key].append(diagnosis.average_score)
        overall_score = evaluation.as_result()["overall_score"]
        overall_scores.append(overall_score)
        if diagnosis.status == "needs_improvement":
            needs_improvement_count += 1

        if len(recent_evaluations) < 10:
            recent_evaluations.append(
                RecentEvaluationSummary(
                    answer_id=answer.id,
                    question=question.question or "",
                    competency=competency,
                    overall_score=overall_score,
                    status=diagnosis.status,
                    low_scoring_dimensions=diagnosis.low_scoring_dimensions,
                )
            )

    competencies = []
    for competency_key, competency_scores in scores_by_competency.items():
        average_score = round(
            sum(competency_scores) / len(competency_scores),
            2,
        )
        competencies.append(
            CompetencySummary(
                competency=names_by_competency[competency_key],
                average_score=average_score,
                status=classify_competency_score(average_score),
                evaluation_count=len(competency_scores),
            )
        )
    competencies.sort(key=lambda item: (item.average_score, item.competency.casefold()))

    average_overall_score = (
        round(sum(overall_scores) / len(overall_scores), 1)
        if overall_scores
        else None
    )
    return DashboardSummary(
        total_interviews=total_interviews,
        total_answers=total_answers,
        evaluated_answers=len(assessment_rows),
        average_overall_score=average_overall_score,
        needs_improvement_count=needs_improvement_count,
        competencies=competencies,
        recent_evaluations=recent_evaluations,
    )
