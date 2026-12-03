from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow
from app.models import (
	AlertResponse,
	DeviceAlertCount,
	DeviceAnalytics,
	DeviceResponse,
	DeviceStatus,
	DeviceStatusCount,
	DeviceType,
	DeviceTypeCount,
	LatestDeviceAlert,
	StatusUpdate,
)


LATEST_ALERT_LIMIT = 10
DEVICE_TYPES: tuple[DeviceType, ...] = ("router", "switch", "server")
DEVICE_STATUSES: tuple[DeviceStatus, ...] = ("online", "offline")


class SQLAlchemyDeviceRepository:
	def __init__(self, session: Session) -> None:
		self._session = session

	def add_device(self, device: DeviceResponse) -> DeviceResponse:
		self._session.add(DeviceRow(
			device_id=device.device_id,
			name=device.name,
			device_type=device.device_type,
			ip_address=str(device.ip_address),
			status=device.status,
		))
		return device.model_copy(deep=True)

	def list_devices(self) -> list[DeviceResponse]:
		rows = self._session.scalars(select(DeviceRow)).all()
		return [DeviceResponse.model_validate(row, from_attributes=True) for row in rows]

	def get_device(self, device_id: str) -> DeviceResponse | None:
		row = self._session.scalar(
			select(DeviceRow).where(DeviceRow.device_id == device_id)
		)
		if row is None:
			return None
		return DeviceResponse.model_validate(row, from_attributes=True)

	def update_status(
		self, device_id: str, status: DeviceStatus | StatusUpdate
	) -> DeviceResponse | None:
		row = self._session.scalar(
			select(DeviceRow).where(DeviceRow.device_id == device_id)
		)
		if row is None:
			return None
		row.status = (
			status.status if isinstance(status, StatusUpdate)
			else StatusUpdate(status=status).status
		)
		return DeviceResponse.model_validate(row, from_attributes=True)

	def save_alert(self, alert: AlertResponse) -> AlertResponse:
		self._session.add(AlertRow(
			device_id=alert.device_id,
			message=alert.message,
			timestamp=alert.timestamp,
		))
		return alert.model_copy(deep=True)

	def list_alerts(self) -> list[AlertResponse]:
		rows = self._session.scalars(select(AlertRow).order_by(AlertRow.id)).all()
		return [AlertResponse.model_validate(row, from_attributes=True) for row in rows]

	def get_device_analytics(self) -> DeviceAnalytics:
		totals = self._session.execute(
			select(
				func.count(DeviceRow.device_id),
				func.coalesce(func.sum(case((DeviceRow.status == "online", 1), else_=0)), 0),
				func.coalesce(func.sum(case((DeviceRow.status == "offline", 1), else_=0)), 0),
			)
		).one()

		device_type_conditions = or_(
			*(DeviceRow.device_type == device_type for device_type in DEVICE_TYPES)
		)
		status_conditions = or_(
			*(DeviceRow.status == status for status in DEVICE_STATUSES)
		)
		device_type_rows = self._session.execute(
			select(DeviceRow.device_type, func.count(DeviceRow.device_id))
			.where(device_type_conditions)
			.group_by(DeviceRow.device_type)
			.order_by(DeviceRow.device_type)
		).all()
		status_rows = self._session.execute(
			select(DeviceRow.status, func.count(DeviceRow.device_id))
			.where(status_conditions)
			.group_by(DeviceRow.status)
			.order_by(DeviceRow.status)
		).all()
		device_type_counts = {device_type: count for device_type, count in device_type_rows}
		status_counts = {status: count for status, count in status_rows}

		total_alerts = self._session.scalar(select(func.count(AlertRow.id))) or 0
		per_device_rows = self._session.execute(
			select(
				DeviceRow.device_id,
				DeviceRow.name,
				func.count(AlertRow.id).label("alert_count"),
			)
			.select_from(DeviceRow)
			.outerjoin(AlertRow, DeviceRow.device_id == AlertRow.device_id)
			.group_by(DeviceRow.device_id, DeviceRow.name)
			.order_by(DeviceRow.device_id)
		).all()
		alert_counts_per_device = [
			DeviceAlertCount(device_id=device_id, name=name, alert_count=alert_count)
			for device_id, name, alert_count in per_device_rows
		]

		repeated_rows = self._session.execute(
			select(
				DeviceRow.device_id,
				DeviceRow.name,
				func.count(AlertRow.id).label("alert_count"),
			)
			.join(AlertRow, DeviceRow.device_id == AlertRow.device_id)
			.group_by(DeviceRow.device_id, DeviceRow.name)
			.having(func.count(AlertRow.id) > 1)
			.order_by(func.count(AlertRow.id).desc(), DeviceRow.device_id)
		).all()
		repeated_alert_devices = [
			DeviceAlertCount(device_id=device_id, name=name, alert_count=alert_count)
			for device_id, name, alert_count in repeated_rows
		]

		latest_alert_rows = (
			select(
				AlertRow.id.label("alert_id"),
				AlertRow.device_id,
				DeviceRow.name.label("device_name"),
				AlertRow.message,
				AlertRow.timestamp,
				func.julianday(AlertRow.timestamp).label("sort_timestamp"),
			)
			.join(
				DeviceRow,
				and_(DeviceRow.device_id == AlertRow.device_id, AlertRow.timestamp.is_not(None)),
			)
			.order_by(func.julianday(AlertRow.timestamp).desc(), AlertRow.id.desc())
			.limit(LATEST_ALERT_LIMIT)
			.subquery()
		)
		latest_rows = self._session.execute(
			select(latest_alert_rows)
			.order_by(latest_alert_rows.c.sort_timestamp.desc(), latest_alert_rows.c.alert_id.desc())
		).all()
		latest_alerts = [
			LatestDeviceAlert(
				alert_id=alert_id,
				device_id=device_id,
				device_name=device_name,
				message=message,
				timestamp=timestamp,
			)
			for alert_id, device_id, device_name, message, timestamp, _ in latest_rows
		]

		return DeviceAnalytics(
			total_devices=totals[0],
			online_devices=totals[1],
			offline_devices=totals[2],
			device_type_counts=[
				DeviceTypeCount(device_type=device_type, count=device_type_counts.get(device_type, 0))
				for device_type in DEVICE_TYPES
			],
			status_counts=[
				DeviceStatusCount(status=status, count=status_counts.get(status, 0))
				for status in DEVICE_STATUSES
			],
			total_alerts=total_alerts,
			alert_counts_per_device=alert_counts_per_device,
			repeated_alert_devices=repeated_alert_devices,
			latest_alerts=latest_alerts,
		)
