# EventHub Module 6 — Atomic Ticket Booking & Concurrency TDD Report

## TDD Cycle (`pytest`)

1. **RED**: Created `backend/tests/test_bookings.py` (`14` test cases) prior to implementing `app.schemas.booking`, `app.services.booking`, and `app.api.routes.bookings`.
   - Result: `13 failed, 1 passed` in `6.88s` (`404 Not Found` on `/api/events/{id}/book`).
2. **GREEN**: Implemented `BookingCreateRequest` (`StrictInt` >= 1), `BookingResponse`, `book_event_tickets` (atomic `UPDATE ... WHERE available_seats >= tickets AND event_datetime > now RETURNING ticket_price` + transactional `Booking` insert), and `POST /api/events/{event_id}/book` (`require_user`).
   - Result: `14 passed` in `6.24s`.
3. **REFACTOR**: Extracted `_raise_booking_rejection`, moved auth read-lock cleanup (`if db.in_transaction(): db.rollback()`) to the route boundary, and added a 6-thread sellout concurrency test to `0` remaining seats.
   - Complete suite result: `79 passed` in `22.25s` (backend `pytest`) and `4 passed` in `386ms` / total `7.02s` (frontend `vitest`).
