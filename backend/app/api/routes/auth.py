from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps.auth import get_current_user
from app.core.config import Settings, get_settings
from app.core.security import create_access_token
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.services.auth import authenticate_user, register_user_account

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
def register_user(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> User:
    """Register a new standard user with a bcrypt-hashed password."""
    return register_user_account(db, email=payload.email, password=payload.password)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate user and issue a JWT access token",
)
def login_user(
    payload: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Verify email and password and issue a signed JWT bearer token."""
    user = authenticate_user(db, email=payload.email, password=payload.password)
    token = create_access_token(
        subject=str(user.id),
        role=user.role,
        settings=settings,
    )
    return TokenResponse(access_token=token)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Return the currently authenticated user",
)
def read_current_user(current_user: User = Depends(get_current_user)) -> User:
    """Return profile details for the authenticated JWT bearer."""
    return current_user
