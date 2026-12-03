from copy import deepcopy
from collections import Counter

from app.models import (
	AlertResponse,
	DeviceAlertCount,
	DeviceAnalytics,
	DeviceResponse,
	DeviceStatus,
	DeviceStatusCount,
	DeviceTypeCount,
	LatestDeviceAlert,
	StatusUpdate,
)


LATEST_ALERT_LIMIT = 10


class InMemoryDeviceRepository:
	def __init__(self) -> None:
		self._devices: dict[str, DeviceResponse] = {}
		self._alerts: list[AlertResponse] = []

	def add_device(self, device: DeviceResponse) -> DeviceResponse:
		stored_device = deepcopy(device)
		self._devices[stored_device.device_id] = stored_device
		return deepcopy(stored_device)

	def list_devices(self) -> list[DeviceResponse]:
		return deepcopy(list(self._devices.values()))

	def get_device(self, device_id: str) -> DeviceResponse | None:
		device = self._devices.get(device_id)
		return deepcopy(device) if device is not None else None

	def update_status(
		self, device_id: str, status: DeviceStatus | StatusUpdate
	) -> DeviceResponse | None:
		device = self._devices.get(device_id)
		if device is None:
			return None

		status_value = status.status if isinstance(status, StatusUpdate) else StatusUpdate(status=status).status
		updated_device = deepcopy(device)
		updated_device.status = status_value
		self._devices[device_id] = updated_device
		return deepcopy(updated_device)

	def save_alert(self, alert: AlertResponse) -> AlertResponse:
		stored_alert = deepcopy(alert)
		self._alerts.append(stored_alert)
		return deepcopy(stored_alert)

	def list_alerts(self) -> list[AlertResponse]:
		return deepcopy(self._alerts)

	def get_device_analytics(self) -> DeviceAnalytics:
		devices = self.list_devices()
		alerts = self.list_alerts()
		alert_counts = Counter(alert.device_id for alert in alerts)
		device_by_id = {device.device_id: device for device in devices}
		type_counts = Counter(device.device_type for device in devices)
		status_counts = Counter(device.status for device in devices)
		alert_counts_per_device = [
			DeviceAlertCount(
				device_id=device.device_id,
				name=device.name,
				alert_count=alert_counts[device.device_id],
			)
			for device in sorted(devices, key=lambda item: item.device_id)
		]
		repeated_alert_devices = sorted(
			(device for device in alert_counts_per_device if device.alert_count > 1),
			key=lambda item: (-item.alert_count, item.device_id),
		)
		latest_alerts = []
		ordered_alerts = sorted(
			enumerate(alerts, start=1),
			key=lambda item: (item[1].timestamp, item[0]),
			reverse=True,
		)
		for alert_id, alert in ordered_alerts:
			device = device_by_id.get(alert.device_id)
			if device is None:
				continue
			latest_alerts.append(LatestDeviceAlert(
				alert_id=alert_id,
				device_id=alert.device_id,
				device_name=device.name,
				message=alert.message,
				timestamp=alert.timestamp,
			))
			if len(latest_alerts) == LATEST_ALERT_LIMIT:
				break

		return DeviceAnalytics(
			total_devices=len(devices),
			online_devices=status_counts["online"],
			offline_devices=status_counts["offline"],
			device_type_counts=[
				DeviceTypeCount(device_type=device_type, count=type_counts[device_type])
				for device_type in ("router", "switch", "server")
			],
			status_counts=[
				DeviceStatusCount(status=status, count=status_counts[status])
				for status in ("online", "offline")
			],
			total_alerts=len(alerts),
			alert_counts_per_device=alert_counts_per_device,
			repeated_alert_devices=repeated_alert_devices,
			latest_alerts=latest_alerts,
		)
