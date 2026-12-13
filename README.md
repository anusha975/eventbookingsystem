# EventHub — Event Ticket Booking System

EventHub is a full-stack Event Ticket Booking System built with **FastAPI**, **PostgreSQL / SQLAlchemy**, **Alembic**, and a responsive **React + Vite + Tailwind CSS** single-page application. The system follows a strict **Test-Driven Development (TDD)** workflow across 12 incremental modules, featuring JWT authentication, role-based access control (`user` and `admin`), multi-filter event search with SQL pagination, concurrency-safe atomic ticket reservations, transactional booking cancellations, and an admin management dashboard.

---

## Architecture & Monorepo Structure

```text
.
├── backend/                     # FastAPI REST API, SQLAlchemy 2.0 ORM, Alembic, Pytest suite
│   ├── alembic/                 # Database migration environment & revisions (0001_initial_schema.py)
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps/            # JWT auth & RBAC FastAPI dependencies (get_current_user, require_admin)
│   │   │   └── routes/          # HTTP routers: health, auth, events, bookings
│   │   ├── core/                # Pydantic Settings config & bcrypt/PyJWT security utilities
│   │   ├── db/                  # SQLAlchemy Base, naming conventions, session/engine management
│   │   ├── models/              # ORM models: User, Event, Booking, TimestampMixin
│   │   ├── schemas/             # Pydantic v2 request/response schemas & validation
│   │   ├── services/            # Transactional business logic & SQL queries
│   │   └── main.py              # FastAPI application factory & CORS middleware
│   ├── tests/                   # Unit, integration, concurrency, migration, and E2E QA tests
│   ├── .env.example             # Backend environment template (no hardcoded secrets)
│   ├── alembic.ini              # Alembic configuration
│   ├── pyproject.toml           # Pytest, Ruff, and Mypy configuration
│   └── requirements.txt         # Python dependencies
├── frontend/                    # React + TypeScript + Vite + Tailwind CSS SPA
│   ├── src/
│   │   ├── components/          # Navbar, Footer, EventCard, SearchBar, Filters, BookingModal, ConfirmDialog, NotificationBanner, States, ProtectedRoute
│   │   ├── context/             # AuthContext (JWT hydration, login, register, logout)
│   │   ├── pages/               # HomePage, RegisterPage, LoginPage, EventDetailsPage, MyBookingsPage, AdminDashboardPage
│   │   ├── services/            # Centralized apiClient & typed auth/events/bookings/health API modules
│   │   ├── types/               # TypeScript API contracts
│   │   └── __tests__/           # Vitest + React Testing Library integration & coverage tests
│   ├── .env.example             # Frontend environment template
│   ├── package.json
│   └── vite.config.ts           # Vite dev proxy + Vitest jsdom & v8 coverage config
├── prompts/                     # Original unmodified AI conversation exports
├── reports/                     # Per-module TDD verification & Module 11 QA reports
├── screenshots/                 # Real screenshots captured from the live running application
├── .gitignore
└── README.md
```

### Layered Request Flow
1. **Frontend SPA** sends requests through `frontend/src/services/apiClient.ts`, which injects `Authorization: Bearer <jwt>` when authenticated, handles `204 No Content`, normalizes `ApiError` messages, and triggers session logout on `401`.
2. **FastAPI Routers** validate payloads/query params with Pydantic v2 and enforce authentication/role dependencies (`require_user`, `require_admin`).
3. **Service Layer** executes SQLAlchemy Core/ORM queries and atomic conditional updates inside single database transactions (`db.commit()` / `db.rollback()`).
4. **Database Layer** enforces structural integrity via primary keys, foreign keys (`ON DELETE RESTRICT`), unique indexes, enums, and `CHECK` constraints managed by Alembic.

---

## Features

- **Authentication & RBAC**: User registration (`POST /api/auth/register`) with email normalization and `bcrypt` password hashing; JWT login (`POST /api/auth/login`); protected `/api/auth/me` hydration; role guards preventing non-admins from accessing admin endpoints or UI routes.
- **Event Discovery & Search**: Chronological upcoming events (`GET /api/events`), event detail lookup (`GET /api/events/{id}`), and optimized SQL search (`GET /api/events/search`) supporting case-insensitive partial `name` & `venue` matching, `category`, `start_date`/`end_date`, `min_price`/`max_price`, sorting (`event_datetime`, `ticket_price`, `name`, `available_seats`), and `page`/`page_size` pagination.
- **Concurrency-Safe Ticket Booking**: `POST /api/events/{id}/book` validates positive strict integer quantities (`StrictInt >= 1`), atomically decrements `available_seats` using conditional SQL `UPDATE ... WHERE available_seats >= tickets AND event_datetime > now RETURNING ticket_price`, snapshots `total_price`, and rolls back on errors.
- **Booking History & Cancellation**: `GET /api/bookings/me` returns only the authenticated user's bookings; `POST /api/bookings/{id}/cancel` verifies ownership (`403` for non-owners including admins), blocks cancellation after event start (`400`) or repeat cancellation (`409`), updates status to `cancelled`, and restores seats atomically in one transaction.
- **Admin Dashboard**: Protected `/admin` dashboard with client-side validation, delete confirmation dialogs (`ConfirmDialog`), dismissible status/error notifications (`NotificationBanner`), automatic listing refresh, and backend endpoints for creating, editing, deleting, and adding seats (`POST /api/events/{id}/add-seats`).

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Backend** | Python 3.13, FastAPI, Uvicorn, Pydantic v2 & `pydantic-settings`, SQLAlchemy 2.1, Alembic, `psycopg[binary]`, `bcrypt`, `PyJWT`, `email-validator` |
| **Database** | PostgreSQL (production target, Alembic DDL & `psycopg` driver) |
| **Frontend** | React 18, TypeScript 5, Vite 6, React Router DOM 6, Tailwind CSS 3 |
| **QA & Testing** | Pytest, `pytest-cov`, HTTPX `TestClient`, Ruff, Mypy, Vitest, `@vitest/coverage-v8`, React Testing Library, `jsdom` |

---

## Database Schema

Defined in [backend/app/models/](file:///c:/Users/DELL/OneDrive/Desktop/event%20ticket%20booking%20system/backend/app/models/__init__.py) and migrated by [0001_initial_schema.py](file:///c:/Users/DELL/OneDrive/Desktop/event%20ticket%20booking%20system/backend/alembic/versions/0001_initial_schema.py):

| Table | Key Columns | Constraints & Indexes |
|---|---|---|
| `users` | `id` (PK), `email`, `hashed_password`, `role` (`user` \| `admin`), `created_at`, `updated_at` | Unique index `ix_users_email`; `CHECK (length(trim(email)) > 0)`; `user_role` enum |
| `events` | `id` (PK), `event_code`, `name`, `venue`, `category`, `event_datetime`, `ticket_price` (`Numeric(10,2)`), `available_seats`, `created_at`, `updated_at` | Unique index `ix_events_event_code`; indexes on `name`, `category`, `event_datetime`, and composite `ix_events_category_datetime`; `CHECK`s: non-empty `event_code`, `ticket_price >= 0`, `available_seats >= 0` |
| `bookings` | `id` (PK), `user_id` (FK → `users.id`), `event_id` (FK → `events.id`), `tickets`, `total_price` (`Numeric(10,2)`), `booking_datetime`, `status` (`confirmed` \| `cancelled`), `created_at`, `updated_at` | FKs with `ON DELETE RESTRICT`; indexes on `user_id`, `event_id`, `booking_datetime`, `status`, and composite `ix_bookings_user_event`; `CHECK`s: `tickets > 0`, `total_price >= 0`, `booking_status` enum |

---

## API Endpoints

| Method | Endpoint | Auth / Role | Purpose & Key Responses |
|---|---|---|---|
| `GET` | `/health`, `/api/v1/health` | Public | Service & database connectivity check (`200`) |
| `POST` | `/api/auth/register` | Public | Register standard user with bcrypt hash (`201`, `409` duplicate email, `422` validation) |
| `POST` | `/api/auth/login` | Public | Authenticate & issue Bearer JWT (`200`, `401` invalid credentials) |
| `GET` | `/api/auth/me` | Authenticated | Return current user profile (`200`, `401`) |
| `GET` | `/api/events` | Public | List upcoming events ordered chronologically, optional `category` filter (`200`) |
| `GET` | `/api/events/search` | Public | Search upcoming events (`name`, `venue`, `category`, `start_date`, `end_date`, `min_price`, `max_price`, `sort_by`, `sort_order`, `page`, `page_size`) (`200`, `422`) |
| `GET` | `/api/events/{event_id}` | Public | Fetch single event details (`200`, `404`) |
| `POST` | `/api/events` | Admin | Create event (`201`, `401`, `403`, `409` duplicate `event_code`, `422`) |
| `PUT` | `/api/events/{event_id}` | Admin | Update event (`200`, `401`, `403`, `404`, `409`, `422`) |
| `DELETE` | `/api/events/{event_id}` | Admin | Delete unbooked event (`204`, `401`, `403`, `404`, `409` if bookings exist) |
| `POST` | `/api/events/{event_id}/add-seats` | Admin | Atomically add positive integer seats `{"seats": 50}` (`200`, `401`, `403`, `404`, `422`) |
| `POST` | `/api/events/{event_id}/book` | Authenticated | Atomically book tickets `{"tickets": 2}` (`201`, `400` past event, `401`, `404`, `409` insufficient seats, `422`) |
| `GET` | `/api/bookings/me` | Authenticated | List only caller's bookings with event summaries (`200`, `401`) |
| `POST` | `/api/bookings/{booking_id}/cancel` | Owner | Cancel confirmed booking before event start & restore seats (`200`, `400` started, `401`, `403` non-owner, `404`, `409` already cancelled) |

---

## Prerequisites & Local Setup

### Prerequisites
- **Python 3.11+** (verified with Python `3.13.9`)
- **Node.js 20+ & npm** (verified with Node `v22.16.0`, npm `11.4.2`)
- **PostgreSQL 15+** (or Docker Desktop running `postgres:16-alpine`)

### 1. PostgreSQL Setup

Create a PostgreSQL database (or start one via Docker):
```powershell
docker run -d --name eventhub-pg -e POSTGRES_USER=<db_user> -e POSTGRES_PASSWORD=<db_password> -e POSTGRES_DB=eventhub -p 5432:5432 postgres:16-alpine
```

### 2. Backend Setup & Environment Variables

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` with your local PostgreSQL URL and a strong random `JWT_SECRET_KEY`:
```ini
DATABASE_URL=postgresql+psycopg://<db_user>:<db_password>@localhost:5432/eventhub
JWT_SECRET_KEY=<your-32-plus-char-random-secret>
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30
```

Run Alembic migrations and start the API server:
```powershell
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

> **Note:** Public registration (`POST /api/auth/register`) always assigns `role="user"`. To promote an initial admin account in PostgreSQL, run:
> `UPDATE users SET role = 'admin' WHERE email = '<admin-email>';`

### 3. Frontend Setup & Running the SPA

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` and `/health` requests to `http://localhost:8000`.

> **Windows host note:** If `TEMP`/`TMP` or `npm config get cache` points to a drive with 0 bytes free (as observed on `D:\` on the development host), set valid `C:` paths in your shell before running `pip`, `npm`, or `vitest`:
> ```powershell
> $env:TEMP="$env:LOCALAPPDATA\Temp"; $env:TMP="$env:LOCALAPPDATA\Temp"; $env:npm_config_cache="$env:LOCALAPPDATA\npm-cache"
> ```

---

## Alembic Migration Commands

Run inside `backend/` with `backend/.env` configured:
```powershell
.\.venv\Scripts\alembic current                 # Show current DB revision
.\.venv\Scripts\alembic history                 # Show migration history
.\.venv\Scripts\alembic upgrade head --sql      # Preview PostgreSQL DDL offline
.\.venv\Scripts\alembic upgrade head            # Apply migrations to PostgreSQL
.\.venv\Scripts\alembic downgrade -1            # Roll back latest revision
.\.venv\Scripts\alembic downgrade base          # Roll back all tables and enum types
```

---

## Test, Lint, Type-Check & Coverage Commands

```powershell
# Backend formatting, linting, type checking, and test coverage
cd backend
.\.venv\Scripts\ruff format --check app tests
.\.venv\Scripts\ruff check app tests
.\.venv\Scripts\mypy app
.\.venv\Scripts\pytest --cov=app --cov-report=term-missing

# Optional live PostgreSQL E2E verification (requires running PostgreSQL instance)
$env:TEST_POSTGRES_URL="postgresql+psycopg://<db_user>:<db_password>@localhost:5432/eventhub"
.\.venv\Scripts\pytest tests/test_postgres_integration.py -v

# Frontend type checking, coverage, and production build
cd ..\frontend
npm run typecheck
npm run test:coverage
npm run build
```

---

---

## Production Deployment (Render + Vercel)

> **Deployment Status:** Configuration files (`render.yaml`, `frontend/vercel.json`, `backend/Procfile`, `backend/scripts/verify_deployment.py`) and production hardening (`postgres://` → `postgresql+psycopg://` normalization, comma-separated `CORS_ORIGINS` parsing, and sanitized `500`/`503` JSON error handlers in `APP_ENV=production`) are implemented and tested. Live deployment has not been executed from this machine because no Vercel or Render CLI/accounts are signed in locally.

### 1. Deploy Backend & Managed PostgreSQL to Render
1. Push the repository to GitHub.
2. In the Render Dashboard, choose **New + → Blueprint** and select this repository. Render reads [render.yaml](render.yaml) to provision:
   - **`eventhub-db`**: Managed PostgreSQL database.
   - **`eventhub-api`**: Python Web Service (`rootDir: backend`, `preDeployCommand: alembic upgrade head`, `startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT`, `healthCheckPath: /health`).
3. Render automatically populates `DATABASE_URL` from `eventhub-db` and generates `JWT_SECRET_KEY`.
4. Set `CORS_ORIGINS` to your deployed Vercel origin (e.g., `https://<your-app>.vercel.app`), without trailing slashes.

### 2. Deploy React Frontend to Vercel
1. In the Vercel Dashboard (or via Vercel CLI `vercel --prod` after `vercel login`), import this repository with **Root Directory** set to `frontend`.
2. Vercel reads [frontend/vercel.json](frontend/vercel.json) (`npm run build`, `dist` output, and SPA fallback rewrite to `/index.html`).
3. Add the environment variable:
   - `VITE_API_BASE_URL=https://<your-render-service>.onrender.com`
   - `VITE_APP_NAME=EventHub`
4. Deploy and copy your live Vercel URL back into Render's `CORS_ORIGINS` env var.

### 3. Verify the Live Deployment
Run the included end-to-end smoke check against your live URLs (checks `/health`, CORS headers, registration, login, event listing, search, booking, history, and cancellation):
```powershell
cd backend
.\.venv\Scripts\python scripts\verify_deployment.py --backend-url https://<your-render-service>.onrender.com --frontend-url https://<your-app>.vercel.app
```

---

## Actual Test & Coverage Report

Latest observed verification results (documented in full in [reports/module-11-qa-report.md](reports/module-11-qa-report.md)):

| Check | Command | Result |
|---|---|---|
| Backend Format (`ruff format --check`) | `.\.venv\Scripts\ruff format --check app tests` | **Passed** (`43 files already formatted`) |
| Backend Lint (`ruff check`) | `.\.venv\Scripts\ruff check app tests` | **Passed** (`All checks passed!`) |
| Backend Type Check (`mypy`) | `.\.venv\Scripts\mypy app` | **Passed** (`Success: no issues found in 30 source files`) |
| Backend Tests & Coverage (`pytest`) | `.\.venv\Scripts\pytest --cov=app --cov-report=term-missing` | **107 passed, 1 skipped** in `62.98s` · **98% statement coverage** (`675` stmts, `14` missed) |
| Frontend Type Check (`tsc -b --noEmit`) | `npm run typecheck` | **Passed** (`0` errors) |
| Frontend Tests & Coverage (`vitest`) | `npm run test:coverage` | **5 files / 17 tests passed** in `14.69s` · **88.14%** stmts/lines, **82.22%** branches, **82.05%** funcs |
| Frontend Build (`vite build`) | `npm run build` | **Passed** (`55 modules transformed`, `4.69s`) |

- **Live PostgreSQL Disclosure**: On the assessment host, PostgreSQL was not installed (`pg_ctl.exe` absent, port `5432` closed) and the Docker Desktop Linux engine daemon was not running, so `backend/tests/test_postgres_integration.py` was **skipped** (`1 skipped`). Full end-to-end persistence and multi-threaded concurrency tests in `backend/tests/test_e2e_qa.py`, `backend/tests/test_bookings.py`, `backend/tests/test_booking_management.py`, and `backend/tests/test_event_seats.py` ran against Alembic-migrated file-backed WAL SQLite databases, and PostgreSQL DDL compilation was verified offline via `alembic upgrade head --sql`.

---

## Screenshots

Captured from the live running FastAPI (`uvicorn` on port `8000`) + React (`vite` on port `5173`) application:

### 1. Home & Upcoming Events Dashboard
![Home and Upcoming Events Dashboard](screenshots/01-home-events.png)

### 2. Event Details View
![Event Details View](screenshots/02-event-details.png)

### 3. Sign In Page
![Sign In Page](screenshots/03-login.png)

### 4. Authenticated My Bookings & Cancellation View
![My Bookings View](screenshots/04-my-bookings.png)

### 5. Admin Dashboard (Create, Edit, Delete, Add Seats)
![Admin Dashboard](screenshots/05-admin-dashboard.png)

---

## My AI Usage

- **AI Tools Used**:
  - **Google Antigravity** (agentic IDE session preserved in `prompts/antigravity-session-9961ab05.jsonl`): Used across Modules 1–12 to scaffold the monorepo, write RED-phase tests before implementation, implement FastAPI endpoints/SQLAlchemy models/Alembic migrations/React SPA components, run `pytest`/`vitest`/`ruff`/`mypy`, and capture live browser screenshots.
  - **ChatGPT**: Used externally by the author for initial architecture brainstorming and module prompt planning prior to running implementation in Google Antigravity *(if applicable, add your unmodified ChatGPT export file into `prompts/` and note any specific ChatGPT prompts you used)*.
- **How AI Helped**:
  - Accelerated strict RED-GREEN-REFACTOR test-first iteration across 107 backend tests and 17 frontend tests.
  - Identified subtle concurrency & validation edge cases early: using `StrictInt` so decimal floats like `2.0` are rejected in JSON booking/seat payloads; ending read transactions from `get_current_user` before atomic conditional `UPDATE ... RETURNING` writes; using `EXISTS` in `cancel_user_booking` so cancellation after event start and duplicate cancellations are atomically rejected; and escaping `%`/`_` wildcards in `ILIKE` search filters.
- **What I Reviewed & Changed Manually**:
  - Verified that no database credentials or JWT secrets are hardcoded in `backend/app/core/config.py`, `alembic.ini`, or `.env.example` templates.
  - Reviewed and ran `mypy`, `ruff`, `pytest --cov`, and `vitest --coverage` outputs directly, fixing 3 real `mypy` type mismatches (`auth.py` `sub is None` guard, `health.py` `Literal` status typing, `event.py` `EventResponse.model_validate`), converting enums to `StrEnum`, fixing `AdminDashboardPage` stale alert clearing, and adjusting Vitest `testTimeout` for V8 coverage runs without weakening assertions.
  - Verified live UI behavior and inspected all 5 screenshots captured from the running FastAPI + Vite servers.
- **Limitations & Honest Reflections**:
  - **PostgreSQL Host Environment**: Because PostgreSQL and Docker Desktop's engine were not running on this Windows machine, the PostgreSQL integration suite (`test_postgres_integration.py`) could not execute live and remains opt-in via `TEST_POSTGRES_URL`.
  - **Windows Temp/Cache Constraints**: Drive `D:` had `0 GB` free, requiring `TEMP`/`TMP`, `PIP_CACHE_DIR`, and `npm_config_cache` overrides to `C:` for package installs and Vitest runs.
  - **ChatGPT Export Boundary**: External ChatGPT transcripts live outside the local filesystem and must be exported manually into `prompts/` rather than reconstructed from memory.
  - **Takeaway**: Pairing strict TDD with static type checking (`mypy`, `tsc`) and real multi-threaded database tests prevented subtle race conditions and schema drift that manual testing alone would miss.

---

## Git History & Submission Instructions

### 1. Preserve Exports & Review Git Status
Before committing, ensure any external ChatGPT export is placed in `prompts/` (alongside [antigravity-session-9961ab05.jsonl](prompts/antigravity-session-9961ab05.jsonl)) and verify no `.env` or secret files appear in `git status`:
```powershell
git status
```

### 2. Commit with Required `Co-authored-by` Trailer
If `master` has not been committed yet (or for any AI-assisted commit), include the `Co-authored-by` trailer:
```powershell
git add .gitignore README.md backend frontend prompts reports screenshots
git commit -m "feat(eventhub): complete EventHub Modules 1-12 with TDD, QA, and docs" -m "Co-authored-by: Antigravity <noreply@google.com>"
```
Verify commit history and trailers with:
```powershell
git log -n 5 --stat
```

### 3. Submit via Public GitHub Repository or Git Bundle

**Option A — Push to a public GitHub repository:**
```powershell
git branch -M main
git remote add origin https://github.com/<your-username>/eventhub-booking-system.git
git push -u origin main
```

**Option B — Create and verify a self-contained Git bundle:**
```powershell
git bundle create eventhub-submission.bundle --all
git bundle verify eventhub-submission.bundle
```
