from datetime import datetime, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow
from scripts.seed_demo_alerts import cleanup_demo_alerts, seed_demo_alerts


@pytest.fixture
def existing_devices(sqlite_engine):
	with Session(sqlite_engine) as session, session.begin():
		session.add_all([
			DeviceRow(
				device_id="demo-router-01", name="Demo router", device_type="router",
				ip_address="192.0.2.1", status="online",
			),
			DeviceRow(
				device_id="demo-switch-01", name="Demo switch", device_type="switch",
				ip_address="192.0.2.2", status="online",
			),
		])


def test_seed_is_idempotent_and_references_existing_devices(sqlite_engine, existing_devices):
	with Session(sqlite_engine) as session:
		devices_before = [
			(device.device_id, device.name, device.device_type, device.ip_address, device.status)
			for device in session.scalars(select(DeviceRow).order_by(DeviceRow.device_id)).all()
		]
		first = seed_demo_alerts(session)
		session.commit()

	with Session(sqlite_engine) as session:
		second = seed_demo_alerts(session)
		alerts = session.scalars(select(AlertRow).order_by(AlertRow.id)).all()
		devices_after = [
			(device.device_id, device.name, device.device_type, device.ip_address, device.status)
			for device in session.scalars(select(DeviceRow).order_by(DeviceRow.device_id)).all()
		]

	assert len(first.inserted_ids) == 3
	assert first.skipped_ids == ()
	assert second.inserted_ids == ()
	assert second.skipped_ids == first.inserted_ids
	assert len(alerts) == 3
	assert [alert.device_id for alert in alerts].count("demo-router-01") == 2
	assert all(alert.message.startswith("[DEMO][NetPulse analytics] ") for alert in alerts)
	assert devices_after == devices_before


def test_cleanup_removes_only_marked_demo_alerts(sqlite_engine, existing_devices):
	with Session(sqlite_engine) as session, session.begin():
		session.add_all([
			AlertRow(
				device_id="demo-router-01",
				message="Existing operational alert",
				timestamp=datetime(2026, 12, 1, tzinfo=timezone.utc),
			),
			AlertRow(
				device_id="demo-switch-01",
				message="[DEMO][NetPulse analytics] Router link flap sample A",
				timestamp=datetime(2026, 12, 2, tzinfo=timezone.utc),
			),
		])

	with Session(sqlite_engine) as session, session.begin():
		seeded = seed_demo_alerts(session)

	with Session(sqlite_engine) as session, session.begin():
		deleted_ids = cleanup_demo_alerts(session)

	with Session(sqlite_engine) as session:
		remaining = session.scalars(select(AlertRow)).all()

	assert deleted_ids == seeded.inserted_ids
	assert len(remaining) == 2
	assert {alert.message for alert in remaining} == {
		"Existing operational alert",
		"[DEMO][NetPulse analytics] Router link flap sample A",
	}
	assert cleanup_demo_alerts(session) == ()


def test_seed_refuses_missing_devices_without_partial_alerts(sqlite_engine):
	with Session(sqlite_engine) as session, session.begin():
		session.add(DeviceRow(
			device_id="demo-router-01", name="Demo router", device_type="router",
			ip_address="192.0.2.1", status="online",
		))

	with Session(sqlite_engine) as session:
		with pytest.raises(ValueError, match="existing devices"):
			seed_demo_alerts(session)
		assert session.scalars(select(AlertRow)).all() == []