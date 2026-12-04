import secrets
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError

from app.config import JWT_ACCESS_TOKEN_EXPIRE_MINUTES, JWT_ALGORITHM, JWT_SECRET_KEY


_password_hash = PasswordHash.recommended()
_dummy_password_hash = _password_hash.hash(secrets.token_urlsafe(32))


def hash_password(password: str) -> str:
	return _password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
	try:
		return _password_hash.verify(password, hashed_password)
	except (PwdlibError, TypeError, ValueError):
		return False


def verify_unknown_user_password(password: str) -> None:
	verify_password(password, _dummy_password_hash)


def create_access_token(subject: str) -> str:
	now = datetime.now(timezone.utc)
	expires_at = now + timedelta(minutes=JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
	return jwt.encode(
		{"sub": subject, "iat": now, "exp": expires_at},
		JWT_SECRET_KEY,
		algorithm=JWT_ALGORITHM,
	)


def decode_access_token(token: str) -> dict[str, object]:
	return jwt.decode(
		token,
		JWT_SECRET_KEY,
		algorithms=[JWT_ALGORITHM],
		options={"require": ["sub", "iat", "exp"]},
	)
