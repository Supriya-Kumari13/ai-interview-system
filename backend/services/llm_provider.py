import json
import os
from dataclasses import dataclass
from time import perf_counter

from dotenv import load_dotenv
from google import genai
from google.genai.errors import APIError
from google.genai._interactions_errors import APIError as InteractionsAPIError
from openai import OpenAI, OpenAIError
from sqlalchemy.orm import Session

from backend.models.interview import LLMCallLog

load_dotenv()


@dataclass(frozen=True)
class LLMResponse:
    output_text: str
    provider: str
    model: str
    latency_ms: int
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None


class LLMConfigurationError(RuntimeError):
    pass


class LLMProviderError(RuntimeError):
    pass


def _token_count(usage: object | None, *names: str) -> int | None:
    for name in names:
        value = getattr(usage, name, None)
        if isinstance(value, int):
            return value
    return None


def _provider_config() -> tuple[str, str, str]:
    provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
    configuration = {
        "gemini": (
            os.getenv("GEMINI_API_KEY"),
            os.getenv("GEMINI_MODEL", "gemini-4-hydrogen"),
        ),
        "groq": (
            os.getenv("GROQ_API_KEY"),
            os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        ),
        "openrouter": (
            os.getenv("OPENROUTER_API_KEY"),
            os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini"),
        ),
    }
    if provider not in configuration:
        raise LLMConfigurationError(
            "LLM_PROVIDER must be one of: gemini, groq, or openrouter."
        )

    api_key, model = configuration[provider]
    if not api_key:
        raise LLMConfigurationError(
            f"{provider.upper()}_API_KEY is missing. Add it to the local .env file."
        )
    return provider, api_key, model


def generate_structured_response(
    prompt: str,
    response_schema: dict,
    purpose: str,
    db: Session,
) -> LLMResponse:
    provider, api_key, model = _provider_config()
    started_at = perf_counter()
    status = "provider_error"
    error_message = None
    output_text = None
    prompt_tokens = None
    completion_tokens = None
    total_tokens = None

    try:
        if provider == "gemini":
            client = genai.Client(api_key=api_key)
            response = client.interactions.create(
                model=model,
                input=prompt,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": response_schema,
                },
                store=False,
            )
            output_text = response.output_text
            usage = response.usage
            prompt_tokens = _token_count(usage, "total_input_tokens")
            completion_tokens = _token_count(usage, "total_output_tokens")
            total_tokens = _token_count(usage, "total_tokens")
        else:
            base_url = (
                "https://api.groq.com/openai/v1"
                if provider == "groq"
                else "https://openrouter.ai/api/v1"
            )
            client = OpenAI(api_key=api_key, base_url=base_url)
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Return a valid JSON object matching this schema: "
                            f"{json.dumps(response_schema)}"
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
            )
            choice = response.choices[0] if response.choices else None
            output_text = choice.message.content if choice else None
            usage = response.usage
            prompt_tokens = _token_count(usage, "prompt_tokens")
            completion_tokens = _token_count(usage, "completion_tokens")
            total_tokens = _token_count(usage, "total_tokens")

        if not isinstance(output_text, str) or not output_text.strip():
            error_message = "Provider returned an empty response."
            raise LLMProviderError(
                "The selected LLM provider returned an empty response."
            )
        status = "success"
        return LLMResponse(
            output_text=output_text,
            provider=provider,
            model=model,
            latency_ms=round((perf_counter() - started_at) * 1000),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )
    except (APIError, InteractionsAPIError, OpenAIError) as exc:
        error_message = f"Provider request failed ({type(exc).__name__})."
        raise LLMProviderError(
            "The selected LLM provider could not complete the request. Check "
            "the configured key, model, and provider quota."
        ) from exc
    finally:
        db.add(
            LLMCallLog(
                provider=provider,
                model=model,
                purpose=purpose,
                latency_ms=round((perf_counter() - started_at) * 1000),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                status=status,
                error_message=error_message,
            )
        )
        db.commit()
