# AI Interview System

AI Interview System is an AI-based application being developed to automate and improve interview preparation and practice.

## Project Structure

```text
ai-interview-system/
├── backend/       # FastAPI backend and static dashboard
├── database/      # SQLite database
└── README.md
```

## Backend

The backend is built with FastAPI and Uvicorn. The current API root endpoint is available:

- `GET /` - Returns the API status message
- `GET /dashboard` - Opens the interview progress dashboard
- `GET /practice` - Opens the guided practice interview UI
- `GET /dashboard/data` - Returns dashboard metrics as JSON
- API documentation: `http://127.0.0.1:8000/docs`

## Requirements

- Python 3.10 or later
- Install dependencies from `requirements.txt`

From the project root, install the dependencies with:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Setup and Installation

### 1. Navigate to the project folder

```powershell
cd "C:\Users\Hp pc\Documents\ai-interview-system"
```

### 2. Activate the virtual environment

```powershell
.\venv\Scripts\Activate.ps1
```

If you encounter a PowerShell execution policy issue, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
```

### 3. Configure an LLM provider

Copy `.env.example` to `.env`, set `LLM_PROVIDER` to `gemini`, `groq`, or `openrouter`, and add the matching API key and optional model setting. Keep `.env` private; it is ignored by Git. Do not paste keys into chat or commit them.

Answer evaluation uses the selected provider. Gemini requests opt out of server-side interaction storage. Provider, model, latency, token usage when returned by the provider, and call outcome are recorded in the SQLite `llm_call_logs` table.

## Run the Backend

From the project root:

```powershell
.\venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

Default backend URLs:

- API: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- User dashboard: `http://127.0.0.1:8000/dashboard`
- Practice interview: `http://127.0.0.1:8000/practice`

## Evaluate an Answer

1. Submit an answer using `POST /answers`.
2. Use the returned answer ID with `POST /answers/{answer_id}/evaluate`.
3. The response includes five rubric scores (0-5), an overall score (0-100), feedback, strengths, and improvement suggestions. The evaluation is saved in SQLite.

## Development Status

The FastAPI and SQLite backend, configurable LLM evaluation, question generation, explainable skill-gap diagnosis, call telemetry, a progress dashboard, and a guided single-skill practice flow are implemented.

## Planned Features

- Interviews based on resumes and job descriptions
- Text or voice-based answers
- Candidate performance feedback
- Interview scoring and analytics
- User authentication
- Interview history and reporting
