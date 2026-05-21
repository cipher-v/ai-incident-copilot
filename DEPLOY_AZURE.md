# Azure Deployment Guide

This repo is set up to deploy as two `Azure Container Apps` plus one `Azure Database for PostgreSQL Flexible Server`.

## What gets deployed

- `frontend` container app
  - serves the React build through Nginx
  - reads the backend URL at runtime from `VITE_API_BASE_URL`
- `backend` container app
  - runs the FastAPI API on port `8000`
  - uses PostgreSQL for persisted analyses and uploaded documents
- `Azure Database for PostgreSQL Flexible Server`
  - stores incident history and knowledge documents

## Prerequisites

- Azure CLI installed
- logged in with `az login`
- permission to create:
  - resource groups
  - container apps
  - container app environments
  - PostgreSQL flexible servers

Optional:

- OpenAI API key, or
- Azure OpenAI endpoint, deployment, and key

## Quick deploy

Run from the repo root:

```powershell
.\scripts\deploy-azure.ps1 `
  -ResourceGroup rg-incident-copilot `
  -Location centralindia `
  -ContainerAppEnvironment cae-incident-copilot `
  -BackendAppName incident-copilot-api `
  -FrontendAppName incident-copilot-web `
  -PostgresServerName incidentcopilotpg001 `
  -PostgresAdminUser incidentadmin `
  -PostgresAdminPassword (Read-Host "Postgres password" -AsSecureString)
```

The script will:

1. register the required Azure providers
2. create the resource group and container app environment
3. create PostgreSQL Flexible Server and the `incident_copilot` database
4. deploy the backend from [`backend/Dockerfile`](/e:/genAI project/backend/Dockerfile)
5. deploy the frontend from [`frontend/Dockerfile`](/e:/genAI project/frontend/Dockerfile)
6. set the frontend `VITE_API_BASE_URL` to the backend FQDN
7. update backend `CORS_ORIGINS` to the frontend FQDN

## Enabling a real LLM

For OpenAI:

```powershell
.\scripts\deploy-azure.ps1 `
  -ResourceGroup rg-incident-copilot `
  -Location centralindia `
  -ContainerAppEnvironment cae-incident-copilot `
  -BackendAppName incident-copilot-api `
  -FrontendAppName incident-copilot-web `
  -PostgresServerName incidentcopilotpg001 `
  -PostgresAdminUser incidentadmin `
  -PostgresAdminPassword (Read-Host "Postgres password" -AsSecureString) `
  -OpenAIApiKey "sk-..." `
  -OpenAIModel "gpt-4o-mini"
```

For Azure OpenAI:

```powershell
.\scripts\deploy-azure.ps1 `
  -ResourceGroup rg-incident-copilot `
  -Location centralindia `
  -ContainerAppEnvironment cae-incident-copilot `
  -BackendAppName incident-copilot-api `
  -FrontendAppName incident-copilot-web `
  -PostgresServerName incidentcopilotpg001 `
  -PostgresAdminUser incidentadmin `
  -PostgresAdminPassword (Read-Host "Postgres password" -AsSecureString) `
  -AzureOpenAIEndpoint "https://your-resource.openai.azure.com/" `
  -AzureOpenAIApiKey "..." `
  -AzureOpenAIDeployment "gpt-4o-mini"
```

## Runtime behavior

The frontend is configured for runtime API injection:

- local dev: uses `import.meta.env.VITE_API_BASE_URL`
- container deployment: Nginx writes `/env.js` from `VITE_API_BASE_URL`

That means you can deploy the frontend first, then update only the env var if the backend URL changes.

## Notes

- The deployment script currently configures backend CORS to the frontend URL after both apps are live.
- The backend uses `sslmode=require` for PostgreSQL.
- The script leaves `ENABLE_VECTOR_RETRIEVAL=false` by default to avoid cold-start model downloads.
- Docker is still useful locally through [`docker-compose.yml`](/e:/genAI project/docker-compose.yml), but Azure deployment uses the per-app Dockerfiles directly.
