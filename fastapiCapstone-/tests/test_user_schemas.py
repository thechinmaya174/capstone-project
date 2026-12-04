from datetime import datetime, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.database import Base
from app.db.models import UserRow
from app.schemas import LoginRequest, TokenResponse, UserResponse


def test_username_is_uniquely_indexed(tmp_path):
	engine = create_engine(f"sqlite:///{(tmp_path / 'users.sqlite').as_posix()}")
	Base.metadata.create_all(bind=engine, tables=[UserRow.__table__])
	try:
		username_indexes = [
			index for index in inspect(engine).get_indexes("users")
			if index["column_names"] == ["username"]
		]
		assert any(index["unique"] for index in username_indexes)

		with Session(engine) as session:
			session.add(UserRow(username="viewer", hashed_password="stored-hash", role="viewer"))
			session.commit()
			stored_user = session.scalar(select(UserRow).where(UserRow.username == "viewer"))
			assert stored_user is not None
			assert stored_user.created_at.utcoffset().total_seconds() == 0

			session.add(UserRow(username="viewer", hashed_password="another-hash", role="admin"))
			with pytest.raises(IntegrityError):
				session.commit()
			session.rollback()

			session.add(UserRow(username="invalid-role", hashed_password="stored-hash", role="owner"))
			with pytest.raises(IntegrityError):
				session.commit()
			session.rollback()
	finally:
		engine.dispose()


def test_user_response_does_not_expose_password_hash():
	created_at = datetime(2026, 12, 4, tzinfo=timezone.utc)
	user = UserRow(
		id=1,
		username="viewer",
		hashed_password="sensitive-hash",
		role="viewer",
		is_active=True,
		created_at=created_at,
	)

	response = UserResponse.model_validate(user)

	assert response.model_dump() == {
		"id": 1,
		"username": "viewer",
		"role": "viewer",
		"is_active": True,
		"created_at": created_at,
	}
	assert "hashed_password" not in UserResponse.model_fields
	assert "hashed_password" not in UserResponse.model_json_schema()["properties"]
	assert "sensitive-hash" not in response.model_dump_json()


def test_authentication_schemas_validate_inputs_without_hash_fields():
	request = LoginRequest(username=" viewer ", password="test-password")
	assert request.username == "viewer"
	assert request.password == "test-password"

	with pytest.raises(ValidationError):
		LoginRequest(username="viewer", password="")

	token = TokenResponse(access_token="opaque-token")
	assert token.model_dump() == {
		"access_token": "opaque-token",
		"token_type": "bearer",
	}
	assert "hashed_password" not in TokenResponse.model_fields
