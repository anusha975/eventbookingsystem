# EventHub Module 11 — Comprehensive QA & Coverage Report

## 1. Test Execution Summary

| Suite | Command | Passed | Failed | Skipped | Coverage |
|---|---|---:|---:|---:|---|
| Backend (`pytest`) | `.\.venv\Scripts\pytest --cov=app --cov-report=term-missing` | 107 | 0 | 1 | **98%** (`675` stmts, `14` missed) |
| Frontend (`vitest`) | `npm run test:coverage` | 17 (5 files) | 0 | 0 | **88.14%** stmts/lines, **82.22%** branches, **82.05%** funcs |

### Real Temporary PostgreSQL Database Gap (Honest Disclosure)
- Checked host for PostgreSQL (`pg_ctl.exe`, `psql`, `localhost:5432`, Windows services, and Docker daemon). PostgreSQL is not installed on this Windows machine, port `5432` is closed, and Docker Desktop's Linux engine daemon is not running.
- As a result, `backend/tests/test_postgres_integration.py::test_full_workflow_against_real_postgresql` was **skipped** (`1 skipped`), not run against a live PostgreSQL server.
- To verify full end-to-end execution against a real persistent database without an in-memory database, `backend/tests/test_e2e_qa.py` provisions an Alembic-migrated file-backed WAL SQLite database (`tmp_path / "eventhub_qa.db"`) per test and exercises registration, login, admin event CRUD, duplicate `event_code`, search/filtering, booking, invalid ticket counts (`0`, `-2`, `1.5`, `2.0`), past events, sold-out events, booking history isolation, cancellation + seat restoration, unauthorized access (`401`/`403`), and 8-thread concurrent booking races.

---

## 2. Formatting, Linting & Type Checking

| Check | Command | Result |
|---|---|---|
| Backend Format | `.\.venv\Scripts\ruff format --check app tests` | Passed (`43` files formatted) |
| Backend Lint | `.\.venv\Scripts\ruff check app tests` | Passed (`All checks passed!`) |
| Backend Types | `.\.venv\Scripts\mypy app` | Passed (`Success: no issues found in 30 source files`) |
| Frontend Types | `npm run typecheck` (`tsc -b --noEmit`) | Passed (`0` errors) |
| Frontend Build | `npm run build` (`tsc -b && vite build`) | Passed (`55 modules transformed`, `4.69s`) |

---

## 3. Issues Caught & Fixed During QA Audit

1. **`mypy` type errors (3 fixed without weakening checks)**:
   - `app/api/deps/auth.py`: Guarded `payload.get("sub") is None` before `int(subject)`.
   - `app/api/routes/health.py`: Annotated `overall_status: Literal["ok", "degraded"]`.
   - `app/services/event.py`: Converted ORM `Event` models via `EventResponse.model_validate(item)` in `PaginatedEventsResponse`.
2. **`ruff` lint & formatting issues (65 fixed)**:
   - Converted `UserRole` and `BookingStatus` to `StrEnum`, used `datetime.UTC`, added `from None` in `except IntegrityError` handlers, sorted imports, and formatted 43 Python files.
3. **E2E test email domain & coverage timeout**:
   - `test_e2e_qa.py` initially hit `422` using reserved `.test` TLD with `email-validator`; updated test emails to `@example.com`.
   - `AdminDashboard.test.tsx` timed out at `5000ms` under V8 coverage instrumentation (`5309ms`); configured `testTimeout: 15000` in `frontend/vite.config.ts` while keeping all assertions intact.

---

## 4. Running Against a Real PostgreSQL Instance

Once PostgreSQL or Docker Desktop is running:

```powershell
docker run -d --name eventhub-pg -e POSTGRES_USER=eventhub -e POSTGRES_PASSWORD=eventhub_dev_pw -e POSTGRES_DB=eventhub -p 5432:5432 postgres:16-alpine
$env:TEST_POSTGRES_URL="postgresql+psycopg://eventhub:eventhub_dev_pw@localhost:5432/eventhub"
cd backend
.\.venv\Scripts\pytest tests/test_postgres_integration.py -v
```
