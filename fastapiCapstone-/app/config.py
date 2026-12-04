import os
import secrets
from pathlib import Path

from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().parents[1] / ".env")

_configured_jwt_secret = os.getenv("JWT_SECRET_KEY")
JWT_SECRET_KEY = (
	_configured_jwt_secret.strip()
	if _configured_jwt_secret and _configured_jwt_secret.strip()
	else secrets.token_urlsafe(32)
)
JWT_ALGORITHM = "HS256"
JWT_ACCESS_TOKEN_EXPIRE_MINUTES = 30

_DEFAULT_CORS_ORIGINS = (
	"http://localhost:5173",
	"http://127.0.0.1:5173",
)
_configured_origins = os.getenv("CORS_ORIGINS")
CORS_ORIGINS = tuple(
	origin.strip()
	for origin in (
		_configured_origins.split(",")
		if _configured_origins is not None
		else _DEFAULT_CORS_ORIGINS
	)
	if origin.strip()
)
if "*" in CORS_ORIGINS:
	raise ValueError("CORS_ORIGINS must not include a wildcard origin")
