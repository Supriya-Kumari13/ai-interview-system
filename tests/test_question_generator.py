import json
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.models.questions import Base
from backend.services.llm_provider import LLMResponse
from backend.services.question_generator import (
    QuestionGenerationError,
    generate_questions,
)


class QuestionGeneratorTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.db = Session(self.engine)
        self.profile = {
            "role": "Backend developer",
            "skills": ["Python", "SQL"],
            "experience_years": 2.5,
            "experience_summary": "Built REST APIs and data pipelines.",
            "question_count": 2,
            "db": self.db,
        }

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    @patch("backend.services.question_generator.generate_structured_response")
    def test_generates_questions_for_candidate_profile(self, generate_response):
        generate_response.return_value = LLMResponse(
            output_text=json.dumps(
                {
                    "questions": [
                        {
                            "question": "How do Python decorators work?",
                            "skill": "python",
                            "difficulty": "Medium",
                            "competency": "Python language features",
                            "reference_answer": "Decorators wrap callables to add behavior.",
                        },
                        {
                            "question": "How would you index a frequently queried column?",
                            "skill": "SQL",
                            "difficulty": "Medium",
                            "competency": "Database performance",
                            "reference_answer": "An index can speed up reads with storage and write costs.",
                        },
                    ]
                }
            ),
            provider="gemini",
            model="test-model",
            latency_ms=10,
            prompt_tokens=15,
            completion_tokens=20,
            total_tokens=35,
        )

        questions = generate_questions(**self.profile)

        self.assertEqual(len(questions), 2)
        self.assertEqual([question.skill for question in questions], ["Python", "SQL"])
        self.assertEqual(questions[0].difficulty, "Medium")
        call = generate_response.call_args.kwargs
        self.assertEqual(call["purpose"], "question_generation")
        self.assertIn("Backend developer", call["prompt"])
        self.assertIn("2.5", call["prompt"])
        self.assertIn("REST APIs and data pipelines", call["prompt"])

    @patch("backend.services.question_generator.generate_structured_response")
    def test_rejects_unrequested_skill(self, generate_response):
        generate_response.return_value = LLMResponse(
            output_text=json.dumps(
                {
                    "questions": [
                        {
                            "question": "How do indexes improve database queries?",
                            "skill": "Java",
                            "difficulty": "Medium",
                            "competency": "Database performance",
                            "reference_answer": "Indexes speed up lookup operations.",
                        },
                        {
                            "question": "How do Python generators work?",
                            "skill": "Python",
                            "difficulty": "Medium",
                            "competency": "Python language features",
                            "reference_answer": "Generators yield values lazily.",
                        },
                    ]
                }
            ),
            provider="gemini",
            model="test-model",
            latency_ms=10,
            prompt_tokens=None,
            completion_tokens=None,
            total_tokens=None,
        )

        with self.assertRaises(QuestionGenerationError):
            generate_questions(**self.profile)

    @patch("backend.services.question_generator.generate_structured_response")
    def test_rejects_response_with_wrong_count(self, generate_response):
        generate_response.return_value = LLMResponse(
            output_text=json.dumps(
                {
                    "questions": [
                        {
                            "question": "How do Python generators work?",
                            "skill": "Python",
                            "difficulty": "Medium",
                            "competency": "Python language features",
                            "reference_answer": "Generators yield values lazily.",
                        }
                    ]
                }
            ),
            provider="gemini",
            model="test-model",
            latency_ms=10,
            prompt_tokens=None,
            completion_tokens=None,
            total_tokens=None,
        )

        with self.assertRaises(QuestionGenerationError):
            generate_questions(**self.profile)

    @patch("backend.services.question_generator.generate_structured_response")
    def test_rejects_malformed_structured_output(self, generate_response):
        generate_response.return_value = LLMResponse(
            output_text='{"questions": [{"question": "Missing required fields"}]}',
            provider="gemini",
            model="test-model",
            latency_ms=10,
            prompt_tokens=None,
            completion_tokens=None,
            total_tokens=None,
        )

        with self.assertRaises(QuestionGenerationError):
            generate_questions(**self.profile)


if __name__ == "__main__":
    unittest.main()
