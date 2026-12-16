import json
import os
import unittest
from unittest.mock import Mock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from google.genai._interactions_errors import InternalServerError
from pydantic import ValidationError

from backend.models.interview import LLMCallLog
from backend.models.questions import Base
from backend.services.answer_evaluator import (
    AnswerEvaluation,
    EvaluationConfigurationError,
    EvaluationProviderError,
    evaluate_answer,
)


class AnswerEvaluationTests(unittest.TestCase):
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

    @patch.dict(
        os.environ,
        {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "test-key"},
        clear=True,
    )
    @patch("backend.services.llm_provider.genai.Client")
    def test_evaluate_answer_returns_structured_scores(self, client_factory):
        interaction = Mock()
        interaction.output_text = json.dumps(
            {
                "correctness_score": 5,
                "completeness_score": 4,
                "relevance_score": 4,
                "clarity_score": 3,
                "technical_terminology_score": 4,
                "feedback": "Good explanation.",
                "strengths": ["Correct distinction"],
                "improvements": ["Add an example"],
            }
        )
        interaction.usage = Mock(
            total_input_tokens=20,
            total_output_tokens=10,
            total_tokens=30,
        )
        client_factory.return_value.interactions.create.return_value = interaction

        result = evaluate_answer(
            question="What is a Python list?",
            competency="Python basics",
            reference_answer="A list is mutable.",
            candidate_answer="A list can be changed.",
            db=self.db,
        )

        self.assertEqual(result.correctness_score, 5)
        self.assertEqual(result.as_result()["overall_score"], 80)
        client_factory.return_value.interactions.create.assert_called_once()
        self.assertFalse(
            client_factory.return_value.interactions.create.call_args.kwargs["store"]
        )
        log = self.db.query(LLMCallLog).one()
        self.assertEqual(log.provider, "gemini")
        self.assertEqual(log.purpose, "answer_evaluation")
        self.assertEqual(log.prompt_tokens, 20)
        self.assertEqual(log.completion_tokens, 10)
        self.assertEqual(log.total_tokens, 30)
        self.assertEqual(log.status, "success")

    @patch.dict(os.environ, {}, clear=True)
    def test_missing_api_key_is_reported(self):
        with self.assertRaises(EvaluationConfigurationError):
            evaluate_answer("Question", None, None, "Answer", db=self.db)

    @patch.dict(
        os.environ,
        {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "test-key"},
        clear=True,
    )
    @patch("backend.services.llm_provider.genai.Client")
    def test_interactions_api_errors_are_reported_as_provider_errors(
        self, client_factory
    ):
        response = Mock(status_code=503, request=Mock())
        error = InternalServerError(
            "Gemini is temporarily unavailable.",
            response=response,
            body={"error": {"code": "service_unavailable"}},
        )
        client_factory.return_value.interactions.create.side_effect = error

        with self.assertRaises(EvaluationProviderError):
            evaluate_answer("Question", None, None, "Answer", db=self.db)

        log = self.db.query(LLMCallLog).one()
        self.assertEqual(log.status, "provider_error")
        self.assertIn("InternalServerError", log.error_message)

    def test_openai_compatible_providers_use_configured_keys_and_models(self):
        evaluation = {
            "correctness_score": 5,
            "completeness_score": 4,
            "relevance_score": 4,
            "clarity_score": 3,
            "technical_terminology_score": 4,
            "feedback": "Good explanation.",
            "strengths": ["Correct distinction"],
            "improvements": ["Add an example"],
        }
        cases = (
            ("groq", "GROQ_API_KEY", "GROQ_MODEL", "https://api.groq.com/openai/v1"),
            (
                "openrouter",
                "OPENROUTER_API_KEY",
                "OPENROUTER_MODEL",
                "https://openrouter.ai/api/v1",
            ),
        )

        for provider, key_name, model_name, base_url in cases:
            with self.subTest(provider=provider):
                environment = {
                    "LLM_PROVIDER": provider,
                    key_name: "test-key",
                    model_name: "test-model",
                }
                with patch.dict(os.environ, environment, clear=True), patch(
                    "backend.services.llm_provider.OpenAI"
                ) as client_factory:
                    completion = Mock()
                    completion.choices = [
                        Mock(message=Mock(content=json.dumps(evaluation)))
                    ]
                    completion.usage = Mock(
                        prompt_tokens=12,
                        completion_tokens=8,
                        total_tokens=20,
                    )
                    client_factory.return_value.chat.completions.create.return_value = (
                        completion
                    )

                    result = evaluate_answer(
                        "Question",
                        "Competency",
                        "Reference",
                        "Answer",
                        db=self.db,
                    )

                self.assertEqual(result.correctness_score, 5)
                self.assertEqual(
                    client_factory.call_args.kwargs["base_url"],
                    base_url,
                )
                self.assertEqual(
                    client_factory.return_value.chat.completions.create.call_args.kwargs[
                        "model"
                    ],
                    "test-model",
                )
                request = client_factory.return_value.chat.completions.create.call_args
                self.assertEqual(
                    request.kwargs["response_format"],
                    {"type": "json_object"},
                )
                self.assertIn("correctness_score", request.kwargs["messages"][0]["content"])

        logs = self.db.query(LLMCallLog).order_by(LLMCallLog.id).all()
        self.assertEqual([log.provider for log in logs], ["groq", "openrouter"])
        self.assertEqual([log.status for log in logs], ["success", "success"])
        self.assertEqual(logs[0].total_tokens, 20)

    @patch.dict(
        os.environ,
        {"LLM_PROVIDER": "groq", "GROQ_API_KEY": "test-key"},
        clear=True,
    )
    @patch("backend.services.llm_provider.OpenAI")
    def test_empty_provider_response_is_logged_as_failure(self, client_factory):
        completion = Mock()
        completion.choices = [Mock(message=Mock(content=""))]
        completion.usage = None
        client_factory.return_value.chat.completions.create.return_value = completion

        with self.assertRaises(EvaluationProviderError):
            evaluate_answer("Question", None, None, "Answer", db=self.db)

        log = self.db.query(LLMCallLog).one()
        self.assertEqual(log.provider, "groq")
        self.assertEqual(log.status, "provider_error")
        self.assertIsNone(log.total_tokens)

    def test_scores_outside_rubric_are_rejected(self):
        with self.assertRaises(ValidationError):
            AnswerEvaluation(
                correctness_score=6,
                completeness_score=3,
                relevance_score=3,
                clarity_score=3,
                technical_terminology_score=3,
                feedback="Feedback",
                strengths=[],
                improvements=[],
            )


if __name__ == "__main__":
    unittest.main()
