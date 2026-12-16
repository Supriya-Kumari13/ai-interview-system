import unittest

from backend.services.answer_evaluator import AnswerEvaluation
from backend.services.skill_gap_diagnostician import diagnose_skill_gap


def evaluation_with_scores(scores: tuple[int, int, int, int, int]) -> AnswerEvaluation:
    return AnswerEvaluation(
        correctness_score=scores[0],
        completeness_score=scores[1],
        relevance_score=scores[2],
        clarity_score=scores[3],
        technical_terminology_score=scores[4],
        feedback="Feedback",
        strengths=[],
        improvements=[],
    )


class SkillGapDiagnosticianTests(unittest.TestCase):
    def test_reports_low_dimensions_as_explainable_gap_evidence(self):
        diagnosis = diagnose_skill_gap(
            "Python fundamentals",
            evaluation_with_scores((2, 3, 4, 2, 1)),
        )

        self.assertEqual(diagnosis.average_score, 2.4)
        self.assertEqual(diagnosis.status, "needs_improvement")
        self.assertEqual(
            diagnosis.low_scoring_dimensions,
            {
                "correctness": 2,
                "clarity": 2,
                "technical terminology": 1,
            },
        )
        self.assertIn("below 3/5", diagnosis.rationale)
        self.assertIn("correctness=2/5", diagnosis.rationale)

    def test_classifies_developing_and_strong_boundary_scores(self):
        developing = diagnose_skill_gap(
            "SQL joins",
            evaluation_with_scores((3, 3, 3, 3, 3)),
        )
        strong = diagnose_skill_gap(
            "SQL joins",
            evaluation_with_scores((4, 4, 4, 4, 4)),
        )

        self.assertEqual(developing.status, "developing")
        self.assertEqual(developing.average_score, 3.0)
        self.assertEqual(strong.status, "strong")
        self.assertEqual(strong.average_score, 4.0)


if __name__ == "__main__":
    unittest.main()
