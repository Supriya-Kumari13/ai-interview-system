import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.models.interview import Answer, AnswerAssessment, InterviewSession
from backend.models.questions import Base, Question
from backend.services.answer_evaluator import AnswerEvaluation
from backend.services.dashboard_summary import build_dashboard_summary


def evaluation_data(scores: tuple[int, int, int, int, int]) -> dict:
    return AnswerEvaluation(
        correctness_score=scores[0],
        completeness_score=scores[1],
        relevance_score=scores[2],
        clarity_score=scores[3],
        technical_terminology_score=scores[4],
        feedback="Feedback",
        strengths=[],
        improvements=[],
    ).as_result()


class DashboardSummaryTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.db = Session(self.engine)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_summarizes_interviews_scores_and_legacy_gap_diagnoses(self):
        first_interview = InterviewSession(role="Backend", skill="Python")
        second_interview = InterviewSession(role="Backend", skill="SQL")
        self.db.add_all([first_interview, second_interview])
        self.db.flush()

        api_question = Question(
            question="Design a paginated API.",
            skill="Python",
            difficulty="Medium",
            competency="API Design",
            role="Backend",
            reference_answer="Use stable cursors and bounded page sizes.",
        )
        sql_question = Question(
            question="How would you optimize a query?",
            skill="SQL",
            difficulty="Medium",
            competency="SQL optimization",
            role="Backend",
            reference_answer="Inspect the plan and use suitable indexes.",
        )
        unanswered_question = Question(
            question="What is a transaction?",
            skill="SQL",
            difficulty="Easy",
            competency="Database basics",
            role="Backend",
            reference_answer="A unit of work with atomicity guarantees.",
        )
        self.db.add_all([api_question, sql_question, unanswered_question])
        self.db.flush()

        api_answer = Answer(
            interview_id=first_interview.id,
            question_id=api_question.id,
            answer_text="Use cursor pagination.",
        )
        sql_answer = Answer(
            interview_id=second_interview.id,
            question_id=sql_question.id,
            answer_text="Add an index.",
        )
        unanswered = Answer(
            interview_id=second_interview.id,
            question_id=unanswered_question.id,
            answer_text="A transaction groups operations.",
        )
        self.db.add_all([api_answer, sql_answer, unanswered])
        self.db.flush()
        self.db.add_all(
            [
                AnswerAssessment(
                    answer_id=api_answer.id,
                    evaluation=evaluation_data((4, 2, 5, 5, 4)),
                ),
                AnswerAssessment(
                    answer_id=sql_answer.id,
                    evaluation=evaluation_data((2, 2, 2, 2, 2)),
                ),
            ]
        )
        self.db.commit()

        summary = build_dashboard_summary(self.db)

        self.assertEqual(summary.total_interviews, 2)
        self.assertEqual(summary.total_answers, 3)
        self.assertEqual(summary.evaluated_answers, 2)
        self.assertEqual(summary.average_overall_score, 60.0)
        self.assertEqual(summary.needs_improvement_count, 1)
        self.assertEqual(
            [item.competency for item in summary.competencies],
            ["SQL optimization", "API Design"],
        )
        self.assertEqual(
            summary.recent_evaluations[0].low_scoring_dimensions,
            {
                "correctness": 2,
                "completeness": 2,
                "relevance": 2,
                "clarity": 2,
                "technical terminology": 2,
            },
        )

    def test_returns_empty_dashboard_metrics_without_history(self):
        summary = build_dashboard_summary(self.db)

        self.assertEqual(summary.total_interviews, 0)
        self.assertEqual(summary.total_answers, 0)
        self.assertEqual(summary.evaluated_answers, 0)
        self.assertIsNone(summary.average_overall_score)
        self.assertEqual(summary.competencies, [])
        self.assertEqual(summary.recent_evaluations, [])


if __name__ == "__main__":
    unittest.main()
