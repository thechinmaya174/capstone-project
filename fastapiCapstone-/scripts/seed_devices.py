from sqlalchemy.orm import Session

from app.db.database import Base, SessionLocal, engine
from app.models import DeviceCreate
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService


DEMO_DEVICES = [
	DeviceCreate(device_id="netpulse-demo-router-01", name="NetPulse demo router 01", device_type="router", ip_address="192.0.2.1", status="online"),
	DeviceCreate(device_id="netpulse-demo-router-02", name="NetPulse demo router 02", device_type="router", ip_address="192.0.2.2", status="offline"),
	DeviceCreate(device_id="netpulse-demo-router-03", name="NetPulse demo router 03", device_type="router", ip_address="192.0.2.3", status="online"),
	DeviceCreate(device_id="netpulse-demo-router-04", name="NetPulse demo router 04", device_type="router", ip_address="192.0.2.4", status="offline"),
	DeviceCreate(device_id="netpulse-demo-router-05", name="NetPulse demo router 05", device_type="router", ip_address="192.0.2.5", status="online"),
	DeviceCreate(device_id="netpulse-demo-switch-01", name="NetPulse demo switch 01", device_type="switch", ip_address="192.0.2.6", status="online"),
	DeviceCreate(device_id="netpulse-demo-switch-02", name="NetPulse demo switch 02", device_type="switch", ip_address="192.0.2.7", status="offline"),
	DeviceCreate(device_id="netpulse-demo-switch-03", name="NetPulse demo switch 03", device_type="switch", ip_address="192.0.2.8", status="online"),
	DeviceCreate(device_id="netpulse-demo-switch-04", name="NetPulse demo switch 04", device_type="switch", ip_address="192.0.2.9", status="offline"),
	DeviceCreate(device_id="netpulse-demo-switch-05", name="NetPulse demo switch 05", device_type="switch", ip_address="192.0.2.10", status="online"),
	DeviceCreate(device_id="netpulse-demo-server-01", name="NetPulse demo server 01", device_type="server", ip_address="192.0.2.11", status="online"),
	DeviceCreate(device_id="netpulse-demo-server-02", name="NetPulse demo server 02", device_type="server", ip_address="192.0.2.12", status="offline"),
	DeviceCreate(device_id="netpulse-demo-server-03", name="NetPulse demo server 03", device_type="server", ip_address="192.0.2.13", status="online"),
	DeviceCreate(device_id="netpulse-demo-server-04", name="NetPulse demo server 04", device_type="server", ip_address="192.0.2.14", status="offline"),
	DeviceCreate(device_id="netpulse-demo-server-05", name="NetPulse demo server 05", device_type="server", ip_address="192.0.2.15", status="online"),
]


def seed_devices(session: Session) -> tuple[int, int]:
	repository = SQLAlchemyDeviceRepository(session)
	service = DeviceService(repository)
	inserted = 0
	skipped = 0
	for device in DEMO_DEVICES:
		if repository.get_device(device.device_id) is not None:
			skipped += 1
			continue
		service.register(device)
		inserted += 1
	return inserted, skipped


def main() -> None:
	Base.metadata.create_all(bind=engine)
	with SessionLocal.begin() as session:
		inserted, skipped = seed_devices(session)
	print(f"Inserted: {inserted}; skipped: {skipped}")


if __name__ == "__main__":
	main()
