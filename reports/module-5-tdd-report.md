# EventHub Module 5 — Event Search, Filtering, Sorting & Pagination TDD Report

## TDD Cycle (`pytest`)

1. **RED**: Created `backend/tests/test_event_search.py` (`15` test cases) prior to implementing `GET /api/events/search`.
   - Result: `15 failed` in `2.47s` (`405 Method Not Allowed`).
2. **GREEN**: Implemented `EventSearchParams` (range validation and UTC normalization), `PaginatedEventsResponse`, `_escape_like_term`, `_build_search_conditions`, `search_upcoming_events` (SQL `COUNT` + `LIMIT/OFFSET` + short-circuit when `total == 0` or `offset >= total`), and `GET /api/events/search`.
   - Result: `15 passed` in `2.53s`.
3. **REFACTOR**: Unified partial-text `ilike` filter building across `name` and `venue`, and added `available_seats` sorting and past-only date range edge-case tests.
   - Complete suite result: `64 passed` in `14.15s` (backend `pytest`) and `4 passed` in `383ms` / total `5.95s` (frontend `vitest`).
