from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app import main
from app.db import database
from app.db.models import AlertRow, DeviceRow
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService


@pytest.fixture
def analytics_data(sqlite_engine):
	base_time = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
	with Session(sqlite_engine) as session, session.begin():
		session.add_all([
			DeviceRow(
				device_id="router-01", name="Main router", device_type="router",
				ip_address="192.0.2.1", status="online",
			),
			DeviceRow(
				device_id="switch-01", name="Access switch", device_type="switch",
				ip_address="192.0.2.2", status="offline",
			),
			DeviceRow(
				device_id="server-01", name="Monitor server", device_type="server",
				ip_address="192.0.2.3", status="online",
			),
		])
		session.add_all([
			AlertRow(
				device_id="router-01", message="Router alert one",
				timestamp=base_time - timedelta(hours=2),
			),
			AlertRow(
				device_id="router-01", message="Router alert two",
				timestamp=datetime(2026, 12, 1, 13, 30, tzinfo=timezone(timedelta(hours=2))),
			),
			AlertRow(
				device_id="switch-01", message="Switch alert",
				timestamp=base_time,
			),
		])


def test_analytics_grouped_totals_joins_repeats_and_latest(sqlite_engine, analytics_data):
	with Session(sqlite_engine) as session:
		analytics = SQLAlchemyDeviceRepository(session).get_device_analytics()

	assert (analytics.total_devices, analytics.online_devices, analytics.offline_devices) == (3, 2, 1)
	assert [(item.device_type, item.count) for item in analytics.device_type_counts] == [
		("router", 1), ("switch", 1), ("server", 1),
	]
	assert [(item.status, item.count) for item in analytics.status_counts] == [
		("online", 2), ("offline", 1),
	]
	assert analytics.total_alerts == 3
	assert [(item.device_id, item.alert_count) for item in analytics.alert_counts_per_device] == [
		("router-01", 2), ("server-01", 0), ("switch-01", 1),
	]
	assert [(item.device_id, item.alert_count) for item in analytics.repeated_alert_devices] == [
		("router-01", 2),
	]
	assert [item.message for item in analytics.latest_alerts] == [
		"Switch alert", "Router alert two", "Router alert one",
	]
	assert analytics.latest_alerts[0].device_name == "Access switch"


def test_analytics_empty_database_returns_zeroes_and_empty_alert_lists(sqlite_engine):
	with Session(sqlite_engine) as session:
		analytics = SQLAlchemyDeviceRepository(session).get_device_analytics()

	assert (analytics.total_devices, analytics.online_devices, analytics.offline_devices) == (0, 0, 0)
	assert [(item.count) for item in analytics.device_type_counts] == [0, 0, 0]
	assert [(item.count) for item in analytics.status_counts] == [0, 0]
	assert analytics.total_alerts == 0
	assert analytics.alert_counts_per_device == []
	assert analytics.repeated_alert_devices == []
	assert analytics.latest_alerts == []


def test_analytics_endpoint_returns_traced_json(
	sqlite_engine, analytics_data, monkeypatch, authenticated_user
):
	monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=sqlite_engine))
	monkeypatch.setattr(main, "engine", sqlite_engine)
	with TestClient(main.app) as client:
		response = client.get("/analytics/devices", headers={"X-Request-ID": "analytics-check"})

	assert response.status_code == 200
	assert response.headers["X-Request-ID"] == "analytics-check"
	assert response.json()["total_devices"] == 3
	assert response.json()["total_alerts"] == 3
	assert response.json()["alert_counts_per_device"] == [
		{"device_id": "router-01", "name": "Main router", "alert_count": 2},
		{"device_id": "server-01", "name": "Monitor server", "alert_count": 0},
		{"device_id": "switch-01", "name": "Access switch", "alert_count": 1},
	]


def test_service_analytics_with_in_memory_repository():
	from app.repositories.device_repository import InMemoryDeviceRepository

	analytics = DeviceService(InMemoryDeviceRepository()).get_device_analytics()
	assert analytics.total_devices == 0
	assert analytics.total_alerts == 0
	assert analytics.latest_alerts == []


def test_analytics_does_not_change_device_or_alert_rows(sqlite_engine, analytics_data):
	with Session(sqlite_engine) as session:
		before_devices = session.scalars(select(DeviceRow).order_by(DeviceRow.device_id)).all()
		before_alerts = session.scalars(select(AlertRow).order_by(AlertRow.id)).all()
		SQLAlchemyDeviceRepository(session).get_device_analytics()
		after_devices = session.scalars(select(DeviceRow).order_by(DeviceRow.device_id)).all()
		after_alerts = session.scalars(select(AlertRow).order_by(AlertRow.id)).all()

	assert after_devices == before_devices
	assert after_alerts == before_alerts