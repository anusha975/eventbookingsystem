# EventHub Module 2 — TDD & Schema Verification Report

## TDD Cycle (`pytest`)

1. **RED**: Created `backend/tests/test_models.py` and `backend/tests/test_migrations.py` prior to implementing `app.models` and Alembic config.
   - Result: Failed during collection (`ModuleNotFoundError: No module named 'app.models'`, 1 error).
2. **GREEN**: Implemented `User`, `Event`, `Booking`, `UserRole`, `BookingStatus`, `Base.metadata` naming conventions, `session_scope`, and Alembic `0001_initial_schema`.
   - Result: `19 passed` in `2.60s`.
3. **REFACTOR**: Extracted `TimestampMixin` (`backend/app/models/mixins.py`), set `path_separator = os` in `backend/alembic.ini` to remove Alembic deprecation warnings, and added schema-to-migration parity (`compare_metadata`), whitespace constraint, and `session_scope` transaction tests.
   - Result: `22 passed` in `2.65s` (plus `4 passed` in `frontend` Vitest).
