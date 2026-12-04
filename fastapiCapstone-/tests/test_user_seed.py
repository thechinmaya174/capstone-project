import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app import main
from app.db import database
from app.db.models import AlertRow, DeviceRow, UserRow
from app.security import verify_password
from scripts.seed_users import DEMO_USERS, load_passwords, seed_users


PASSWORDS = {
	"netpulse-admin": "isolated-admin-password",
	"netpulse-viewer": "isolated-viewer-password",
}


def test_seed_twice_preserves_existing_users_and_inventory(sqlite_engine):
	with Session(sqlite_engine) as session, session.begin():
		session.add(DeviceRow(
			device_id="keep-device", name="Keep device", device_type="server",
			ip_address="192.0.2.1", status="online",
		))
		assert seed_users(session, PASSWORDS) == (2, 0)
	with Session(sqlite_engine) as session:
		users = session.scalars(select(UserRow).order_by(UserRow.id)).all()
		before = [
			(user.id, user.username, user.hashed_password, user.role, user.is_active, user.created_at)
			for user in users
		]
		assert {user.role for user in users} == {"admin", "viewer"}
		assert all(user.is_active for user in users)
		assert all(verify_password(PASSWORDS[user.username], user.hashed_password) for user in users)
	with Session(sqlite_engine) as session, session.begin():
		assert seed_users(session, {name: "different-valid-password" for name in PASSWORDS}) == (0, 2)
	with Session(sqlite_engine) as session:
		after = [
			(user.id, user.username, user.hashed_password, user.role, user.is_active, user.created_at)
			for user in session.scalars(select(UserRow).order_by(UserRow.id)).all()
		]
		assert after == before
		assert session.get(DeviceRow, "keep-device").name == "Keep device"
		assert session.scalars(select(AlertRow)).all() == []


def test_seed_skips_existing_inactive_user_without_changing_role(sqlite_engine):
	with Session(sqlite_engine) as session, session.begin():
		session.add(UserRow(
			username="netpulse-admin", hashed_password="keep-hash",
			role="viewer", is_active=False,
		))
		assert seed_users(session, PASSWORDS) == (1, 1)
	with Session(sqlite_engine) as session:
		existing = session.scalar(select(UserRow).where(UserRow.username == "netpulse-admin"))
		assert (existing.hashed_password, existing.role, existing.is_active) == ("keep-hash", "viewer", False)
		assert len(session.scalars(select(UserRow)).all()) == 2


@pytest.mark.parametrize("invalid", ["", "too-short", " " * 12, "x" * 1025, "replace-with-a-local-password"])
def test_invalid_seed_passwords_do_not_stage_users(sqlite_engine, invalid):
	with Session(sqlite_engine) as session:
		with pytest.raises(ValueError) as error:
			seed_users(session, {**PASSWORDS, "netpulse-viewer": invalid})
		assert invalid == "" or invalid not in str(error.value)
		assert not session.new
		assert session.scalars(select(UserRow)).all() == []


def test_load_passwords_reads_configuration_without_secret_output(monkeypatch, capsys):
	monkeypatch.setattr("scripts.seed_users.load_dotenv", lambda _path: None)
	for username, _role, variable in DEMO_USERS:
		monkeypatch.setenv(variable, PASSWORDS[username])
	assert load_passwords() == PASSWORDS
	assert capsys.readouterr().out == ""
	monkeypatch.delenv("DEMO_VIEWER_PASSWORD")
	with pytest.raises(ValueError, match="DEMO_VIEWER_PASSWORD"):
		load_passwords()


def test_seed_command_reports_only_counts_and_is_idempotent(sqlite_engine, monkeypatch, capsys):
	from scripts import seed_users as module

	monkeypatch.setattr(module, "engine", sqlite_engine)
	monkeypatch.setattr(module, "SessionLocal", sessionmaker(bind=sqlite_engine))
	monkeypatch.setattr(module, "load_passwords", lambda: PASSWORDS)
	module.main()
	module.main()
	assert capsys.readouterr().out == "Inserted: 2; skipped: 0\nInserted: 0; skipped: 2\n"


def test_seeded_accounts_login_and_enforce_roles_in_isolated_api(sqlite_engine, monkeypatch, caplog):
	monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=sqlite_engine))
	monkeypatch.setattr(main, "engine", sqlite_engine)
	with Session(sqlite_engine) as session, session.begin():
		assert seed_users(session, PASSWORDS) == (2, 0)
		assert seed_users(session, PASSWORDS) == (0, 2)
	with TestClient(main.app) as client:
		headers = {}
		for username, role, _variable in DEMO_USERS:
			response = client.post("/auth/login", json={"username": username, "password": PASSWORDS[username]})
			assert response.status_code == 200
			headers[role] = {"Authorization": f"Bearer {response.json()['access_token']}"}
			profile = client.get("/auth/me", headers=headers[role])
			assert profile.status_code == 200
			assert set(profile.json()) == {"id", "username", "role", "is_active", "created_at"}
			assert profile.json()["role"] == role
			assert PASSWORDS[username] not in profile.text
		for invalid_headers in ({}, {"Authorization": "Bearer invalid"}):
			response = client.get("/devices", headers=invalid_headers)
			assert response.status_code == 401
			assert response.headers["WWW-Authenticate"] == "Bearer"
		device = {
			"device_id": "isolated-router", "name": "Isolated router",
			"device_type": "router", "ip_address": "192.0.2.2",
		}
		assert client.post("/devices", json=device, headers=headers["viewer"]).status_code == 403
		assert client.post("/devices", json=device, headers=headers["admin"]).status_code == 201
		assert client.patch(
			"/devices/isolated-router/status", json={"status": "offline"}, headers=headers["viewer"],
		).status_code == 403
		assert client.patch(
			"/devices/isolated-router/status", json={"status": "offline"}, headers=headers["admin"],
		).status_code == 200
		assert client.get("/devices/isolated-router/probe", headers=headers["viewer"]).status_code == 200
		with Session(sqlite_engine) as session:
			assert session.get(DeviceRow, "isolated-router").status == "offline"
			assert len(session.scalars(select(AlertRow)).all()) == 1
		for value in PASSWORDS.values():
			assert value not in caplog.text
