from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db.database import get_session
from app.db.models import UserRow
from app.schemas import LoginRequest, TokenResponse, UserResponse
from app.security import (
	create_access_token,
	verify_password,
	verify_unknown_user_password,
)


router = APIRouter(prefix="/auth", tags=["auth"])
_AUTH_CHALLENGE = {"WWW-Authenticate": "Bearer"}
_INVALID_CREDENTIALS = "Invalid authentication credentials"


@router.post("/login", response_model=TokenResponse)
def login(
	login_request: LoginRequest,
	session: Session = Depends(get_session, scope="function"),
) -> TokenResponse:
	user = session.scalar(
		select(UserRow).where(UserRow.username == login_request.username)
	)
	if user is None:
		verify_unknown_user_password(login_request.password)
		raise HTTPException(
			status_code=status.HTTP_401_UNAUTHORIZED,
			detail=_INVALID_CREDENTIALS,
			headers=_AUTH_CHALLENGE,
		)

	password_matches = verify_password(login_request.password, user.hashed_password)
	if not password_matches or not user.is_active:
		raise HTTPException(
			status_code=status.HTTP_401_UNAUTHORIZED,
			detail=_INVALID_CREDENTIALS,
			headers=_AUTH_CHALLENGE,
		)

	return TokenResponse(access_token=create_access_token(str(user.id)))


@router.get("/me", response_model=UserResponse)
def get_me(user: UserRow = Depends(get_current_user)) -> UserRow:
	return user
