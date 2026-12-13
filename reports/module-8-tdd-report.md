# EventHub Module 8 — Admin Seat Replenishment TDD Report

## TDD Cycle (`pytest`)

1. **RED**: Created `backend/tests/test_event_seats.py` (`13` test cases) prior to implementing `POST /api/events/{id}/add-seats`.
   - Result: `12 failed, 1 passed` in `6.43s`.
2. **GREEN**: Implemented `AddSeatsRequest` (`StrictInt` >= 1), `add_event_seats` (atomic `UPDATE events SET available_seats = available_seats + :seats WHERE id = :id RETURNING id` inside transaction), and `POST /api/events/{event_id}/add-seats` (`require_admin`).
   - Result: `13 passed` in `6.49s`.
3. **REFACTOR**: Extracted shared `release_read_transaction` into `backend/app/db/session.py` (reused by `bookings.py` and `events.py`) and added sold-out event replenishment + booking verification.
   - Complete suite result: `102 passed` in `29.01s` (backend `pytest`) and `4 passed` in `326ms` / total `5.63s` (frontend `vitest`).
