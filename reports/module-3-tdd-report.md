# EventHub Module 3 — Authentication & RBAC TDD Report

## TDD Cycle (`pytest`)

1. **RED**: Created `backend/tests/test_auth.py` prior to implementing `app.core.security`, `app.api.deps.auth`, `app.schemas.auth`, and `app.api.routes.auth`.
   - Result: Failed during collection (`ModuleNotFoundError: No module named 'app.api.deps'`, 1 error).
2. **GREEN**: Implemented environment-based JWT config (`JWT_SECRET_KEY`, `JWT_ALGORITHM`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`), bcrypt password hashing/verification, JWT creation/decoding, `RegisterRequest`/`LoginRequest`/`UserResponse`/`TokenResponse`, `get_current_user`, `require_roles`/`require_user`/`require_admin`, and `/api/auth/register`, `/api/auth/login`, `/api/auth/me`.
   - Result: `31 passed` in `11.78s`.
3. **REFACTOR**: Extracted `backend/app/services/auth.py` (`register_user_account`, `authenticate_user`) to keep route handlers thin, and added tests verifying public registration cannot self-escalate to `admin` and malformed non-integer `sub` JWT claims return `401`.
   - Result: `33 passed` in `8.25s` (plus `4 passed` in `frontend` Vitest).
