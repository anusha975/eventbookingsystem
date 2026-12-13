# EventHub Module 4 — Event Management CRUD TDD Report

## TDD Cycle (`pytest`)

1. **RED**: Created `backend/tests/test_events.py` (`14` test cases) prior to implementing `app.schemas.event`, `app.services.event`, and `app.api.routes.events`.
   - Result: `14 failed` in `10.97s` (`404 Not Found` on `/api/events`).
2. **GREEN**: Implemented `EventCreate`/`EventUpdate`/`EventResponse`, `create_event`/`list_upcoming_events`/`update_event`/`delete_event`, and `/api/events` routes with `require_admin` protection on `POST`, `PUT`, and `DELETE`.
   - Result: `14 passed` in `6.32s`.
3. **REFACTOR**: Unified blank-text validators (`@field_validator("name", "venue", "category")`), extracted `_commit_event_or_conflict` in `backend/app/services/event.py`, and added free-event (`0.00`), naive UTC datetime, and decimal precision edge-case tests.
   - Complete suite result: `48 passed` in `13.20s` (backend `pytest`) and `4 passed` in `282ms` / total `13.30s` (frontend `vitest`).
