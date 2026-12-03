import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.db.models import AlertRow, DeviceRow


DEMO_ALERTS = (
	("demo-router-01", "[DEMO][NetPulse analytics] Router link flap sample A"),
	("demo-router-01", "[DEMO][NetPulse analytics] Router link flap sample B"),
	("demo-switch-01", "[DEMO][NetPulse analytics] Switch port state sample"),
)
@dataclass(frozen=True)
class SeedResult:
	inserted_ids: tuple[int, ...]
	skipped_ids: tuple[int, ...]


def seed_demo_alerts(session: Session) -> SeedResult:
	missing_devices = sorted({
		device_id
		for device_id, _ in DEMO_ALERTS
		if session.get(DeviceRow, device_id) is None
	})
	if missing_devices:
		raise ValueError(f"Demo alerts require existing devices: {', '.join(missing_devices)}")

	inserted_ids: list[int] = []
	skipped_ids: list[int] = []
	seed_time = datetime.now(timezone.utc)
	for offset, (device_id, message) in enumerate(DEMO_ALERTS):
		alert_id = session.scalar(
			select(AlertRow.id).where(
				AlertRow.device_id == device_id,
				AlertRow.message == message,
			)
		)
		if alert_id is not None:
			skipped_ids.append(alert_id)
			continue

		alert = AlertRow(
			device_id=device_id,
			message=message,
			timestamp=seed_time + timedelta(seconds=offset),
		)
		session.add(alert)
		session.flush()
		inserted_ids.append(alert.id)

	return SeedResult(tuple(inserted_ids), tuple(skipped_ids))


def cleanup_demo_alerts(session: Session) -> tuple[int, ...]:
	demo_alert_conditions = [
		and_(AlertRow.device_id == device_id, AlertRow.message == message)
		for device_id, message in DEMO_ALERTS
	]
	alert_ids = tuple(session.scalars(
		select(AlertRow.id).where(or_(*demo_alert_conditions))
	).all())
	if alert_ids:
		session.execute(delete(AlertRow).where(AlertRow.id.in_(alert_ids)))
	return alert_ids


def main() -> None:
	parser = argparse.ArgumentParser(description="Seed or remove the marked NetPulse analytics demo alerts.")
	parser.add_argument(
		"--cleanup",
		action="store_true",
		help="remove only the alerts created by this demo seed",
	)
	args = parser.parse_args()

	with SessionLocal.begin() as session:
		if args.cleanup:
			deleted_ids = cleanup_demo_alerts(session)
			print(f"Removed demo alert IDs: {', '.join(map(str, deleted_ids)) or 'none'}")
		else:
			result = seed_demo_alerts(session)
			print(f"Inserted demo alert IDs: {', '.join(map(str, result.inserted_ids)) or 'none'}")
			print(f"Already present IDs: {', '.join(map(str, result.skipped_ids)) or 'none'}")


if __name__ == "__main__":
	main()