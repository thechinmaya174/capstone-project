from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app import main
from app import config
from app.db import database
from app.db.models import AlertRow, DeviceRow, UserRow
from app.security import create_access_token, decode_access_token, hash_password


PASSWORD = "correct horse battery staple"


@pytest.fixture
def auth_client(sqlite_engine, monkeypatch) -> Iterator[TestClient]:
	monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=sqlite_engine))
	monkeypatch.setattr(main, "engine", sqlite_engine)
	with TestClient(main.app) as client:
		yield client


def create_user(
	engine,
	*,
	username: str = "test-user",
	password: str = PASSWORD,
	role: str = "viewer",
	is_active: bool = True,
	hashed_password: str | None = None,
) -> UserRow:
	with Session(engine, expire_on_commit=False) as session, session.begin():
		user = UserRow(
			username=username,
			hashed_password=hashed_password or hash_password(password),
			role=role,
			is_active=is_active,
		)
		session.add(user)
		session.flush()
		return user


def bearer(token: str) -> dict[str, str]:
	return {"Authorization": f"Bearer {token}"}


def assert_unauthorized(response) -> None:
	assert response.status_code == 401
	assert response.json() == {"detail": "Invalid authentication credentials"}
	assert response.headers["WWW-Authenticate"] == "Bearer"


def test_login_and_me_return_safe_profile(auth_client, sqlite_engine):
	user = create_user(sqlite_engine, role="admin")

	response = auth_client.post(
		"/auth/login",
		json={"username": user.username, "password": PASSWORD},
	)
	assert response.status_code == 200
	token = response.json()["access_token"]
	assert response.json()["token_type"] == "bearer"
	claims = decode_access_token(token)
	assert round(claims["exp"] - claims["iat"]) == 30 * 60

	profile = auth_client.get("/auth/me", headers=bearer(token))
	assert profile.status_code == 200
	assert profile.json() == {
		"id": user.id,
		"username": user.username,
		"role": "admin",
		"is_active": True,
		"created_at": user.created_at.isoformat().replace("+00:00", "Z"),
	}
	assert "hashed_password" not in profile.text
	assert user.hashed_password not in profile.text


def test_invalid_login_is_generic_and_never_echoes_password(
	auth_client, sqlite_engine, caplog
):
	create_user(sqlite_engine)
	secret = "incorrect-password-do-not-return"

	wrong_password = auth_client.post(
		"/auth/login", json={"username": "test-user", "password": secret}
	)
	unknown_user = auth_client.post(
		"/auth/login", json={"username": "unknown", "password": secret}
	)

	assert_unauthorized(wrong_password)
	assert wrong_password.json() == unknown_user.json()
	assert secret not in wrong_password.text
	assert secret not in unknown_user.text
	assert secret not in caplog.text

	malformed_hash = create_user(
		sqlite_engine,
		username="malformed",
		hashed_password="not-a-valid-password-hash",
	)
	response = auth_client.post(
		"/auth/login",
		json={"username": malformed_hash.username, "password": PASSWORD},
	)
	assert_unauthorized(response)
	assert "not-a-valid-password-hash" not in response.text


def test_missing_expired_tampered_and_wrong_algorithm_tokens_are_rejected(
	auth_client, sqlite_engine
):
	create_user(sqlite_engine)
	now = datetime.now(timezone.utc)
	expired = jwt.encode(
		{"sub": "1", "iat": now - timedelta(hours=1), "exp": now - timedelta(minutes=1)},
		config.JWT_SECRET_KEY,
		algorithm="HS256",
	)
	missing_claim = jwt.encode(
		{"sub": "1", "exp": now + timedelta(minutes=5)},
		config.JWT_SECRET_KEY,
		algorithm="HS256",
	)
	wrong_algorithm = jwt.encode(
		{"sub": "1", "iat": now, "exp": now + timedelta(minutes=5)},
		"a" * 48,
		algorithm="HS384",
	)
	valid = create_access_token("1")
	tampered = valid[:-1] + ("a" if valid[-1] != "a" else "b")

	assert_unauthorized(auth_client.get("/auth/me"))
	for token in (expired, missing_claim, wrong_algorithm, "not-a-token", tampered):
		assert_unauthorized(auth_client.get("/auth/me", headers=bearer(token)))


def test_inactive_and_deleted_users_cannot_use_existing_tokens(
	auth_client, sqlite_engine
):
	user = create_user(sqlite_engine, is_active=True)
	token = create_access_token(str(user.id))

	with Session(sqlite_engine) as session, session.begin():
		session.get(UserRow, user.id).is_active = False
	assert_unauthorized(auth_client.get("/auth/me", headers=bearer(token)))
	assert_unauthorized(
		auth_client.post(
			"/auth/login",
			json={"username": user.username, "password": PASSWORD},
		)
	)

	with Session(sqlite_engine) as session, session.begin():
		session.delete(session.get(UserRow, user.id))
	assert_unauthorized(auth_client.get("/auth/me", headers=bearer(token)))


def test_public_routes_and_protected_route_matrix(auth_client):
	assert auth_client.get("/health").status_code == 200
	assert auth_client.get("/docs").status_code == 200
	assert auth_client.get("/openapi.json").status_code == 200

	protected = [
		("GET", "/devices"),
		("GET", "/devices/summary"),
		("GET", "/devices/missing"),
		("GET", "/devices/missing/probe"),
		("GET", "/alerts"),
		("GET", "/analytics/devices"),
		("POST", "/devices"),
		("PATCH", "/devices/missing/status"),
	]
	for method, path in protected:
		response = auth_client.request(method, path, json={})
		assert_unauthorized(response)


def test_admin_can_create_and_update_devices(auth_client, sqlite_engine):
	user = create_user(sqlite_engine, role="admin")
	token_response = auth_client.post(
		"/auth/login", json={"username": user.username, "password": PASSWORD}
	)
	headers = bearer(token_response.json()["access_token"])
	device = {
		"device_id": "router-01",
		"name": "Main router",
		"device_type": "router",
		"ip_address": "192.0.2.1",
	}

	created = auth_client.post("/devices", json=device, headers=headers)
	assert created.status_code == 201
	assert created.json() == {**device, "status": "online"}
	updated = auth_client.patch(
		"/devices/router-01/status",
		json={"status": "offline"},
		headers=headers,
	)
	assert updated.status_code == 200
	assert updated.json()["status"] == "offline"
	with Session(sqlite_engine) as session:
		assert session.get(DeviceRow, "router-01").status == "offline"
		assert len(session.scalars(select(AlertRow)).all()) == 1


def test_authorization_uses_current_database_role(auth_client, sqlite_engine):
	user = create_user(sqlite_engine, role="admin")
	token_response = auth_client.post(
		"/auth/login", json={"username": user.username, "password": PASSWORD}
	)
	headers = bearer(token_response.json()["access_token"])
	device = {
		"device_id": "router-role-check",
		"name": "Role check",
		"device_type": "router",
		"ip_address": "192.0.2.3",
	}

	with Session(sqlite_engine) as session, session.begin():
		session.get(UserRow, user.id).role = "viewer"
	assert auth_client.post("/devices", json=device, headers=headers).status_code == 403

	with Session(sqlite_engine) as session, session.begin():
		session.get(UserRow, user.id).role = "admin"
	assert auth_client.post("/devices", json=device, headers=headers).status_code == 201


def test_viewer_reads_but_cannot_write_and_probe_has_no_side_effects(
	auth_client, sqlite_engine
):
	user = create_user(sqlite_engine, role="viewer")
	with Session(sqlite_engine) as session, session.begin():
		session.add(
			DeviceRow(
				device_id="router-01",
				name="Main router",
				device_type="router",
				ip_address="192.0.2.1",
				status="online",
			)
		)
	token_response = auth_client.post(
		"/auth/login", json={"username": user.username, "password": PASSWORD}
	)
	headers = bearer(token_response.json()["access_token"])

	for path in (
		"/devices",
		"/devices/summary",
		"/devices/router-01",
		"/devices/router-01/probe",
		"/alerts",
		"/analytics/devices",
	):
		assert auth_client.get(path, headers=headers).status_code == 200

	device = {
		"device_id": "router-02",
		"name": "Second router",
		"device_type": "router",
		"ip_address": "192.0.2.2",
	}
	created = auth_client.post("/devices", json=device, headers=headers)
	updated = auth_client.patch(
		"/devices/router-01/status",
		json={"status": "offline"},
		headers=headers,
	)
	assert created.status_code == 403
	assert updated.status_code == 403
	with Session(sqlite_engine) as session:
		assert session.get(DeviceRow, "router-01").status == "online"
		assert session.get(DeviceRow, "router-02") is None
		assert session.scalars(select(AlertRow)).all() == []


def test_validation_cors_security_headers_and_password_redaction(auth_client):
	password = "validation-password-must-not-leak"
	invalid_password = auth_client.post(
		"/auth/login",
		json={"username": "viewer", "password": password * 40},
	)
	assert invalid_password.status_code == 422
	assert password not in invalid_password.text
	malformed_secret = "malformed-json-password-must-not-leak"
	malformed_json = auth_client.post(
		"/auth/login",
		content=f'{{"username":"viewer","password":"{malformed_secret}"',
		headers={"Content-Type": "application/json"},
	)
	assert malformed_json.status_code == 422
	assert malformed_secret not in malformed_json.text

	response = auth_client.get(
		"/health",
		headers={"Origin": "http://localhost:5173"},
	)
	assert response.status_code == 200
	assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
	assert response.headers["X-Content-Type-Options"] == "nosniff"
	assert response.headers["X-Frame-Options"] == "DENY"
	assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"

	preflight = auth_client.options(
		"/devices",
		headers={
			"Origin": "http://127.0.0.1:5173",
			"Access-Control-Request-Method": "PATCH",
			"Access-Control-Request-Headers": "authorization,content-type,x-request-id",
		},
	)
	assert preflight.status_code == 200
	assert preflight.headers["Access-Control-Allow-Origin"] == "http://127.0.0.1:5173"
	assert {"GET", "POST", "PATCH"}.issubset(
		set(preflight.headers["Access-Control-Allow-Methods"].split(", "))
	)
	assert preflight.headers["X-Content-Type-Options"] == "nosniff"
	assert "authorization" in preflight.headers["Access-Control-Allow-Headers"].lower()

	disallowed = auth_client.get(
		"/health", headers={"Origin": "https://untrusted.example"}
	)
	assert disallowed.status_code == 200
	assert "Access-Control-Allow-Origin" not in disallowed.headers


def test_device_id_and_search_validation(auth_client, sqlite_engine):
	user = create_user(sqlite_engine, role="admin")
	token_response = auth_client.post(
		"/auth/login", json={"username": user.username, "password": PASSWORD}
	)
	headers = bearer(token_response.json()["access_token"])
	device = {
		"device_id": "d" * 129,
		"name": "Device",
		"device_type": "router",
		"ip_address": "192.0.2.1",
	}

	assert auth_client.post("/devices", json=device, headers=headers).status_code == 422
	assert auth_client.get(
		"/devices", params={"search": "s" * 129}, headers=headers
	).status_code == 422


def test_existing_long_device_ids_remain_readable(auth_client, sqlite_engine):
	user = create_user(sqlite_engine, role="viewer")
	device_id = "legacy-" + "d" * 128
	with Session(sqlite_engine) as session, session.begin():
		session.add(
			DeviceRow(
				device_id=device_id,
				name="Legacy device",
				device_type="router",
				ip_address="192.0.2.4",
				status="online",
			)
		)
	token_response = auth_client.post(
		"/auth/login", json={"username": user.username, "password": PASSWORD}
	)

	response = auth_client.get(
		f"/devices/{device_id}",
		headers=bearer(token_response.json()["access_token"]),
	)
	assert response.status_code == 200
	assert response.json()["device_id"] == device_id


@pytest.mark.parametrize("missing", ["sub", "iat", "exp"])
def test_each_required_token_claim_is_enforced(auth_client, sqlite_engine, missing):
	user = create_user(sqlite_engine)
	now = datetime.now(timezone.utc)
	claims = {"sub": str(user.id), "iat": now, "exp": now + timedelta(minutes=5)}
	del claims[missing]
	token = jwt.encode(claims, config.JWT_SECRET_KEY, algorithm="HS256")
	assert_unauthorized(auth_client.get("/auth/me", headers=bearer(token)))


def test_unknown_user_uses_dummy_verification(auth_client, monkeypatch):
	calls = []
	monkeypatch.setattr("app.routes.auth.verify_unknown_user_password", lambda _password: calls.append(True))
	response = auth_client.post("/auth/login", json={"username": "not-registered", "password": PASSWORD})
	assert_unauthorized(response)
	assert calls == [True]


def test_login_query_treats_sql_syntax_as_data(auth_client, sqlite_engine):
	create_user(sqlite_engine)
	response = auth_client.post(
		"/auth/login", json={"username": "' OR 1=1 --", "password": PASSWORD},
	)
	assert_unauthorized(response)
	with Session(sqlite_engine) as session:
		assert len(session.scalars(select(UserRow)).all()) == 1


@pytest.mark.parametrize("method,header", [("DELETE", "authorization"), ("GET", "x-unneeded-header")])
def test_cors_denies_unneeded_methods_and_headers(auth_client, method, header):
	response = auth_client.options("/devices", headers={
		"Origin": "http://localhost:5173",
		"Access-Control-Request-Method": method,
		"Access-Control-Request-Headers": header,
	})
	assert response.status_code == 400
	assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_authentication_errors_have_security_headers(auth_client):
	response = auth_client.get("/auth/me")
	assert_unauthorized(response)
	assert response.headers["X-Content-Type-Options"] == "nosniff"
	assert response.headers["X-Frame-Options"] == "DENY"
	assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
