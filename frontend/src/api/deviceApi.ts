export const deviceTypes = ['router', 'switch', 'server'] as const

export type DeviceType = (typeof deviceTypes)[number]

export type Device = {
  device_id: string
  name: string
  device_type: DeviceType
  ip_address: string
  status: 'online' | 'offline'
}

export type DeviceRegistration = {
  device_id: string
  name: string
  device_type: DeviceType
  ip_address: string
}

export type DeviceFilters = {
  search?: string
  status?: Device['status']
  deviceType?: DeviceType
}

export type DeviceAnalytics = {
  total_devices: number
  online_devices: number
  offline_devices: number
  device_type_counts: { device_type: DeviceType; count: number }[]
  status_counts: { status: Device['status']; count: number }[]
  total_alerts: number
  alert_counts_per_device: { device_id: string; name: string; alert_count: number }[]
  repeated_alert_devices: { device_id: string; name: string; alert_count: number }[]
  latest_alerts: {
    alert_id: number
    device_id: string
    device_name: string
    message: string
    timestamp: string
  }[]
}

export type RegistrationField = keyof DeviceRegistration
export type FieldErrors = Partial<Record<RegistrationField, string>>

export function isDeviceType(value: unknown): value is DeviceType {
  return typeof value === 'string' && deviceTypes.some((type) => type === value)
}

function isDevice(value: unknown): value is Device {
  if (typeof value !== 'object' || value === null) return false
  const device = value as Record<string, unknown>
  return (
    typeof device.device_id === 'string' &&
    typeof device.name === 'string' &&
    isDeviceType(device.device_type) &&
    typeof device.ip_address === 'string' &&
    (device.status === 'online' || device.status === 'offline')
  )
}

function isDeviceAnalytics(value: unknown): value is DeviceAnalytics {
  if (typeof value !== 'object' || value === null) return false
  const analytics = value as Record<string, unknown>
  const isCount = (count: unknown): count is number => typeof count === 'number' && Number.isFinite(count)
  const isDeviceCount = (item: unknown): boolean => {
    if (typeof item !== 'object' || item === null) return false
    const row = item as Record<string, unknown>
    return typeof row.device_id === 'string' && typeof row.name === 'string' && isCount(row.alert_count)
  }

  return (
    isCount(analytics.total_devices) &&
    isCount(analytics.online_devices) &&
    isCount(analytics.offline_devices) &&
    Array.isArray(analytics.device_type_counts) &&
    analytics.device_type_counts.every((item) => {
      if (typeof item !== 'object' || item === null) return false
      const row = item as Record<string, unknown>
      return isDeviceType(row.device_type) && isCount(row.count)
    }) &&
    Array.isArray(analytics.status_counts) &&
    analytics.status_counts.every((item) => {
      if (typeof item !== 'object' || item === null) return false
      const row = item as Record<string, unknown>
      return (row.status === 'online' || row.status === 'offline') && isCount(row.count)
    }) &&
    isCount(analytics.total_alerts) &&
    Array.isArray(analytics.alert_counts_per_device) &&
    analytics.alert_counts_per_device.every(isDeviceCount) &&
    Array.isArray(analytics.repeated_alert_devices) &&
    analytics.repeated_alert_devices.every(isDeviceCount) &&
    Array.isArray(analytics.latest_alerts) &&
    analytics.latest_alerts.every((item) => {
      if (typeof item !== 'object' || item === null) return false
      const row = item as Record<string, unknown>
      return (
        isCount(row.alert_id) &&
        typeof row.device_id === 'string' &&
        typeof row.device_name === 'string' &&
        typeof row.message === 'string' &&
        typeof row.timestamp === 'string'
      )
    })
  )
}

export async function listDevices(api: ApiClient, filters: DeviceFilters = {}, signal?: AbortSignal): Promise<Device[]> {
  const query = new URLSearchParams()
  if (filters.search) query.set('search', filters.search)
  if (filters.status) query.set('status', filters.status)
  if (filters.deviceType) query.set('device_type', filters.deviceType)
  const queryString = query.toString()
  const url = queryString ? `/devices?${queryString}` : '/devices'
  const payload = await api(url, { signal })
  if (!Array.isArray(payload) || !payload.every(isDevice)) {
    throw new Error('The server returned an invalid device list.')
  }
  return payload
}

export async function getDeviceAnalytics(api: ApiClient, signal?: AbortSignal): Promise<DeviceAnalytics> {
  const payload = await api('/analytics/devices', { signal })
  if (!isDeviceAnalytics(payload)) {
    throw new Error('The server returned an invalid analytics response.')
  }
  return payload
}

export async function registerDevice(api: ApiClient, device: DeviceRegistration, signal?: AbortSignal): Promise<Device> {
  const payload = await api('/devices', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(device),
    signal,
  })
  if (!isDevice(payload)) throw new Error('The server returned an invalid device record.')
  return payload
}

export async function updateDeviceStatus(
  api: ApiClient, deviceId: string, status: Device['status'], signal?: AbortSignal,
): Promise<Device> {
  const payload = await api(`/devices/${encodeURIComponent(deviceId)}/status`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status }),
    signal,
  })
  if (!isDevice(payload)) throw new Error('The server returned an invalid device record.')
  return payload
}
import { type ApiClient } from './client'
export { ApiError as DeviceApiError } from './client'
