# PinkAnt

PinkAnt is a planned multi-seller e-commerce marketplace for a university project. The approved project direction uses React, TypeScript, Tailwind CSS, FastAPI, PostgreSQL, SQLAlchemy, and Alembic. The Smart Shopping Assistant is planned as a rule-based feature without a paid AI API.

## Current implementation status

Checkpoint 2 established the approved 27-table database design, SQLAlchemy ORM, and initial Alembic migration. Checkpoint 3A integrates FastAPI with PostgreSQL. Checkpoint 3B implements customer authentication, profile management, seller applications, and database-backed authorization.

This repository contains:

- Vite + React + TypeScript + Tailwind CSS frontend scaffold.
- FastAPI backend with a database-backed health endpoint.
- Environment-variable settings that read local secrets from the ignored root .env.
- SQLAlchemy 2.x ORM metadata for the approved 27-table database design.
- A pooled PostgreSQL/Psycopg 3 engine, request-scoped SQLAlchemy sessions, transaction handling, and connection-pool cleanup.
- Alembic configuration and the initial migration c2d2a1f9e73b (create_initial_pinkant_schema).
- Database target protection for eCommerce_UIU and deterministic public schema targeting.
- Argon2id password hashing, JWT access-token issuance and verification, database-backed role checks, customer registration/login, profile endpoints, and pending seller applications.
- Project documentation and source-control ignore rules.

Product catalog APIs, checkout, payment processing, messaging, reviews, and the Smart Shopping Assistant are outside this checkpoint.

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

Authentication requires `PINKANT_JWT_SECRET_KEY` and optionally accepts `PINKANT_ACCESS_TOKEN_EXPIRE_MINUTES` (default `15`, maximum `1440`). Generate at least 32 random bytes locally, store the result in the ignored root `.env`, and never place it in frontend configuration or tracked files. Replace the safe placeholder in `.env.example` before login can issue tokens. The API fails closed with HTTP 503 when the signing secret is missing or too short.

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

## Authentication API

All paths below are prefixed with `/api/v1`. Registration and login accept JSON bodies. Registration normalizes email to lowercase, requires a password of 12–256 characters, hashes it with Argon2id, and assigns only the `customer` role. Extra privilege fields are rejected. Login returns a short-lived HS256 bearer token; unknown, incorrect-password, disabled, and otherwise inactive accounts share the same authentication error.

| Method | Path | Access and behavior |
|---|---|---|
| POST | `/auth/register` | Public customer registration; returns safe profile fields and roles, never a password hash. |
| POST | `/auth/login` | Public JSON login; returns `access_token`, `token_type`, `expires_in`, and safe profile data. |
| GET | `/auth/me` | Requires `Authorization: Bearer <access_token>`; returns the signed-in user's profile. |
| PATCH | `/auth/me` | Requires a bearer token; permits only `display_name` and `phone` changes. |
| POST | `/auth/register-seller` | Requires an authenticated customer; creates a pending seller profile and its initial status-history row. |

The seller application endpoint is for an existing signed-in customer. It does not grant the `seller` role or permit a caller to set approval fields. Per the approved schema design, an administrator grants the seller role only when an application is approved. Pending applicants cannot pass the reusable approved-seller authorization dependency. This checkpoint does not add a seller approval route; any later approval operation must require the `admin` role and update the profile, status history, role assignment, and audit event in one transaction. Roles are read from the database on each protected request, not from JWT claims.

Example registration request shape (replace the placeholders with the user's own values):

~~~json
{
  "email": "person@example.com",
  "password": "<unique-password-at-least-12-characters>",
  "display_name": "Example Customer",
  "phone": null
}
~~~

Login uses the same email and password fields. Send the returned token in the `Authorization` header for `/auth/me` and seller application requests. Access tokens expire after the configured interval; this checkpoint does not issue refresh tokens or implement token revocation.

Use HTTPS for all production authentication traffic; CORS is not transport encryption. TLS must be configured at the backend host or its trusted reverse proxy. Request rate limiting, email verification, password reset, logout/revocation, and refresh-token lifecycle are future work.

### One-time initial admin provisioning

There is no default admin account or public admin-registration path. An authorized database owner provisions the first admin only after confirming the intended account out of band. Use an already authenticated pgAdmin or `psql` session to `eCommerce_UIU`; do not put a database password or the user's password in SQL, shell history, or project files. First confirm the exact existing user row:

~~~sql
SELECT id, email
FROM public.users
WHERE email = lower(btrim('ADMIN_EMAIL_TO_PROVISION'));
~~~

Proceed only if exactly one reviewed account is returned. In a transaction, ensure the role row, add membership, and record the grant. Replace the email placeholder with that already-verified address. If the user-role insert does not affect exactly one row, roll back and investigate rather than treating an existing grant as a new provisioning event.

~~~sql
BEGIN;

INSERT INTO public.roles (role_code, description)
VALUES ('admin', 'PinkAnt administrator')
ON CONFLICT (role_code) DO NOTHING;

INSERT INTO public.user_roles (user_id, role_code, granted_by_user_id)
SELECT id, 'admin', NULL
FROM public.users
WHERE email = lower(btrim('ADMIN_EMAIL_TO_PROVISION'))
ON CONFLICT (user_id, role_code) DO NOTHING;

INSERT INTO public.audit_events
    (actor_user_id, action, entity_type, entity_id, metadata)
SELECT NULL, 'identity.admin_role.provisioned', 'users', id,
       jsonb_build_object('method', 'controlled_initial_provisioning')
FROM public.users
WHERE email = lower(btrim('ADMIN_EMAIL_TO_PROVISION'));

COMMIT;
~~~

Review the affected-row counts before committing. Roll back if the account is missing, ambiguous, already had the role, or any statement did not affect the expected row. The DBA's existing database authentication remains in pgAdmin/`psql`; this procedure never requests or exposes the account holder's password.

## Authentication tests

From backend/ with the project virtual environment active:

~~~powershell
python -m unittest discover -s tests -p test_auth.py -v
~~~

These focused tests use mocked database sessions. They cover password hashing, token validation, registration, login, profile updates, seller applications, role checks, and authentication routes.

## Environment and secrets

Keep local values in the ignored root .env file or in the process environment. Never commit real credentials, payment keys, database passwords, signing keys, or other secrets. Only non-secret values intended for browser use may use the VITE_ prefix.

## Prompt record

Development prompts are recorded in [docs/PROMPTS_LOG.md](docs/PROMPTS_LOG.md). The log records user-provided project prompts and decisions; no credentials were included.
