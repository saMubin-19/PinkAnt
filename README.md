# PinkAnt

PinkAnt is a multi-seller e-commerce marketplace for a university project. The approved project direction uses React, TypeScript, Tailwind CSS, FastAPI, PostgreSQL, SQLAlchemy, and Alembic. The Smart Shopping Assistant uses deterministic catalog rules without a paid AI API.

## Current implementation status

Checkpoints 3A–3E cover PostgreSQL integration, authentication, catalog and seller administration, customer carts, and checkout/order management. Backend tests use mocked database sessions and do not connect to PostgreSQL. The repository contains:

- Vite + React + TypeScript + Tailwind CSS frontend scaffold.
- FastAPI backend with a database-backed health endpoint.
- Environment-variable settings that read local secrets from the ignored root `.env`.
- SQLAlchemy 2.x ORM metadata for the approved 27-table database design.
- A cached PostgreSQL/Psycopg 3 engine, request-scoped SQLAlchemy sessions, and connection-pool cleanup.
- Alembic configuration and initial migration `c2d2a1f9e73b` (`create_initial_pinkant_schema`).
- Database target protection for `eCommerce_UIU` and deterministic `public` schema targeting.
- Argon2id password hashing, JWT access-token issuance and verification, database-backed role checks, customer registration/login, profile endpoints, and pending seller applications.
- Public category/product browsing, full-text search, currency-aware filters, seller-owned product and image-metadata management, and inventory updates.
- Customer frontend with a live marketplace homepage, server-filtered product catalog, category browsing, and product details with authenticated cart actions.
- Admin-only seller application review and product category management, with seller status history and audit events.
- Authenticated customer cart retrieval and updates with server-priced totals and one active cart per currency.
- Customer-owned shipping addresses, multi-seller checkout with server-calculated prices and seller shipping, inventory reservations, idempotency, and customer/seller order APIs.
- Participant-scoped buyer/seller messaging over REST with durable history, pagination, and unread counts.
- Public rule-based budget discovery, product comparison, and same-category alternatives.
- Project documentation and source-control ignore rules.

The initial migration `c2d2a1f9e73b` was applied to `eCommerce_UIU`; the project verification record reports 27 application tables. The separate `eCommerce_UIU_restore_check` database is not used by the application. The application reads the root `.env`, rejects any database name other than `eCommerce_UIU`, and does not connect during module import.

Public category and product catalog requests were previously verified against PostgreSQL. Live seller product creation remains a separate verification step. This checkpoint does not access the database.

SSLCommerz integration/payment verification and reviews are not implemented. Messaging currently uses REST; WebSocket push delivery and attachments are not implemented. Cart operations do not reserve inventory; checkout revalidates current product prices and available stock before reserving. The health route checks PostgreSQL with `SELECT 1` and returns HTTP 503 with a generic response if the database is unavailable. The application and Alembic require PostgreSQL through Psycopg 3 and reject database names other than `eCommerce_UIU`; Alembic assigns `alembic_version` to `public` and sets the migration transaction's search path to `public`.

## Requirements

- Node.js 24.12.0 and npm 11.19.0, or a Node version supported by the pinned Vite release.
- Python 3.13.3.
- Git.

## Local configuration

From the repository root, copy the example file:

~~~powershell
Copy-Item .env.example .env
~~~

The backend reads PINKANT-prefixed settings from this root `.env` file. Set `PINKANT_DATABASE_URL` in the ignored `.env` file; do not put it in the tracked example or a `VITE_*` variable. The expected driver and database are PostgreSQL with Psycopg 3 and `eCommerce_UIU`. For a local install, the value has this shape:

~~~text
PINKANT_DATABASE_URL=postgresql+psycopg://YOUR_DB_USER:YOUR_URL_ENCODED_PASSWORD@localhost:5432/eCommerce_UIU
~~~

Use your local credentials in `.env`, URL-encoding special characters in the username or password. Never commit the real URL. Vite reads the public `VITE_API_BASE_URL` setting from the same root file; `VITE_*` values are compiled into frontend code and must not contain secrets. `.env.example` contains no database URL or real credentials.

Authentication requires `PINKANT_JWT_SECRET_KEY` and optionally accepts `PINKANT_ACCESS_TOKEN_EXPIRE_MINUTES` (default `15`, maximum `1440`). Generate at least 32 random bytes locally, store the result in the ignored root `.env`, and never place it in frontend configuration or tracked files. Replace the safe placeholder in `.env.example` before login can issue tokens. The API fails closed with HTTP 503 when the signing secret is missing or too short.

Product image responses optionally use `PINKANT_PRODUCT_ASSET_BASE_URL`, a trusted absolute HTTP(S) base URL. Production configuration must use HTTPS. The schema stores image object keys and metadata; it does not upload or store binary image files. When the base URL is unset, catalog responses return `image_url: null`.

The customer frontend uses only image URLs returned by the catalog API. The workspace contains no local product or lifestyle photography; missing or unavailable product images use a restrained PinkAnt typographic fallback. A dedicated campaign image should be supplied before a photography-led homepage hero is used.

## Local development catalog seed

From the repository root, activate the existing backend virtual environment and run:

~~~powershell
Set-Location backend
.\.venv\Scripts\Activate.ps1
python -m scripts.seed_dev_catalog --apply
~~~

The seed is restricted to `PINKANT_ENVIRONMENT=development`, a loopback PostgreSQL host, and the exact `eCommerce_UIU` database. It requires exactly one approved seller profile and the five requested active categories, then fills the catalog to eight named active products per category (40 total) through the existing product services in one transaction. It verifies the six designated existing products and leaves their rows and IDs untouched. Re-running it skips matching active products. It does not create accounts, categories, image metadata, or binary assets. The current backend stores image metadata and serves URLs from an externally hosted object key; no upload provider or local asset host is configured.

## Run the frontend

~~~powershell
Set-Location frontend
npm.cmd install
npm.cmd run dev
~~~

The frontend currently includes the public customer homepage, product catalog, category browsing, and product detail routes. Other customer and seller feature routes remain in their separate implementation checkpoints.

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

It runs `SELECT 1` against the configured database. A healthy response has `status: "ok"` and `database: "ok"`; a connection or configuration failure returns HTTP 503 with `database: "unavailable"` and no connection details. Connection establishment has a five-second timeout.

To check it from PowerShell after starting the backend:

~~~powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
~~~

## Authentication API

All paths below are prefixed with `/api/v1`. Registration and login accept JSON bodies. Registration normalizes email to lowercase, requires a password of 12–256 characters, hashes it with Argon2id, and assigns only the `customer` role. Extra privilege fields are rejected. Login returns a short-lived HS256 bearer token; unknown, incorrect-password, disabled, and otherwise inactive accounts share the same authentication error.

| Method | Path | Access and behavior |
|---|---|---|
| POST | `/auth/register` | Public customer registration; returns safe profile fields and roles, never a password hash. |
| POST | `/auth/login` | Public JSON login; returns `access_token`, `token_type`, `expires_in`, and safe profile data. |
| GET | `/auth/me` | Requires `Authorization: Bearer <access_token>`; returns the signed-in user's profile. |
| PATCH | `/auth/me` | Requires a bearer token; permits only `display_name` and `phone` changes. |
| POST | `/auth/register-seller` | Requires an authenticated customer; creates a pending seller profile and its initial status-history row. |

The seller application endpoint is for an existing signed-in customer. It does not grant the `seller` role or permit a caller to set approval fields. Per the approved schema design, an administrator grants the seller role only when an application is approved. Pending applicants cannot pass the reusable approved-seller authorization dependency. Admin-only seller decision endpoints update the profile, status history, role assignment, and audit event in one transaction. Roles are read from the database on each protected request, not from JWT claims.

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

Use HTTPS for all production authentication traffic; CORS is not transport encryption. TLS must be configured at the backend host or its trusted reverse proxy. Login limits attempts to 20 per client IP in a 60-second sliding window using an in-memory, per-process limiter with a bounded bucket map. It removes expired buckets first, then evicts the least recently used bucket if the map is still full; heavy unique-IP churn can therefore weaken older per-IP history. It uses the request's connection peer address and does not trust client-supplied forwarded-IP headers; deployments behind a reverse proxy must configure trusted proxy handling so the API receives the verified client address. Multi-worker or multi-replica production deployments need a shared limiter or trusted gateway protection; this in-memory limiter is not sufficient as the sole production control. Email verification, password reset, logout/revocation, and refresh-token lifecycle are future work.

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

### Administrator operations

After the one-time initial admin account has been provisioned, sign in through `/auth/login` and use its bearer token for the admin endpoints below. Authorization resolves the `admin` role from the database on each request. The initial admin provisioning procedure above is the only bootstrap step; seller privileges must be granted through the seller decision endpoint, not by manually assigning a seller role.

| Method | Path | Access and behavior |
|---|---|---|
| GET | `/admin/seller-applications` | Admin only; lists applications, defaulting to `pending`. Supports `application_status` (`pending`, `approved`, `rejected`, or `suspended`), `page`, and `page_size` (1–100). Returns applicant identity and application details for authorized review. |
| POST | `/admin/seller-applications/{application_id}/decision` | Admin only; accepts `decision` (`approve` or `reject`) and optional `reason`. Only pending applications can be decided, and an administrator cannot decide their own application. |
| GET | `/admin/categories` | Admin only; lists active and inactive categories. |
| POST | `/admin/categories` | Admin only; creates a category. |
| PATCH | `/admin/categories/{category_id}` | Admin only; updates category fields or activates/deactivates it. Categories are deactivated rather than hard-deleted so product references remain intact. |

Approving an application updates the profile and review fields, inserts a seller status-history event, grants the seller role with the administrator recorded as grantor, and writes an audit event in the request transaction. Rejecting records the status history and audit event without granting the seller role; any stale seller-role membership is removed. If any write fails, the request transaction rolls back. Seller self-approval is rejected. A seller becomes authorized only after the transaction commits and both the approved profile and seller role are present. These operations reuse the approved schema and do not require a migration.

Example decision body:

~~~json
{
  "decision": "approve",
  "reason": "Business information reviewed"
}
~~~

Category creation accepts `name`, `slug`, optional `description`, optional `parent_id`, `is_active`, and `sort_order`. Names and slugs are normalized and validated; parent categories must exist, active categories require active ancestors, and hierarchy cycles are rejected. Category creation and updates write audit events in the same transaction. There is no hard-delete endpoint.

Example category request:

~~~json
{
  "name": "Apparel",
  "slug": "apparel",
  "description": "Clothing and accessories",
  "parent_id": null,
  "is_active": true,
  "sort_order": 10
}
~~~

For a controlled seller-product test, register a dedicated customer through `/auth/register`, authenticate that customer, and submit an application through `/auth/register-seller`. An administrator reviews it through the admin endpoints above; do not assign the seller role manually. The administrator should create or activate an appropriate category, then the approved seller can use their own token with `POST /seller/products`. Use unique test email, SKU, and slug values, and archive test products through the seller endpoint when finished.

## Product catalog API

All paths below are prefixed with `/api/v1`.

| Method | Path | Access and behavior |
|---|---|---|
| GET | `/categories` | Public list of active categories, ordered by configured sort order and name. |
| GET | `/categories/{category_id}` | Public details for one active category. |
| GET | `/products` | Public paginated active products with search, filtering, sorting, category, images, and availability. |
| GET | `/products/{product_id}` | Public details only when the product is active, its category is active, its seller is approved, and inventory exists. |
| POST | `/seller/products` | Approved seller creates a draft product and its inventory record atomically. |
| GET | `/seller/products` | Approved seller lists only their products; optional `status`, `page`, and `page_size` filters. |
| GET | `/seller/products/{product_id}` | Approved seller retrieves only their own product. |
| PATCH | `/seller/products/{product_id}` | Updates category, SKU, slug, name, description, attributes, or price. Currency and seller ownership are immutable here. |
| PATCH | `/seller/products/{product_id}/status` | Publishes, returns to draft, or archives a product; archived products cannot be republished. |
| DELETE | `/seller/products/{product_id}` | Removes a product from sale by archiving it, preserving order references. |
| PATCH | `/seller/products/{product_id}/inventory` | Sets stock on hand; cannot set stock below reserved units. |
| GET/POST | `/seller/products/{product_id}/images` | Lists or adds image metadata for the seller's product. |
| PATCH/DELETE | `/seller/products/{product_id}/images/{image_id}` | Updates or removes image metadata belonging to the seller's product. |

Public product query parameters:

- `q`: name/description search using PostgreSQL full-text search.
- `category_id`: filter by category UUID.
- `currency`: `BDT` or `USD`.
- `min_price`, `max_price`: inclusive decimal bounds; a currency is required.
- `min_rating`: inclusive rating bound from `0` to `5`.
- `sort`: `relevance`, `price_asc`, `price_desc`, `rating`, or `newest`.
- `page`: starts at `1`; `page_size`: `1` to `100` (default `24`).

Price sorting also requires `currency`, so the API never compares BDT and USD values or converts between them. Example:

~~~text
GET /api/v1/products?q=linen%20shirt&currency=BDT&min_price=500.00&max_price=5000.00&sort=price_asc&page=1&page_size=24
~~~

Seller requests require `Authorization: Bearer <access_token>` and an approved seller account. Product ownership comes from the token's database-resolved user and seller profile; request bodies cannot select a seller ID. New products start as `draft`, and creation writes the product and its one inventory row in the same request transaction. Available quantity is calculated as `stock_on_hand - reserved_quantity`. Public responses expose only a seller's `public_name`, not account details or private product-management fields. Product attributes/descriptions are public catalog content and must not contain confidential information. A non-owned product returns `404`.

Example seller product request (the seller ID is intentionally absent):

~~~json
{
  "category_id": "00000000-0000-0000-0000-000000000000",
  "sku": "linen-shirt-01",
  "slug": "linen-shirt",
  "name": "Linen Shirt",
  "description": "A lightweight woven shirt.",
  "attributes": {"material": "linen"},
  "unit_price": "2400.00",
  "currency": "BDT",
  "stock_on_hand": 12
}
~~~

Image endpoints manage metadata and opaque object-storage keys. The storage provider, binary upload/presigned URL flow, and CDN are external configuration/integration work; this checkpoint does not upload or delete files in object storage. Product removal is archival; the service does not hard-delete products. An administrator must create or activate a category before sellers can use it for a product.

## Shopping cart API

All cart routes require a bearer token for an active account with the `customer` role. The service uses the user ID resolved from that token; callers cannot choose a customer ID, currency, product price, subtotal, or total.

| Method | Path | Access and behavior |
|---|---|---|
| GET | `/cart` | Returns the authenticated customer's existing active carts as separate currency entries. Optional `currency=BDT` or `currency=USD` filters the response. A read does not create a cart. |
| POST | `/cart/items` | Adds a product and quantity. Currency and current price are read from the product. Adding an existing product increments its quantity instead of creating a duplicate. |
| PATCH | `/cart/items/{item_id}` | Sets the exact quantity for an item in the authenticated customer's active cart. |
| DELETE | `/cart/items/{item_id}` | Removes one item owned by the authenticated customer. |
| DELETE | `/cart` | Clears active cart items. Optional `currency` clears one currency cart; omitting it clears both active currency carts. |

Quantities must be positive and cannot exceed the currently available inventory (`stock_on_hand - reserved_quantity`). Adds and quantity changes require an active product, active category, approved seller, and inventory row. The cart and inventory rows are locked during mutations to serialize concurrent operations; cart operations never change `reserved_quantity` or reserve stock. Stock can change after the request commits, so checkout must validate it again.

Each cart response includes current server-side product prices, item line totals, subtotal, and total. Cart total equals subtotal because seller-specific shipping is calculated at checkout. BDT and USD amounts are never combined or converted. Existing items that have become unavailable remain visible with `is_available: false` so the customer can remove them; their displayed price uses the current catalog price. These endpoints reuse the existing `carts` and `cart_items` tables and require no migration.

## Checkout and order management API

Checkout and order endpoints require a bearer token. Customer routes require the `customer` role; seller routes require a currently approved seller profile. IDs, ownership, status, prices, totals, and currency are validated by the backend.

| Method | Path | Access and behavior |
|---|---|---|
| GET | `/addresses` | Lists only the authenticated customer's saved shipping addresses. |
| POST | `/addresses` | Creates an owned address; setting it as default serializes changes per customer. |
| GET | `/checkout/shipping-options?cart_id={id}` | Lists active configured seller shipping methods for sellers represented in the customer's active cart. |
| POST | `/checkout/preview` | Revalidates cart, products, sellers, inventory, address ownership, and selected shipping methods; returns a non-binding server-priced quote. |
| POST | `/checkout` | Submits a cart with an address, one method per seller, and an idempotency key; returns the created order or the same order on retry. |
| GET | `/orders` | Lists only the authenticated customer's order history. |
| GET | `/orders/{order_id}` | Returns the customer's order, seller suborders, line snapshots, address snapshot, and safe payment-attempt status. |
| POST | `/orders/{order_id}/cancel` | Cancels only an unpaid pending order whose seller orders remain unfulfilled, releasing reservations atomically. |
| GET | `/seller/orders` | Lists only suborders owned by the approved seller. |
| GET | `/seller/orders/{seller_order_id}` | Returns an owned seller suborder; the shipping address is withheld until payment is verified. |
| PATCH | `/seller/orders/{seller_order_id}/fulfillment` | Records `shipped` or `delivered` transitions for an owned, paid seller order. Shipping requires carrier and tracking details. |

Checkout uses current catalog prices and the selected `seller_shipping_methods` configuration (`base_fee + per_item_fee × quantity`) separately for each seller. It rejects mixed BDT/USD carts; it never converts currency. The checkout transaction locks the customer, active cart and items, products, sellers/categories, inventory in product UUID order, address, and selected shipping methods. It rechecks available stock immediately before incrementing `reserved_quantity`, writes one parent order, one suborder per seller, immutable item and address snapshots, one reservation per item, one initial payment attempt, and status events, then converts the cart and removes its items. The request-scoped SQLAlchemy transaction commits or rolls back the entire operation.

`PINKANT_RESERVATION_TTL_MINUTES` configures reservation expiry and defaults to 20 minutes. A background worker checks once per minute and expires pending unpaid orders, releases reserved stock, and records status events; PostgreSQL row locks with `SKIP LOCKED` let multiple API workers share that work. Payment attempts are recorded as initiated; SSLCommerz is not called and an order is never marked paid by checkout. Seller fulfillment cannot advance until a future verified payment workflow marks the parent paid. Customer cancellation is limited to pending unpaid orders; refunds and post-payment cancellations are not implemented.

## Buyer–seller messaging API

Messaging requests require an authenticated account. Customers can start a conversation with an approved seller. The service reuses an existing open conversation for the same customer/seller pair, and a closed conversation does not block creating a new one. Sellers and customers can access only conversations in which their authenticated user is a participant; sellers also need a currently approved seller profile. Admin role alone does not bypass membership. Sender IDs and participant IDs are never accepted from request bodies.

| Method | Path | Access and behavior |
|---|---|---|
| POST | `/conversations` | Customer starts or reuses an open conversation using a seller profile ID and subject. |
| GET | `/conversations` | Lists only the caller's conversations with pagination and unread counts. |
| GET | `/conversations/{conversation_id}` | Returns safe conversation metadata and the caller's read state. |
| GET | `/conversations/{conversation_id}/messages` | Returns paginated message history in chronological order within each page. |
| POST | `/conversations/{conversation_id}/messages` | Sends a 1–4,000 character text message as the authenticated participant. |
| POST | `/conversations/{conversation_id}/read` | Updates the caller's `last_read_at`; unread counts use messages from other participants after that time. |

Messages and membership reuse the existing `conversations`, `conversation_participants`, and `messages` tables. The service serializes conversation creation on the customer row to avoid duplicate open customer/seller threads. Message writes lock the conversation, reject closed threads, update timestamps, and rely on the existing composite sender-participant foreign key. Redacted message bodies are returned as `[message removed]`; no account email or phone data is exposed in messaging responses. No schema migration or dependency was added for this checkpoint.

## Smart Shopping Assistant API

| Method | Path | Behavior |
|---|---|---|
| POST | `/assistant/recommendations` | Finds active, public, in-stock products within a BDT or USD budget, with optional multiple category and minimum-rating preferences. If no exact matches exist, returns within-budget preference alternatives or the lowest-price available options over budget, clearly labeled. |
| POST | `/assistant/compare` | Compares two to five public products with price, currency, rating, stock, category, public seller name, and catalog attributes. Cross-currency comparisons are rejected. |
| POST | `/assistant/alternatives` | Finds available products in the source product's category and currency, within a caller-selected price tolerance, excluding the source itself. |

The endpoints reuse public catalog visibility rules and return factual reasons based on current catalog prices, category names, review aggregates, and available inventory. No currency conversion, external AI service, private seller data, or schema changes are involved.

## Authentication and catalog test coverage

From `backend/` with the project virtual environment active:

~~~powershell
python -m unittest discover -s tests -v
python -m compileall -q app migrations tests
python -m pip check
~~~

Backend tests use isolated mocks and do not require PostgreSQL. They cover authentication, administrator seller decisions and category management, catalog search/filter query construction, inventory availability and consistency, seller ownership, publishing rules, image metadata ownership/validation, cart and checkout currency separation, current-price snapshots, multi-seller shipping totals, idempotency, reservations, cancellation, fulfillment aggregation/transitions, and route registration. Live seller product verification requires a confirmed approved seller and an active category in `eCommerce_UIU`; do not treat mocked tests or a failed database connection as live verification.

## Run backend tests

From `backend/` with the project virtual environment active:

~~~powershell
python -m unittest discover -s tests -v
python -m pip check
~~~

The automated tests mock database interactions and do not require PostgreSQL. The separate Checkpoint 3A live database integration was completed outside this unit-test suite.

## Environment and secrets

Keep local values in the ignored root .env file or in the process environment. Never commit real credentials, payment keys, database passwords, signing keys, or other secrets. Only non-secret values intended for browser use may use the VITE_ prefix.

## Prompt record

Development prompts are recorded in [docs/PROMPTS_LOG.md](docs/PROMPTS_LOG.md). The log records user-provided project prompts and decisions; no credentials were included.
