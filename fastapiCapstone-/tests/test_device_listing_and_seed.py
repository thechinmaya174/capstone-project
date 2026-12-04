import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app import main
from app.db import database
from app.db.models import AlertRow, DeviceRow
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import DEFAULT_PAGE_SIZE, DeviceService
from app.models import DeviceCreate
from scripts.seed_devices import DEMO_DEVICES, seed_devices


@pytest.fixture
def client(sqlite_engine, monkeypatch, authenticated_user):
	monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=sqlite_engine))
	monkeypatch.setattr(main, "engine", sqlite_engine)
	with Session(sqlite_engine) as session, session.begin():
		for number in reversed(range(65)):
			session.add(DeviceRow(
				device_id=f"device-{number:02}",
				name=f"{'Special' if number % 2 == 0 else 'Ordinary'} device {number}",
				device_type="router" if number % 3 == 0 else "switch",
				ip_address=f"192.0.2.{number + 1}",
				status="online" if number % 2 == 0 else "offline",
			))
	with TestClient(main.app) as test_client:
		yield test_client


def test_listing_filters_search_and_pagination(client):
	response = client.get("/devices", headers={"X-Request-ID": "list-test"})
	assert response.status_code == 200
	assert response.headers["X-Request-ID"] == "list-test"
	devices = response.json()
	assert isinstance(devices, list)
	assert [device["device_id"] for device in devices] == [
		f"device-{number:02}" for number in range(65)
	]
	assert len(client.get("/devices", params={"offset": 1}).json()) == DEFAULT_PAGE_SIZE
	assert client.get("/devices", params={"offset": 1}).json() == devices[1:1 + DEFAULT_PAGE_SIZE]
	assert client.get("/devices", params={"limit": 4, "offset": 3}).json() == devices[3:7]
	assert client.get("/devices", params={"limit": 100}).json() == devices
	assert client.get("/devices", params={"offset": 100}).json() == []

	filtered = client.get("/devices", params={
		"status": "online", "device_type": "router", "search": "sPeCiAl",
		"limit": 2, "offset": 1,
	})
	assert filtered.status_code == 200
	assert [device["device_id"] for device in filtered.json()] == ["device-06", "device-12"]
	assert [device["device_id"] for device in client.get(
		"/devices", params={"search": "DEVICE-04"}
	).json()] == ["device-04"]
	assert [device["device_id"] for device in client.get(
		"/devices", params={"search": "192.0.2.65"}
	).json()] == ["device-64"]
	assert client.get("/devices", params={"search": "no-such-device"}).json() == []


@pytest.mark.parametrize("status", ["online", "offline"])
def test_status_filter_returns_only_requested_status(client, status):
	response = client.get("/devices", params={"status": status})
	assert response.status_code == 200
	devices = response.json()
	assert devices
	assert {device["status"] for device in devices} == {status}


@pytest.mark.parametrize("device_type", ["router", "switch", "server"])
def test_device_type_filter_returns_only_requested_type(client, device_type):
	if device_type == "server":
		created = client.post("/devices", json={
			"device_id": "server-filter-check",
			"name": "Server filter check",
			"device_type": "server",
			"ip_address": "198.51.100.220",
		})
		assert created.status_code == 201

	response = client.get("/devices", params={"device_type": device_type})
	assert response.status_code == 200
	devices = response.json()
	assert devices
	assert {device["device_type"] for device in devices} == {device_type}


@pytest.mark.parametrize("params", [
	{"limit": 0}, {"limit": 101}, {"offset": -1},
	{"status": "unknown"}, {"device_type": "unknown"},
])
def test_invalid_list_parameters_return_422(client, params):
	response = client.get("/devices", params=params, headers={"X-Request-ID": "bad-query"})
	assert response.status_code == 422
	assert response.headers["X-Request-ID"] == "bad-query"


def test_listing_also_works_with_in_memory_repository():
	service = DeviceService(InMemoryDeviceRepository())
	for device_id, status in [("z", "online"), ("a", "offline"), ("m", "offline")]:
		service.register(DeviceCreate(
			device_id=device_id, name="Test device", device_type="server",
			ip_address="192.0.2.1", status=status,
		))
	assert [device.device_id for device in service.list(status="offline", limit=1)] == ["a"]


def test_seed_is_idempotent_and_preserves_existing_devices(sqlite_engine):
	with Session(sqlite_engine) as session, session.begin():
		session.add(DeviceRow(
			device_id="unrelated", name="Keep me", device_type="server",
			ip_address="198.51.100.1", status="online",
		))
		session.add(DeviceRow(
			device_id=DEMO_DEVICES[0].device_id, name="Existing record",
			device_type="switch", ip_address="198.51.100.2", status="offline",
		))

	with Session(sqlite_engine) as session, session.begin():
		assert seed_devices(session) == (14, 1)
	with Session(sqlite_engine) as session, session.begin():
		assert seed_devices(session) == (0, 15)
	with Session(sqlite_engine) as session:
		rows = session.scalars(select(DeviceRow)).all()
		assert len(rows) == 16
		assert session.get(DeviceRow, "unrelated").name == "Keep me"
		existing = session.get(DeviceRow, DEMO_DEVICES[0].device_id)
		assert (existing.name, existing.device_type, existing.ip_address, existing.status) == (
			"Existing record", "switch", "198.51.100.2", "offline",
		)
		for device in DEMO_DEVICES[1:]:
			row = session.get(DeviceRow, device.device_id)
			assert (row.name, row.device_type, row.ip_address, row.status) == (
				device.name, device.device_type, str(device.ip_address), device.status,
			)
		assert session.scalars(select(AlertRow)).all() == []


def test_seed_inserts_all_15_into_empty_database(sqlite_engine):
	with Session(sqlite_engine) as session, session.begin():
		assert seed_devices(session) == (15, 0)
	with Session(sqlite_engine) as session:
		assert len(session.scalars(select(DeviceRow)).all()) == 15
