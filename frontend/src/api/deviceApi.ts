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

export class DeviceApiError extends Error {
  readonly status: number
  readonly fieldErrors: FieldErrors

  constructor(
    message: string,
    status: number,
    fieldErrors: FieldErrors = {},
  ) {
    super(message)
    this.name = 'DeviceApiError'
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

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

function isRegistrationField(value: unknown): value is RegistrationField {
  return value === 'device_id' || value === 'name' || value === 'device_type' || value === 'ip_address'
}

async function responsePayload(response: Response): Promise<unknown> {
  try {
    return await response.json()
  } catch {
    return null
  }
}

function apiError(response: Response, payload: unknown): DeviceApiError {
  const detail =
    typeof payload === 'object' && payload !== null
      ? (payload as Record<string, unknown>).detail
      : undefined

  if (typeof detail === 'string') {
    return new DeviceApiError(detail, response.status)
  }

  if (Array.isArray(detail)) {
    const fieldErrors: FieldErrors = {}
    const messages: string[] = []

    for (const item of detail) {
      if (typeof item !== 'object' || item === null) continue
      const validationError = item as Record<string, unknown>
      const location = Array.isArray(validationError.loc) ? validationError.loc : []
      const field = location[location.length - 1]
      const message = typeof validationError.msg === 'string' ? validationError.msg : 'Invalid value.'
      if (isRegistrationField(field)) fieldErrors[field] = message
      messages.push(message)
    }

    return new DeviceApiError(
      messages.join(' ') || `Request failed (HTTP ${response.status}).`,
      response.status,
      fieldErrors,
    )
  }

  return new DeviceApiError(`Request failed (HTTP ${response.status}).`, response.status)
}

export async function listDevices(filters: DeviceFilters = {}, signal?: AbortSignal): Promise<Device[]> {
  const query = new URLSearchParams()
  if (filters.search) query.set('search', filters.search)
  if (filters.status) query.set('status', filters.status)
  if (filters.deviceType) query.set('device_type', filters.deviceType)
  const queryString = query.toString()
  const url = queryString ? `/api/devices?${queryString}` : '/api/devices'
  const response = await fetch(url, { signal })
  const payload = await responsePayload(response)
  if (!response.ok) throw apiError(response, payload)
  if (!Array.isArray(payload) || !payload.every(isDevice)) {
    throw new Error('The server returned an invalid device list.')
  }
  return payload
}

export async function getDeviceAnalytics(signal?: AbortSignal): Promise<DeviceAnalytics> {
  const response = await fetch('/api/analytics/devices', { signal })
  const payload = await responsePayload(response)
  if (!response.ok) throw apiError(response, payload)
  if (!isDeviceAnalytics(payload)) {
    throw new Error('The server returned an invalid analytics response.')
  }
  return payload
}

export async function registerDevice(device: DeviceRegistration): Promise<Device> {
  const response = await fetch('/api/devices', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(device),
  })
  const payload = await responsePayload(response)
  if (!response.ok) throw apiError(response, payload)
  if (!isDevice(payload)) throw new Error('The server returned an invalid device record.')
  return payload
}