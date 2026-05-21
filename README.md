# AI Incident Copilot

AI Incident Copilot is an MVP GenAI project designed for campus placements and enterprise AI/ML roles. It analyzes incident descriptions and log lines, retrieves relevant runbooks and prior incident records, and returns a grounded root-cause hypothesis with remediation steps.

## Why this project fits the target JD

- `Python` backend with `FastAPI`
- `React` dashboard for the investigation workflow
- `RAG`-style retrieval over logs, runbooks, and incident reports
- optional real local `Llama` inference through `Ollama`, plus `OpenAI` or `Azure OpenAI`
- dynamic knowledge ingestion and evaluation endpoints
- automatic chunking for large uploaded log files and notes
- PostgreSQL-backed incident history in containerized runs
- Azure Container Apps deployment path with PostgreSQL Flexible Server
- Cloud-native and DevOps use case instead of a generic chatbot

## Monorepo layout

```text
backend/
  app/
  data/
  tests/
frontend/
MANUAL.md
README.md
```

## Quick start

### Backend

```powershell
cd backend
python -m venv --without-pip .venv
python -m pip --python .\.venv\Scripts\python.exe install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

The React app expects the backend at `http://localhost:8000`.
You can override that in `frontend/.env.example`.

If you want the project to use a free local LLM:

```powershell
ollama pull llama3.2:3b
```

Then start the backend normally. The default `LLM_PROVIDER=auto` will use local `Ollama` first if it is available, and fall back to deterministic mode if it is not.

Container note:

- the frontend container reads `VITE_API_BASE_URL` at runtime through `/env.js`
- this allows separate frontend/backend deployments without rebuilding the image

Local note:

- without `DATABASE_URL`, the backend uses an in-memory SQLite fallback
- for real persistence, use PostgreSQL via `docker compose`

### Containerized startup

```powershell
docker compose up --build
```

This brings up:

- postgres on `localhost:5432`
- backend on `http://localhost:8000`
- frontend on `http://localhost:5173`

## Azure deployment

The repo includes an Azure deployment script in [`scripts/deploy-azure.ps1`](/e:/genAI project/scripts/deploy-azure.ps1) and a guide in [`DEPLOY_AZURE.md`](/e:/genAI project/DEPLOY_AZURE.md).

Target architecture:

- `Azure Container Apps` for frontend and backend
- `Azure Database for PostgreSQL Flexible Server` for persistence

This is the recommended cloud deployment path if you want the project to align with the JD's Azure requirement.

## Core API endpoints

- `GET /api/health`
- `GET /api/sample-incidents`
- `GET /api/knowledge/documents`
- `POST /api/knowledge/documents`
- `GET /api/incidents/history`
- `GET /api/evaluate/samples`
- `POST /api/analyze`

## Current implementation notes

- The backend defaults to `lexical` retrieval so the MVP can run immediately.
- If you enable vector retrieval, the retriever switches to a `hybrid` mode using `sentence-transformers` and `FAISS`.
- The LLM layer defaults to `auto`, which prefers local `Ollama/Llama`, then API-backed providers, then deterministic fallback.
- Large uploaded log files are automatically split into smaller chunks before indexing so retrieval remains useful.
- The seeded incident set now includes Redis, Postgres, JWT auth failure, CrashLoopBackOff, and provider outage scenarios.
- Analysis history and ingested documents are persisted when `DATABASE_URL` points to PostgreSQL.
- The frontend can now discover the backend URL at container runtime, which avoids rebuilding for each environment.

See `MANUAL.md` for the full setup, architecture, and presentation guidance.
