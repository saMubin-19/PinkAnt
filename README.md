# PinkAnt

PinkAnt is a planned multi-seller e-commerce marketplace for a university project. The approved project direction uses React, TypeScript, Tailwind CSS, FastAPI, PostgreSQL, SQLAlchemy, and Alembic. The Smart Shopping Assistant is planned as a rule-based feature without a paid AI API.

## Checkpoint 1B status

This repository currently contains only the application foundations:

- Vite + React + TypeScript + Tailwind CSS frontend scaffold.
- FastAPI backend package with a process health endpoint.
- Environment-variable settings for local non-secret configuration.
- Project documentation and source-control ignore rules.

Catalog, accounts, database models/connections, migrations, authentication, checkout, payment, messaging, and marketplace workflows have not been implemented. The backend health endpoint does not connect to PostgreSQL. No database was accessed or changed while creating this scaffold.

## Requirements

- Node.js 24.12.0 and npm 11.19.0, or a Node version supported by the pinned Vite release.
- Python 3.13.3.
- Git.

## Local configuration

From the repository root, copy the example file:

~~~powershell
Copy-Item .env.example .env
~~~

The backend reads PINKANT-prefixed settings from this root .env file. Vite reads the public VITE_API_BASE_URL setting from the same file. Values with the VITE_ prefix are compiled into frontend code and must never contain secrets. The example file contains no credentials.

## Run the frontend

~~~powershell
Set-Location frontend
npm.cmd install
npm.cmd run dev
~~~

The frontend currently renders an empty application root. This is intentional: customer or seller screens are not part of Checkpoint 1B.

To type-check and build the frontend:

~~~powershell
npm.cmd run typecheck
npm.cmd run build
~~~

## Run the backend

From the repository root:

~~~powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
~~~

The only route in this checkpoint is:

- GET http://127.0.0.1:8000/api/v1/health

It reports that the API process is running; it does not check database readiness.

## Environment and secrets

Keep local values in the ignored root .env file or in the process environment. Never commit real credentials, payment keys, database passwords, signing keys, or other secrets. Only non-secret values intended for browser use may use the VITE_ prefix.

## Prompt record

Development prompts are recorded in [docs/PROMPTS_LOG.md](docs/PROMPTS_LOG.md). The log records user-provided project prompts and decisions; no credentials were included.
