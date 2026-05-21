# AI Incident Copilot Manual

## 1. Project goal

This project demonstrates an enterprise GenAI use case: helping DevOps or SRE teams investigate production incidents faster. Instead of manually scanning logs and runbooks, the system retrieves the most relevant operational evidence and produces a grounded diagnosis.

Use this project when you want to show:

- `Python` and backend engineering
- `FastAPI` API design
- `React` frontend integration
- `RAG` pipeline design
- applied `LLMs` for software systems
- enterprise thinking rather than a toy chatbot
- local-first AI setup without mandatory cloud spend

## 2. MVP scope

The current MVP supports:

- incident summary + logs as input
- retrieval over:
  - system logs
  - runbooks
  - prior incident reports
  - architecture notes
- root-cause hypothesis generation
- impacted-service identification
- remediation suggestions
- evidence snippets with scores
- knowledge ingestion through the API and UI
- incident history persistence
- built-in sample evaluation

## 3. Repository structure

```text
backend/
  app/
    config.py
    main.py
    models.py
    services/
      analyzer.py
      data_loader.py
      evaluation.py
      knowledge_base.py
      llm.py
      persistence.py
      retrieval.py
  data/
    documents.json
    incidents.json
  tests/
    test_analyzer.py
frontend/
  src/
    App.jsx
    main.jsx
    styles.css
README.md
MANUAL.md
```

## 4. Backend setup

### 4.1 Create the virtual environment

```powershell
cd backend
python -m venv --without-pip .venv
```

### 4.2 Install dependencies

```powershell
python -m pip --python .\.venv\Scripts\python.exe install -r requirements.txt
```

### 4.2.1 Database mode

By default, the backend uses an in-memory SQLite database so the app can run without extra infrastructure.

For persistent storage, set:

```powershell
$env:DATABASE_URL="postgresql+psycopg://incident:incident@localhost:5432/incident_copilot"
```

### 4.3 Run the API

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Backend URL:

```text
http://localhost:8000
```

API docs:

```text
http://localhost:8000/docs
```

## 5. Frontend setup

```powershell
cd frontend
npm install
npm run dev
```

If needed, set the API target in `frontend/.env.example`.

For container deployments, the frontend also supports runtime configuration through `VITE_API_BASE_URL`. The Nginx container writes `/env.js` on startup so the backend URL can be changed without rebuilding the image.

Frontend URL:

```text
http://localhost:5173
```

## 6. How the pipeline works

1. The user submits an incident summary and supporting logs.
2. The retriever searches the local knowledge base for matching logs, runbooks, and prior incidents.
3. If semantic retrieval is enabled, the system uses `sentence-transformers` embeddings plus `FAISS` to retrieve related evidence beyond exact keyword matches.
4. The analyzer detects likely operational patterns such as:
   - Redis outage
   - Postgres timeout
   - JWT validation failure
   - deployment misconfiguration
   - downstream provider outage
5. The reasoning layer produces:
   - root-cause hypothesis
   - impacted services
   - remediation steps
   - citations from the retrieved evidence

## 7. Retrieval modes

### Lexical mode

The default mode uses lightweight token overlap scoring. This keeps the project runnable without downloading large models.

### Hybrid mode

If these packages are installed successfully:

- `sentence-transformers`
- `faiss-cpu`
- `numpy`

and you set:

```powershell
$env:ENABLE_VECTOR_RETRIEVAL="true"
```

the retriever will attempt to build a vector index and combine semantic search with lexical scoring.

Important note:

- The first hybrid/vector startup may download the embedding model from Hugging Face.
- If that download is blocked or unavailable, the backend falls back to lexical retrieval.

## 8. LLM integration

The backend now defaults to `LLM_PROVIDER=auto`.

That means:

- if local `Ollama` is running with a compatible `Llama` model, the app uses a real local LLM
- otherwise it falls back to deterministic mode
- if you explicitly configure `OpenAI` or `Azure OpenAI`, those providers are supported too

### Local Ollama mode

Install and start `Ollama`, then pull a model:

```powershell
ollama pull llama3.2:3b
```

Optional explicit config:

```powershell
$env:LLM_PROVIDER="ollama"
$env:OLLAMA_BASE_URL="http://127.0.0.1:11434"
$env:OLLAMA_MODEL="llama3.2:3b"
```

Then restart the backend.

The health endpoint and the UI now tell you whether the app is using:

- `ollama`
- `openai`
- `azure_openai`
- `mock`

### OpenAI mode

```powershell
$env:LLM_PROVIDER="openai"
$env:OPENAI_API_KEY="your_key_here"
$env:OPENAI_MODEL="gpt-4o-mini"
```

Then restart the backend.

### Azure OpenAI mode

```powershell
$env:LLM_PROVIDER="azure_openai"
$env:AZURE_OPENAI_ENDPOINT="https://your-resource.openai.azure.com/"
$env:AZURE_OPENAI_API_KEY="your_key_here"
$env:AZURE_OPENAI_API_VERSION="2024-10-21"
$env:AZURE_OPENAI_DEPLOYMENT="gpt-4o-mini"
```

Then restart the backend.

### What the real LLM path does

When enabled, the LLM receives:

- the incident summary
- raw logs
- the heuristic draft diagnosis
- the retrieved evidence snippets

It returns a structured JSON diagnosis containing:

- root cause
- impacted services
- confidence
- reasoning summary
- remediation steps

### Why this now counts as real AI

With `Ollama` or another configured provider enabled, the project uses:

- `semantic retrieval` through embeddings and vector search
- `RAG`
- a real `LLM` for structured diagnosis generation

The rule-based pattern matcher still exists, but only as a grounding and fallback layer.

## 9. Knowledge ingestion

The app now supports adding custom knowledge documents from the UI or directly through the API.

Large uploads are chunked automatically before they are stored and indexed. This is especially useful for raw log dumps, because retrieval works much better over smaller chunks than over one giant file.

Payload shape:

```json
{
  "title": "Payment provider outage runbook",
  "source_type": "runbook",
  "service": "payment-service",
  "severity": "high",
  "tags": ["provider", "payments"],
  "content": "Steps to stabilize the payment provider outage..."
}
```

Endpoint:

```text
POST /api/knowledge/documents
```

List endpoint:

```text
GET /api/knowledge/documents
```

Automatic chunking behavior:

- small uploads are stored as one document
- large uploads are split into multiple parts
- chunk titles are stored as `Original title [part x/y]`
- the UI confirms how many chunks were stored

## 10. Sample incidents included

- `INC-101`: Redis outage affecting checkout
- `INC-102`: Postgres timeout during order creation
- `INC-103`: JWT validation failure after auth key rotation
- `CrashLoopBackOff` due to a missing secret
- `503 dependency outage` from a payment provider

## 11. Incident history and evaluation

Every `POST /api/analyze` call is now stored through the persistence layer.

History endpoint:

```text
GET /api/incidents/history
```

The seeded evaluation harness is available at:

```text
GET /api/evaluate/samples
```

## 12. Running tests

The test suite uses the standard library `unittest` module.

```powershell
cd backend
python -m unittest discover tests
```

## 13. Demo script for interviews

Use this flow:

1. Open the React dashboard.
2. Load a sample incident.
3. Show the incident summary and raw logs.
4. Run the analysis.
5. Explain:
   - how retrieval works
   - why the evidence was selected
   - why the root-cause hypothesis is grounded
   - what you would improve with a production deployment

Strong interview line:

`I built an AI Incident Copilot that uses retrieval over operational knowledge sources and a local Llama model through Ollama to generate grounded incident diagnosis with remediation suggestions through a FastAPI and React application.`

## 14. What to improve next

Priority order:

1. Add role-based auth if you want a stronger enterprise angle.
2. Add bulk log/document upload with parsing pipelines.
3. Add Azure deployment or live hosting.
4. Add Kafka only after the MVP is stable.

## 15. Why Kafka is not in V1

Kafka is useful for streaming logs at scale, but it is not needed to prove the main hiring signals. The current MVP is focused on:

- `Python`
- `FastAPI`
- `React`
- `RAG`
- LLM-oriented reasoning
- an enterprise troubleshooting use case

That is the correct scope for a strong campus-hiring project.

## 16. Dockerized startup

If Docker is available on your machine:

```powershell
docker compose up --build
```

This starts:

- postgres on `localhost:5432`
- backend on `http://localhost:8000`
- frontend on `http://localhost:5173`

The frontend container reads `VITE_API_BASE_URL` at runtime, so the same image can point at different backend environments.

## 17. Azure deployment note

This project is a good fit for `Azure Container Apps`.

Recommended deployment split:

- backend container:
  - FastAPI app
  - optional OpenAI or Azure OpenAI integration
  - PostgreSQL connection through `DATABASE_URL`
- frontend container:
  - static React build served by Nginx
  - backend target injected through `VITE_API_BASE_URL`

Useful Azure services for a stronger version:

- `Azure OpenAI` for the diagnosis layer
- `Azure Blob Storage` for uploaded logs and documents
- `Azure Container Apps` for app hosting
- `Azure Database for PostgreSQL` for incident history

This repo includes:

- an Azure deployment script in [`scripts/deploy-azure.ps1`](/e:/genAI project/scripts/deploy-azure.ps1)
- a deployment walkthrough in [`DEPLOY_AZURE.md`](/e:/genAI project/DEPLOY_AZURE.md)

Typical flow:

1. Deploy the backend container app.
2. Create PostgreSQL Flexible Server and the `incident_copilot` database.
3. Deploy the frontend container app.
4. Update `VITE_API_BASE_URL` on the frontend to the backend FQDN.
5. Update backend `CORS_ORIGINS` to the frontend FQDN.
