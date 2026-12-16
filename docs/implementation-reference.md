# Implementation Reference (Hinglish)

This document records the backend features implemented so far and the steps to try them. It is a reference for the current prototype, not a description of unfinished features.

## Current user flow

The backend supports this sequence:

1. Generate interview questions from a role, skills, and experience profile, or add questions manually.
2. Start an interview session by role and skill.
3. Fetch a question matching that role and skill.
4. Save the candidate's answer.
5. Ask the configured LLM provider to evaluate the saved answer and store the evaluation.

## Files and responsibilities

- [`backend/main.py`](../backend/main.py) — FastAPI request schemas and API endpoints.
- [`backend/models/questions.py`](../backend/models/questions.py) — shared SQLAlchemy `Base` and `Question` model.
- [`backend/models/interview.py`](../backend/models/interview.py) — interview sessions, answers, and saved assessments.
- [`backend/services/answer_evaluator.py`](../backend/services/answer_evaluator.py) — evaluation rubric and structured evaluation validation.
- [`backend/services/skill_gap_diagnostician.py`](../backend/services/skill_gap_diagnostician.py) — explainable competency diagnosis from rubric scores.
- [`backend/services/question_generator.py`](../backend/services/question_generator.py) — validates structured generated questions against the requested profile.
- [`backend/services/llm_provider.py`](../backend/services/llm_provider.py) — configurable Gemini, Groq, and OpenRouter requests with call telemetry.
- [`backend/services/dashboard_summary.py`](../backend/services/dashboard_summary.py) — aggregates existing interview and evaluation data for the dashboard.
- [`backend/static/dashboard.html`](../backend/static/dashboard.html) — responsive dashboard page served by FastAPI.
- [`database/database.py`](../database/database.py) — SQLite engine and database-session dependency.
- [`requirements.txt`](../requirements.txt) — Python dependencies, including the Gemini and OpenAI-compatible SDKs.
- [`.env.example`](../.env.example) — template for local LLM provider configuration. Copy this to `.env` and add keys locally.
- [`tests/test_answer_evaluator.py`](../tests/test_answer_evaluator.py) and [`tests/test_question_generator.py`](../tests/test_question_generator.py) — mocked provider, evaluation, and question-generation tests.
- [`tests/test_skill_gap_diagnostician.py`](../tests/test_skill_gap_diagnostician.py) — competency thresholds and evidence checks.
- [`tests/test_dashboard_summary.py`](../tests/test_dashboard_summary.py) — dashboard aggregation, empty state, and legacy assessment coverage.

## Database tables

### `questions`

Stores:

- `question`
- `skill`
- `difficulty` (`Easy`, `Medium`, or `Hard`)
- `competency`
- `role`
- `reference_answer`

Older question rows can have `NULL` for `competency`, `role`, and `reference_answer`; API responses allow this for compatibility.

### `interview_sessions`

Stores an automatically generated interview ID, selected `role`, and `skill`.

### `answers`

Stores the answer text and links it to an interview session and question.

### `answer_assessments`

Stores one LLM evaluation per answer as JSON. Re-evaluating an answer updates its saved assessment.

### `llm_call_logs`

Stores one record per provider request, including provider, model, purpose, latency, token counts when reported by the provider, outcome, and a non-sensitive error summary. Token counts may be null when a provider does not return them.

## API reference and Swagger test flow

Open `http://127.0.0.1:8000/docs`. Use the IDs returned by the API; IDs may differ between databases.

### Dashboard — `GET /dashboard`

Open `http://127.0.0.1:8000/dashboard` to view interview and answer totals, average overall score, needs-improvement count, competency averages, and recent evaluations. The page loads its data from `GET /dashboard/data`. Recent records are ordered by answer ID because the current answer model does not store timestamps.

The summary derives gap status from the rubric scores, so older assessments without a saved `skill_gap` field still appear. The page is read-only and uses the existing SQLite records.

### Generate questions — `POST /questions/generate`

Send a role, one or more skills, years of experience, and an optional experience summary. `question_count` defaults to five and is limited to ten.

```json
{
  "role": "Backend developer",
  "skills": ["Python", "SQL"],
  "experience_years": 2.5,
  "experience_summary": "Built REST APIs and data pipelines.",
  "question_count": 5
}
```

Expected status: `201 Created`. The generated questions include skill, difficulty, competency, and a concise reference answer; they are saved in SQLite and can be retrieved through `GET /questions`. The provider request is logged with purpose `question_generation`.

### 1. Add a question — `POST /questions`

Example request:

```json
{
  "question": "What is polymorphism in Java?",
  "skill": "Java",
  "difficulty": "Easy",
  "competency": "Polymorphism",
  "role": "Java Interview",
  "reference_answer": "Polymorphism allows an object to take different forms, such as method overloading and overriding."
}
```

Expected status: `201 Created`.

`GET /questions` lists the saved questions. Swagger's `"string"` values in the schema are placeholders, not actual database values.

### 2. Start an interview — `POST /interviews`

```json
{
  "role": "Java Interview",
  "skill": "Java"
}
```

Expected status: `201 Created`. Save the returned `id`; the frontend should keep and reuse this ID automatically.

### 3. Fetch a matching question — `GET /interviews/{interview_id}/question`

Example: `GET /interviews/1/question`.

The endpoint finds the interview and returns the first question matching both its `role` and `skill`. The role and skill must match the question record. If the interview or matching question does not exist, the API returns `404`.

### 4. Save the candidate answer — `POST /answers`

Use the actual interview and question IDs from earlier responses:

```json
{
  "interview_id": 1,
  "question_id": 4,
  "answer_text": "One interface can have many implementations."
}
```

Expected status: `201 Created`. The response contains the new answer `id`. At this stage the answer is stored, but not evaluated.

### 5. Evaluate the saved answer — `POST /answers/{answer_id}/evaluate`

Example: `POST /answers/1/evaluate`.

No request body is needed. The endpoint loads the saved answer and its question, sends the question, competency, reference answer, and candidate answer to the provider selected by `LLM_PROVIDER`, then stores and returns the evaluation.

The response contains:

- Five rubric scores, each from `0` to `5`: correctness, completeness, relevance, clarity, and technical terminology.
- `overall_score` from `0` to `100`, calculated as the sum of the five scores multiplied by four.
- Written feedback, strengths, and suggested improvements.
- `skill_gap` identifies the question's competency, its mean rubric score, the dimensions below `3/5`, and the rationale for its status (`needs_improvement`, `developing`, or `strong`). Prototype thresholds: below `3/5` is `needs_improvement`, `3/5` to below `4/5` is `developing`, and `4/5` or above is `strong`.

## LLM provider setup and privacy

1. From the project root, copy `.env.example` to `.env`:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Set `LLM_PROVIDER` to `gemini`, `groq`, or `openrouter` and set that provider's API key (`GEMINI_API_KEY`, `GROQ_API_KEY`, or `OPENROUTER_API_KEY`). Keep keys private; `.env` is ignored by Git.
3. Optionally set the matching model variable (`GEMINI_MODEL`, `GROQ_MODEL`, or `OPENROUTER_MODEL`). Defaults are provided in `.env.example`.
4. Restart the backend after editing `.env`.

Gemini requests use `store=False`, but inputs are still sent to the selected provider for processing. Evaluation sends the question, reference answer, and candidate answer; question generation sends the role, skills, experience years, and optional experience summary. Do not include secrets or sensitive personal information in these inputs.

If the selected provider's API key is missing, evaluation returns `503`. If the provider cannot complete the request or returns invalid data, evaluation returns `502`. The already-saved answer remains in the database so evaluation can be retried. Provider calls are logged to `llm_call_logs`, including failed provider requests; token counts are null if unavailable.

## Install, run, and test

From the project root:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

Run the local evaluator tests in another terminal:

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```

The automated tests use mocked provider responses; they do not require or verify live API keys.

## Current limitations / not implemented yet

- The dashboard is a basic static page; it does not yet include authentication, filters, charts over time, or personal account separation.
- Question fetching is a first matching question by ID order; it does not yet track questions already asked or adapt difficulty.
- Scores, feedback, and skill-gap thresholds are prototype rules, not calibrated hiring decisions or validated research findings. Review them with human-labelled examples.
- No resume/job-description analysis, voice input, authentication, or participant study yet.
- This prototype has no production database migration framework. Adding columns to an existing SQLite table requires a migration; `create_all()` creates missing tables but does not add columns to an existing table.
