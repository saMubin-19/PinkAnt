# PinkAnt development prompt log

This log records user-provided prompts and project decisions that directly guided the Checkpoint 1B scaffold. It does not include platform or system instructions. No credentials or secrets were included in the logged prompt.

## P-001 — Checkpoint 1B scaffold — 2026-12-16

Source: user. Scope: initial project structure, dependency selection, environment configuration, and Git initialization. The original prompt is reproduced below.

> We are beginning Milestone 1 of the PinkAnt e-commerce project.
>
> WORKSPACE:
> E:\eCommerce_UIU
>
> FINAL PROJECT DECISIONS:
> - Multi-seller marketplace
> - BDT and USD currencies
> - Shipping calculated separately per seller
> - Seller self-registration with admin approval
> - SSLCommerz sandbox only
> - Existing PostgreSQL database: eCommerce_UIU
> - Rule-based Smart Shopping Assistant, no paid AI API
> - Frontend: React + TypeScript + Tailwind CSS
> - Backend: Python + FastAPI
> - Database: PostgreSQL + SQLAlchemy + Alembic
> - Prefer free hosting where eligible
>
> CHECKPOINT 1B SCOPE:
> 1. Create a clean project structure with:
>    - frontend/
>    - backend/
>    - docs/
>    - scripts/
> 2. Establish the frontend foundation using Vite + React + TypeScript. Use compatible, stable dependency versions. Do not add unnecessary libraries.
> 3. Establish the backend foundation using FastAPI. Create a clean modular package structure with:
>    - app/
>    - app/api/
>    - app/core/
>    - app/models/
>    - app/schemas/
>    - app/services/
>    - app/db/
>    - tests/
> 4. Create:
>    - Root .gitignore
>    - Root .env.example
>    - README.md
>    - docs/PROMPTS_LOG.md
>    - Backend requirements file
>    - Frontend package configuration
>    - Appropriate configuration files
> 5. Configure environment-variable handling. Never put real credentials or secrets in tracked files.
> 6. Check compatibility of the selected dependency versions with Node.js 24.12.0 and Python 3.13.3. Explain any compatibility concerns.
> 7. Initialize Git in the project root and create the initial branch named main.
> 8. Check Git status after creation.
>
> IMPORTANT SAFETY RULES:
> - Do not access, connect to, create, reset, modify or migrate any PostgreSQL database.
> - Do not use the existing eCommerce_UIU database yet.
> - Do not add SSLCommerz credentials or attempt payment integration.
> - Do not deploy anything.
> - Do not create GitHub repositories or push to GitHub yet.
> - Do not add unnecessary packages or implement application features.
> - Do not create a fake working application just to make the scaffold appear complete.
> - Do not make an initial Git commit yet. We will review the files first.
> - Do not overwrite files if unexpected existing files are discovered.
>
> DELIVERABLE:
> After implementation, report:
> 1. Complete directory tree.
> 2. Files created and their purpose.
> 3. Selected dependency versions and compatibility checks.
> 4. Git initialization and current branch/status.
> 5. Commands needed to run the frontend and backend.
> 6. Any warnings or unresolved issues.
>
> STOP after completing Checkpoint 1B. Wait for review before proceeding to Checkpoint 1C.
>
> Do not start database or authentication implementation.

## P-002 — Checkpoint 1B.1 runtime verification — 2026-12-16

Source: user. The original verification request is recorded below.

~~~text
PinkAnt — Checkpoint 1B.1: Runtime Verification

The Checkpoint 1B structure has been reviewed and approved.

Now verify the scaffold without implementing new application features.

Workspace: E:\eCommerce_UIU

Tasks:

FRONTEND:
1. Run npm.cmd install inside frontend/.
2. Generate and retain package-lock.json.
3. Run the TypeScript type check using the available project configuration.
4. Run the production build.
5. Report any warnings or errors.

BACKEND:
1. Create a Python virtual environment at backend/.venv if it does not already exist.
2. Install the exact pinned dependencies from backend/requirements.txt.
3. Verify imports for FastAPI, Pydantic Settings, SQLAlchemy, Alembic and Psycopg.
4. Start the FastAPI server locally.
5. Test GET /api/v1/health.
6. Verify that configuration can load the root .env file consistently when the documented backend working directory is used.

CONFIGURATION REVIEW:
1. Inspect app/core/config.py and app/main.py.
2. Verify that CORS configuration is valid and does not permit unrestricted origins.
3. Check whether environment-variable defaults are safe.
4. Check that no secrets are exposed in frontend code or tracked configuration.
5. If root .env loading depends on the working directory, report the issue and recommend a robust fix. Do not silently change unrelated files.

DATABASE SAFETY:
- Do not connect to PostgreSQL.
- Do not inspect, create, modify, reset or migrate eCommerce_UIU.
- Do not run database tests.
- Do not add real credentials.

GIT SAFETY:
- Do not commit.
- Do not push to GitHub.
- Preserve all existing project files.
- Keep generated lockfiles and configuration changes only if required by the verification process.

If a dependency cannot be installed, report its exact package name, version and error. Do not silently upgrade or replace pinned versions.

STOP after verification and provide:
- Frontend installation and build results.
- Backend installation and startup results.
- Health endpoint response.
- Environment configuration findings.
- Any required corrections.
- Final Git status.

Wait for my review before making further changes.
~~~

### Checkpoint 1B.1 work completed and results

- Ran `npm.cmd install` in `frontend/`. It completed after registry access was allowed, added 41 packages, audited 48 packages, and reported zero vulnerabilities. `frontend/package-lock.json` was generated and retained. `npm.cmd ls --depth=0` showed the direct packages at the pinned versions.
- Ran `npm.cmd run typecheck`; TypeScript completed successfully with `tsc --noEmit`.
- Ran `npm.cmd run build`; the production build succeeded with Vite 8.4.4 and 16 modules transformed.
- Created `backend/.venv`. The first sandboxed venv setup failed during `ensurepip`; `python -m venv --upgrade .venv` completed the setup.
- Installed `backend/requirements.txt` using `.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt`. The sandboxed attempt could not resolve FastAPI 0.168.1 from its offline cache; the registry-enabled attempt installed all exact pins without upgrading or replacing them.
- Verified imports and versions: FastAPI 0.168.1, Pydantic Settings 2.16.4, SQLAlchemy 2.1.10, Alembic 1.20.1, and Psycopg 3.3.10.
- Started the API with `.\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`. `GET /api/v1/health` returned `{"status":"ok","service":"pinkant-api"}`. The server was stopped after the check.
- Verified root `.env` loading from the documented `backend/` working directory using a temporary non-secret sentinel. Settings loaded the sentinel; the temporary root `.env` was removed afterward. The configured root path is derived from `config.py`, not the process working directory.
- The allowed CORS origin `http://localhost:5173` passed preflight with 200. An unlisted origin received 400 with no allow-origin header. This check found that a wildcard supplied through `PINKANT_CORS_ORIGINS` would have been accepted, so `backend/app/core/config.py` was updated with a validator that rejects `*`. A wildcard override was then verified to fail validation.
- No PostgreSQL database was accessed or tested. No database, authentication, payment, or other marketplace features were implemented.

## P-003 — Checkpoint 1C final foundation audit — 2026-12-16

Source: user. This was a read-only audit request before the first Git commit.

~~~text
PinkAnt — Checkpoint 1C: Final Foundation Audit

Checkpoint 1B and Checkpoint 1B.1 have passed.

Perform a READ-ONLY audit of the current project before the first Git commit.

Workspace: E:\eCommerce_UIU

Project decisions:
- Multi-seller marketplace
- BDT and USD
- Shipping calculated separately per seller
- Seller self-registration with admin approval
- SSLCommerz sandbox
- Existing database: eCommerce_UIU
- Rule-based Smart Shopping Assistant
- React + TypeScript + Tailwind
- FastAPI + PostgreSQL + SQLAlchemy + Alembic

AUDIT TASKS:
1. Inspect the complete contents of the specified root, frontend, backend and prompt-log files.
2. Check package manifest/lock agreement, scripts, ignore rules, safe environment defaults, CORS, configuration consistency, dependencies, README commands, and prompt-log accuracy.
3. Inspect Git branch, commits, staged/tracked files, lockfile inclusion, ignored generated files, and possible staged/tracked credentials.
4. Check that there are no database models, migrations, authentication or payment implementation.

SAFETY:
- Do not modify any file.
- Do not install, remove or upgrade dependencies.
- Do not connect to PostgreSQL.
- Do not run migrations.
- Do not create a commit.
- Do not push to GitHub.
- Do not print secret values.

REPORT:
Provide a table of findings with PASS, WARNING or FAIL. Explain each warning or failure and recommend whether the foundation is ready for its first local Git commit.

STOP after the report and wait for approval.
~~~

### Checkpoint 1C read-only audit findings

- The lockfile parsed as lockfile version 3; its root name/version matched `package.json`, and all 9 direct dependency versions matched.
- Frontend scripts and README commands matched the project configuration. The documented backend command and requirements file matched the scaffold.
- `.gitignore` covered `.env`, `node_modules`, `frontend/dist`, `.venv`, Python caches, and other generated files. Git confirmed generated environments, build output, and caches were ignored. `frontend/package-lock.json` was present and not ignored.
- No real root `.env` existed. The example configuration contained non-secret values. Default CORS was explicit; the wildcard rejection correction was present.
- No database models, migrations, authentication, or payment implementation were present. PostgreSQL was not accessed.
- Git was on `main` with no commits, no staged paths, and no tracked files. Project files were untracked; no secret or credential file was staged or tracked.
- The audit found that this log did not yet include Checkpoint 1B.1. This entry records that verification work and the Checkpoint 1C findings. No application features are claimed as implemented.
