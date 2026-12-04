import os
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import Base, SessionLocal, engine
from app.db.models import UserRow
from app.security import hash_password


DEMO_USERS: tuple[tuple[str, Literal["admin", "viewer"], str], ...] = (
	("netpulse-admin", "admin", "DEMO_ADMIN_PASSWORD"),
	("netpulse-viewer", "viewer", "DEMO_VIEWER_PASSWORD"),
)


def _validate_password(password: str, variable: str) -> None:
	if not 12 <= len(password) <= 1024 or len(password.strip()) < 12 or password.startswith("replace-"):
		raise ValueError(
			f"Set {variable} locally to a non-placeholder password of 12-1024 characters."
		)


def load_passwords() -> dict[str, str]:
	load_dotenv(Path(__file__).resolve().parents[1] / ".env")
	passwords = {}
	for username, _role, variable in DEMO_USERS:
		password = os.getenv(variable, "")
		_validate_password(password, variable)
		passwords[username] = password
	return passwords


def seed_users(session: Session, passwords: dict[str, str]) -> tuple[int, int]:
	# Validate everything before staging any inserts; an invalid config must be atomic.
	for username, _role, variable in DEMO_USERS:
		password = passwords.get(username, "")
		_validate_password(password, variable)
	inserted = skipped = 0
	for username, role, _variable in DEMO_USERS:
		if session.scalar(select(UserRow.id).where(UserRow.username == username)) is not None:
			skipped += 1
			continue
		session.add(UserRow(
			username=username,
			hashed_password=hash_password(passwords[username]),
			role=role,
			is_active=True,
		))
		inserted += 1
	session.flush()
	return inserted, skipped


def main() -> None:
	try:
		passwords = load_passwords()
	except ValueError as error:
		raise SystemExit(str(error)) from None
	Base.metadata.create_all(bind=engine, tables=[UserRow.__table__])
	with SessionLocal.begin() as session:
		inserted, skipped = seed_users(session, passwords)
	print(f"Inserted: {inserted}; skipped: {skipped}")


if __name__ == "__main__":
	main()
