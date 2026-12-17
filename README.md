# PinkAnt

PinkAnt is a planned multi-seller e-commerce marketplace for a university project. The approved project direction uses React, TypeScript, Tailwind CSS, FastAPI, PostgreSQL, SQLAlchemy, and Alembic. The Smart Shopping Assistant is planned as a rule-based feature without a paid AI API.

## Checkpoint 3A status

The approved 27-table database design, SQLAlchemy ORM, and initial Alembic migration are in place. Checkpoint 3A connects the FastAPI backend to PostgreSQL. The initial migration c2d2a1f9e73b was applied to the existing eCommerce_UIU database; the project verification record reports 27 application tables.

This repository now contains:

- Vite + React + TypeScript + Tailwind CSS frontend scaffold.
- FastAPI backend with a database-backed health endpoint.
- Environment-variable settings that read local secrets from the ignored root .env.
- SQLAlchemy 2.x ORM metadata for the approved 27-table database design.
- A pooled PostgreSQL/Psycopg 3 engine, request-scoped SQLAlchemy sessions, transaction handling, and connection-pool cleanup.
- Alembic configuration and the initial migration c2d2a1f9e73b (create_initial_pinkant_schema).
- Database target protection for eCommerce_UIU and deterministic public schema targeting.
- Project documentation and source-control ignore rules.

Authentication, product catalog APIs, checkout, payment processing, messaging, reviews, and the Smart Shopping Assistant are outside this checkpoint.

## Requirements

- Node.js 24.12.0 and npm 11.19.0, or a Node version supported by the pinned Vite release.
- Python 3.13.3.
- Git.

## Local configuration

From the repository root, copy the example file:

~~~powershell
Copy-Item .env.example .env
~~~

The backend reads PINKANT-prefixed settings from this root .env file. Set PINKANT_DATABASE_URL only in the ignored .env file or process environment. The expected driver and database are PostgreSQL with Psycopg 3 and eCommerce_UIU. For a local install, use this value shape:

~~~text
PINKANT_DATABASE_URL=postgresql+psycopg://YOUR_DB_USER:YOUR_URL_ENCODED_PASSWORD@localhost:5432/eCommerce_UIU
~~~

Use local credentials in .env and URL-encode special characters in the username or password. Never commit the real URL. Vite reads the public VITE_API_BASE_URL setting from the same root file; VITE_* values are compiled into frontend code and must not contain secrets. The example file contains no credentials.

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

The health route is:

- GET http://127.0.0.1:8000/api/v1/health

It runs SELECT 1 against the configured database. A healthy response has status: "ok" and database: "ok"; a connection or configuration failure returns HTTP 503 with database: "unavailable" and no connection details. Connection establishment has a five-second timeout.

To check it from PowerShell after starting the backend:

~~~powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
~~~

## Database integration tests

From backend/ with the project virtual environment active:

~~~powershell
python -m unittest discover -s tests -p test_database.py -v
~~~

These focused tests mock database interactions and do not require PostgreSQL.

## Environment and secrets

Keep local values in the ignored root .env file or in the process environment. Never commit real credentials, payment keys, database passwords, signing keys, or other secrets. Only non-secret values intended for browser use may use the VITE_ prefix.

## Prompt record

Development prompts are recorded in [docs/PROMPTS_LOG.md](docs/PROMPTS_LOG.md). The log records user-provided project prompts and decisions; no credentials were included.
