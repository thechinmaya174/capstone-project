import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  DeviceApiError,
  deviceTypes,
  getDeviceAnalytics,
  isDeviceType,
  listDevices,
  registerDevice,
  updateDeviceStatus,
  type Device,
  type DeviceAnalytics,
  type DeviceFilters,
  type DeviceRegistration,
  type DeviceType,
  type FieldErrors,
  type RegistrationField,
} from './api/deviceApi'
import { type ApiClient } from './api/client'
import { useAuth } from './auth/AuthContext'
import { LoginPage } from './auth/LoginPage'
import { type UserProfile } from './auth/types'
import './App.css'

type RegistrationForm = {
  device_id: string
  name: string
  device_type: DeviceType | ''
  ip_address: string
}

type DeviceState =
  | { kind: 'loading' }
  | { kind: 'error'; message: string; queryKey?: string }
  | { kind: 'loaded'; devices: Device[]; queryKey?: string }

type AnalyticsState =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; analytics: DeviceAnalytics }

type Feedback = { kind: 'success' | 'error'; message: string }
type StatusFilter = 'all' | Device['status']
type DeviceTypeFilter = 'all' | DeviceType

const emptyRegistration = (): RegistrationForm => ({
  device_id: '',
  name: '',
  device_type: '',
  ip_address: '',
})

function isValidIPv4(value: string): boolean {
  const octets = value.split('.')
  return (
    octets.length === 4 &&
    octets.every((octet) => /^(0|[1-9]\d{0,2})$/.test(octet) && Number(octet) <= 255)
  )
}

function validateRegistration(form: RegistrationForm): FieldErrors {
  const errors: FieldErrors = {}
  if (!form.device_id.trim()) errors.device_id = 'Enter a device ID.'
  if (form.device_id.trim().length > 128) errors.device_id = 'Use no more than 128 characters.'
  if (!form.name.trim()) errors.name = 'Enter a device name.'
  if (!isDeviceType(form.device_type)) errors.device_type = 'Choose a device type.'
  if (!isValidIPv4(form.ip_address.trim())) errors.ip_address = 'Enter a valid IPv4 address.'
  return errors
}

function formatTimestamp(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

function getDeviceFilters(
  search: string,
  status: StatusFilter,
  deviceType: DeviceTypeFilter,
): DeviceFilters {
  const filters: DeviceFilters = {}
  if (search) filters.search = search
  if (status !== 'all') filters.status = status
  if (deviceType !== 'all') filters.deviceType = deviceType
  return filters
}

function getDeviceFilterKey(
  search: string,
  status: StatusFilter,
  deviceType: DeviceTypeFilter,
): string {
  return JSON.stringify([search, status, deviceType])
}

function App() {
  const { session, logout } = useAuth()
  return session
    ? <Dashboard api={session.api} user={session.user} logout={logout} />
    : <LoginPage />
}

function Dashboard({ api, user, logout }: { api: ApiClient; user: UserProfile; logout: () => void }) {
  const isAdmin = user.role === 'admin'
  const [revision, setRevision] = useState(0)
  const [updatingDevice, setUpdatingDevice] = useState<string | null>(null)
  const mutationRef = useRef<AbortController | null>(null)
  const mounted = useRef(false)
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      mutationRef.current?.abort()
    }
  }, [])
  const [state, setState] = useState<DeviceState>({ kind: 'loading' })
  const [summaryState, setSummaryState] = useState<DeviceState>({ kind: 'loading' })
  const [analyticsState, setAnalyticsState] = useState<AnalyticsState>({ kind: 'loading' })
  const [searchInput, setSearchInput] = useState('')
  const [searchTerm, setSearchTerm] = useState('')
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all')
  const [deviceTypeFilter, setDeviceTypeFilter] = useState<DeviceTypeFilter>('all')
  const activeFilterKey = getDeviceFilterKey(searchTerm, statusFilter, deviceTypeFilter)
  const [formOpen, setFormOpen] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [form, setForm] = useState<RegistrationForm>(emptyRegistration)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [formError, setFormError] = useState('')
  const [feedback, setFeedback] = useState<Feedback | null>(null)
  const dialogRef = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (formOpen && !dialog.open) dialog.showModal()
    if (!formOpen && dialog.open) dialog.close()
  }, [formOpen])

  useEffect(() => {
    const controller = new AbortController()

    async function loadSummary() {
      try {
        const devices = await listDevices(api, {}, controller.signal)
        if (controller.signal.aborted) return
        setSummaryState({ kind: 'loaded', devices })
      } catch (error) {
        if (!controller.signal.aborted) {
          setSummaryState({
            kind: 'error',
            message: error instanceof Error ? error.message : 'An unexpected error occurred.',
          })
        }
      }
    }

    void loadSummary()
    return () => controller.abort()
  }, [api, revision])

  useEffect(() => {
    const controller = new AbortController()

    async function loadAnalytics() {
      try {
        const analytics = await getDeviceAnalytics(api, controller.signal)
        if (controller.signal.aborted) return
        setAnalyticsState({ kind: 'loaded', analytics })
      } catch (error) {
        if (!controller.signal.aborted) {
          setAnalyticsState({
            kind: 'error',
            message: error instanceof Error ? error.message : 'An unexpected error occurred.',
          })
        }
      }
    }

    void loadAnalytics()
    return () => controller.abort()
  }, [api, revision])

  useEffect(() => {
    const timeout = window.setTimeout(() => setSearchTerm(searchInput.trim()), 250)
    return () => window.clearTimeout(timeout)
  }, [searchInput])

  useEffect(() => {
    const controller = new AbortController()
    const queryKey = getDeviceFilterKey(searchTerm, statusFilter, deviceTypeFilter)

    async function loadDevices() {
      try {
        const devices = await listDevices(
          api,
          getDeviceFilters(searchTerm, statusFilter, deviceTypeFilter),
          controller.signal,
        )
        if (controller.signal.aborted) return
        setState({ kind: 'loaded', devices, queryKey })
      } catch (error) {
        if (!controller.signal.aborted) {
          setState({
            kind: 'error',
            message: error instanceof Error ? error.message : 'An unexpected error occurred.',
            queryKey,
          })
        }
      }
    }

    void loadDevices()
    return () => controller.abort()
  }, [api, revision, activeFilterKey, searchTerm, statusFilter, deviceTypeFilter])

  function openRegistration() {
    if (!isAdmin) return
    setForm(emptyRegistration())
    setFieldErrors({})
    setFormError('')
    setFeedback(null)
    setFormOpen(true)
  }

  function closeRegistration() {
    if (isSubmitting) return
    setFormOpen(false)
    setForm(emptyRegistration())
    setFieldErrors({})
    setFormError('')
  }

  function updateField(field: RegistrationField, value: string) {
    setForm((current) => ({ ...current, [field]: value }))
    setFieldErrors((current) => {
      const next = { ...current }
      delete next[field]
      return next
    })
    setFormError('')
  }

  async function submitRegistration(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!isAdmin || isSubmitting || updatingDevice) return
    const errors = validateRegistration(form)
    setFieldErrors(errors)
    setFormError('')
    if (Object.keys(errors).length > 0 || !isDeviceType(form.device_type)) {
      setFormError('Review the highlighted fields and try again.')
      return
    }

    const registration: DeviceRegistration = {
      device_id: form.device_id.trim(),
      name: form.name.trim(),
      device_type: form.device_type,
      ip_address: form.ip_address.trim(),
    }

    setIsSubmitting(true)
    const controller = new AbortController()
    mutationRef.current = controller
    try {
      const registered = await registerDevice(api, registration, controller.signal)
      if (!mounted.current || controller.signal.aborted) return
      setFeedback({ kind: 'success', message: `${registered.name} was registered successfully.` })
      setFormOpen(false)
      setForm(emptyRegistration())
      setFieldErrors({})
      setFormError('')
      setState({ kind: 'loading' })
      setRevision((value) => value + 1)
    } catch (error) {
      if (!mounted.current || controller.signal.aborted) return
      if (error instanceof DeviceApiError) {
        setFieldErrors(error.fieldErrors)
        setFormError(error.message)
      } else if (error instanceof TypeError) {
        setFormError('Unable to reach the NetPulse API. Check that the backend is running.')
      } else {
        setFormError(error instanceof Error ? error.message : 'Registration failed. Please try again.')
      }
    } finally {
      if (mounted.current && !controller.signal.aborted) setIsSubmitting(false)
    }
  }

  async function changeStatus(device: Device) {
    if (!isAdmin || updatingDevice || isSubmitting) return
    const controller = new AbortController()
    mutationRef.current = controller
    setUpdatingDevice(device.device_id)
    try {
      await updateDeviceStatus(api, device.device_id, device.status === 'online' ? 'offline' : 'online', controller.signal)
      if (!mounted.current || controller.signal.aborted) return
      setFeedback({ kind: 'success', message: `${device.name} status updated.` })
      setRevision((value) => value + 1)
    } catch (error) {
      if (!mounted.current || controller.signal.aborted) return
      setFeedback({ kind: 'error', message: error instanceof Error ? error.message : 'Unable to update device status.' })
    } finally {
      if (mounted.current && !controller.signal.aborted) setUpdatingDevice(null)
    }
  }

  const hasCurrentList = state.kind === 'loaded' && state.queryKey === activeFilterKey
  const tableLoading = state.kind === 'loading' ||
    (state.kind === 'loaded' && state.queryKey !== activeFilterKey) ||
    (state.kind === 'error' && state.queryKey !== activeFilterKey)
  const tableError = state.kind === 'error' && state.queryKey === activeFilterKey
  const devices = hasCurrentList ? state.devices : []
  const allDevices = summaryState.kind === 'loaded' ? summaryState.devices : []
  const analytics = analyticsState.kind === 'loaded' ? analyticsState.analytics : null
  const onlineCount = allDevices.filter((device) => device.status === 'online').length
  const hasActiveFilters = Boolean(searchInput.trim()) || statusFilter !== 'all' || deviceTypeFilter !== 'all'
  const metrics = [
    { label: 'Total Devices', value: allDevices.length, tone: 'total' },
    { label: 'Online Devices', value: onlineCount, tone: 'online' },
    { label: 'Offline Devices', value: allDevices.length - onlineCount, tone: 'offline' },
  ]
  const deviceTypeBreakdown = analytics
    ? analytics.device_type_counts.map(({ device_type: deviceType, count }) => {
      const typeDevices = allDevices.filter((device) => device.device_type === deviceType)
      return {
        deviceType,
        total: count,
        online: typeDevices.filter((device) => device.status === 'online').length,
        offline: typeDevices.filter((device) => device.status === 'offline').length,
      }
    })
    : []
  const maxDeviceTypeCount = Math.max(1, ...deviceTypeBreakdown.map((row) => row.total))
  const analyticsOnlineCount = analytics?.status_counts.find((item) => item.status === 'online')?.count ?? 0
  const analyticsOfflineCount = analytics?.status_counts.find((item) => item.status === 'offline')?.count ?? 0

  function clearFilters() {
    setSearchInput('')
    setSearchTerm('')
    setStatusFilter('all')
    setDeviceTypeFilter('all')
  }

  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">N</span>
            <span>NetPulse</span>
          </div>
          <div className="account-controls">
            <span className="account-name">{user.username}</span>
            <span className="role-badge">{user.role}</span>
            <button type="button" className="secondary-button" onClick={logout}>Log out</button>
          </div>
        </div>
      </header>
      <main className="dashboard">
        <div className="dashboard-heading">
          <div className="page-heading">
            <p className="eyebrow">NETWORK MANAGEMENT</p>
            <h1>Device dashboard</h1>
            <p>Monitor your network devices and their current status.</p>
          </div>
          {isAdmin && <button className="primary-button add-device-button" type="button" onClick={openRegistration}>
            <span aria-hidden="true">+</span> Add Device
          </button>}
        </div>

        {feedback && (
          <div className={`feedback-message ${feedback.kind}`} role="status" aria-live="polite">
            <span>{feedback.message}</span>
            <button type="button" aria-label="Dismiss message" onClick={() => setFeedback(null)}>x</button>
          </div>
        )}

        {summaryState.kind === 'loading' && (
          <div className="state-message" role="status">Loading devices...</div>
        )}
        {summaryState.kind === 'error' && (
          <div className="state-message error" role="alert">
            <strong>Unable to load devices.</strong> {summaryState.message} Check that the API is running.
          </div>
        )}
        {summaryState.kind === 'loaded' && (
          <>
            <section className="metrics" aria-label="Device overview">
              {metrics.map((metric) => (
                <article className={`metric-card ${metric.tone}`} key={metric.label}>
                  <h2>{metric.label}</h2>
                  <p>{metric.value}</p>
                </article>
              ))}
            </section>

            <div className="analytics-sections">
              <section className="analytics-section device-analytics" aria-labelledby="device-analytics-heading">
                <div className="analytics-heading">
                  <div>
                    <p className="eyebrow">DEVICE HEALTH</p>
                    <h2 id="device-analytics-heading">Device analytics</h2>
                  </div>
                </div>
                {analyticsState.kind === 'loading' && (
                  <p className="analytics-state" role="status">Loading device analytics...</p>
                )}
                {analyticsState.kind === 'error' && (
                  <p className="analytics-state analytics-error" role="alert">
                    Unable to load device analytics. {analyticsState.message}
                  </p>
                )}
                {analytics && (
                  <>
                    <div className="analytics-legend" aria-label="Device status legend">
                      <span><i className="legend-dot online" />Online <strong>{analyticsOnlineCount}</strong></span>
                      <span><i className="legend-dot offline" />Offline <strong>{analyticsOfflineCount}</strong></span>
                    </div>
                    <div className="device-breakdowns">
                      {deviceTypeBreakdown.map((row) => (
                        <div className="device-breakdown" key={row.deviceType}>
                          <div className="device-breakdown-label">
                            <strong>{row.deviceType}</strong>
                            <span>{row.total} {row.total === 1 ? 'device' : 'devices'}</span>
                          </div>
                          <div
                            className="device-bar-track"
                            role="img"
                            aria-label={`${row.deviceType}: ${row.online} online, ${row.offline} offline`}
                          >
                            <span
                              className="device-bar-segment online"
                              style={{ width: `${(row.online / maxDeviceTypeCount) * 100}%` }}
                            />
                            <span
                              className="device-bar-segment offline"
                              style={{ width: `${(row.offline / maxDeviceTypeCount) * 100}%` }}
                            />
                          </div>
                          <div className="device-breakdown-counts">
                            <span>{row.online} online</span>
                            <span>{row.offline} offline</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </>
                )}
              </section>

              <section className="analytics-section alert-analytics" aria-labelledby="alert-analytics-heading">
                <div className="analytics-heading">
                  <div>
                    <p className="eyebrow">EVENTS</p>
                    <h2 id="alert-analytics-heading">Alert analytics</h2>
                  </div>
                </div>
                {analyticsState.kind === 'loading' && (
                  <p className="analytics-state" role="status">Loading alert analytics...</p>
                )}
                {analyticsState.kind === 'error' && (
                  <p className="analytics-state analytics-error" role="alert">
                    Unable to load alert analytics. {analyticsState.message}
                  </p>
                )}
                {analytics && (
                  <>
                    <div className="alert-analytics-stats">
                      <div>
                        <span>Total alerts</span>
                        <strong>{analytics.total_alerts}</strong>
                      </div>
                      <div>
                        <span>Devices with repeated alerts</span>
                        <strong>{analytics.repeated_alert_devices.length}</strong>
                      </div>
                    </div>

                    <div className="alert-analytics-block">
                      <h3>Repeated-alert devices</h3>
                      {analytics.repeated_alert_devices.length === 0 ? (
                        <p className="analytics-empty">No devices have repeated alerts.</p>
                      ) : (
                        <div className="analytics-table-scroll">
                          <table className="analytics-table">
                            <thead>
                              <tr>
                                <th scope="col">Device</th>
                                <th scope="col">ID</th>
                                <th scope="col">Alerts</th>
                              </tr>
                            </thead>
                            <tbody>
                              {analytics.repeated_alert_devices.map((device) => (
                                <tr key={device.device_id}>
                                  <td>{device.name}</td>
                                  <td className="device-id">{device.device_id}</td>
                                  <td>{device.alert_count}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>

                    <div className="alert-analytics-block latest-alerts-block">
                      <h3>Latest alerts</h3>
                      {analytics.latest_alerts.length === 0 ? (
                        <p className="analytics-empty">No alerts recorded.</p>
                      ) : (
                        <div className="latest-alert-list">
                          {analytics.latest_alerts.map((alert) => (
                            <article className="latest-alert" key={alert.alert_id}>
                              <div className="latest-alert-heading">
                                <strong>{alert.device_name}</strong>
                                <time dateTime={alert.timestamp}>{formatTimestamp(alert.timestamp)}</time>
                              </div>
                              <p>{alert.message}</p>
                            </article>
                          ))}
                        </div>
                      )}
                    </div>
                  </>
                )}
              </section>
            </div>

            <section className="inventory" aria-labelledby="inventory-heading">
              <div className="inventory-heading">
                <div>
                  <h2 id="inventory-heading">Device inventory</h2>
                  <p>Search by device ID, name, or IP address.</p>
                </div>
                <span className="device-count">
                  {hasCurrentList ? `${devices.length} ${devices.length === 1 ? 'device' : 'devices'}` : 'Loading...'}
                </span>
              </div>
              <div className="inventory-controls" role="search" aria-label="Device inventory filters">
                <label className="filter-field search-field" htmlFor="device-search">
                  Search devices
                  <input
                    id="device-search"
                    type="search"
                    maxLength={128}
                    value={searchInput}
                    onChange={(event) => setSearchInput(event.target.value)}
                    placeholder="Name, IP address, or ID"
                  />
                </label>
                <label className="filter-field" htmlFor="status-filter">
                  Status
                  <select
                    id="status-filter"
                    value={statusFilter}
                    onChange={(event) => setStatusFilter(event.target.value as StatusFilter)}
                  >
                    <option value="all">All</option>
                    <option value="online">Online</option>
                    <option value="offline">Offline</option>
                  </select>
                </label>
                <label className="filter-field" htmlFor="device-type-filter">
                  Device type
                  <select
                    id="device-type-filter"
                    value={deviceTypeFilter}
                    onChange={(event) => setDeviceTypeFilter(event.target.value as DeviceTypeFilter)}
                  >
                    <option value="all">All</option>
                    {deviceTypes.map((type) => (
                      <option key={type} value={type}>{type[0].toUpperCase() + type.slice(1)}</option>
                    ))}
                  </select>
                </label>
                <button
                  className="secondary-button clear-filters-button"
                  type="button"
                  onClick={clearFilters}
                  disabled={!hasActiveFilters}
                >
                  Clear filters
                </button>
              </div>

              {tableLoading && (
                <div className="filter-state" role="status">Loading inventory...</div>
              )}
              {tableError && state.kind === 'error' && (
                <div className="filter-state filter-error" role="alert">
                  <strong>Unable to load inventory.</strong> {state.message}
                </div>
              )}
              {hasCurrentList && devices.length === 0 && (
                <div className="empty-state" role="status">
                  <span>{hasActiveFilters ? 'No devices match these filters.' : 'No devices found.'}</span>
                  {hasActiveFilters && (
                    <button className="text-button" type="button" onClick={clearFilters}>Clear filters</button>
                  )}
                </div>
              )}
              {hasCurrentList && devices.length > 0 && (
                <div className="table-scroll" tabIndex={0} role="region" aria-label="Device inventory table">
                  <table>
                    <thead>
                      <tr>
                        <th scope="col">ID</th>
                        <th scope="col">Name</th>
                        <th scope="col">Type</th>
                        <th scope="col">IP address</th>
                        <th scope="col">Status</th>
                        {isAdmin && <th scope="col">Actions</th>}
                      </tr>
                    </thead>
                    <tbody>
                      {devices.map((device) => (
                        <tr key={device.device_id}>
                          <td className="device-id">{device.device_id}</td>
                          <td className="device-name">{device.name}</td>
                          <td className="device-type">{device.device_type}</td>
                          <td>{device.ip_address}</td>
                          <td>
                            <span className={`status-badge ${device.status}`}>
                              <span aria-hidden="true" className="status-dot" />
                              {device.status}
                            </span>
                          </td>
                          {isAdmin && <td>
                            <button className="secondary-button" type="button"
                              disabled={updatingDevice !== null || isSubmitting}
                              aria-label={`Set ${device.name} ${device.status === 'online' ? 'offline' : 'online'}`}
                              onClick={() => void changeStatus(device)}>
                              {updatingDevice === device.device_id ? 'Updating...' : `Set ${device.status === 'online' ? 'offline' : 'online'}`}
                            </button>
                          </td>}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}
      </main>

      {isAdmin && <dialog
        ref={dialogRef}
        className="registration-dialog"
        aria-labelledby="registration-title"
        onCancel={(event) => {
          event.preventDefault()
          closeRegistration()
        }}
      >
        <form className="registration-form" onSubmit={submitRegistration} noValidate>
          <div className="dialog-heading">
            <div>
              <p className="eyebrow">DEVICE INVENTORY</p>
              <h2 id="registration-title">Add device</h2>
            </div>
            <button
              className="icon-button"
              type="button"
              aria-label="Close registration form"
              onClick={closeRegistration}
              disabled={isSubmitting}
            >
              x
            </button>
          </div>
          <p className="dialog-description">Enter the device details to add it to your inventory.</p>

          {formError && <p className="form-error" role="alert">{formError}</p>}

          <div className="registration-fields">
            <label className="registration-field full-width" htmlFor="device-id">
              Device ID
              <input
                id="device-id"
                name="device_id"
                maxLength={128}
                value={form.device_id}
                onChange={(event) => updateField('device_id', event.target.value)}
                autoFocus
                autoComplete="off"
                required
                aria-invalid={Boolean(fieldErrors.device_id)}
                aria-describedby={fieldErrors.device_id ? 'device-id-error' : undefined}
              />
              {fieldErrors.device_id && <span className="field-error" id="device-id-error">{fieldErrors.device_id}</span>}
            </label>

            <label className="registration-field full-width" htmlFor="device-name">
              Name
              <input
                id="device-name"
                name="name"
                value={form.name}
                onChange={(event) => updateField('name', event.target.value)}
                autoComplete="off"
                required
                aria-invalid={Boolean(fieldErrors.name)}
                aria-describedby={fieldErrors.name ? 'device-name-error' : undefined}
              />
              {fieldErrors.name && <span className="field-error" id="device-name-error">{fieldErrors.name}</span>}
            </label>

            <label className="registration-field" htmlFor="device-type">
              Device type
              <select
                id="device-type"
                name="device_type"
                value={form.device_type}
                onChange={(event) => updateField('device_type', event.target.value)}
                required
                aria-invalid={Boolean(fieldErrors.device_type)}
                aria-describedby={fieldErrors.device_type ? 'device-type-error' : undefined}
              >
                <option value="" disabled>Select type</option>
                {deviceTypes.map((type) => <option key={type} value={type}>{type}</option>)}
              </select>
              {fieldErrors.device_type && <span className="field-error" id="device-type-error">{fieldErrors.device_type}</span>}
            </label>

            <label className="registration-field" htmlFor="device-ip">
              IPv4 address
              <input
                id="device-ip"
                name="ip_address"
                value={form.ip_address}
                onChange={(event) => updateField('ip_address', event.target.value)}
                inputMode="decimal"
                placeholder="192.168.1.10"
                autoComplete="off"
                required
                aria-invalid={Boolean(fieldErrors.ip_address)}
                aria-describedby={fieldErrors.ip_address ? 'device-ip-error' : undefined}
              />
              {fieldErrors.ip_address && <span className="field-error" id="device-ip-error">{fieldErrors.ip_address}</span>}
            </label>
          </div>

          <div className="form-actions">
            <button className="secondary-button" type="button" onClick={closeRegistration} disabled={isSubmitting}>
              Cancel
            </button>
            <button className="primary-button" type="submit" disabled={isSubmitting}>
              {isSubmitting && <span className="loading-spinner" aria-hidden="true" />}
              {isSubmitting ? 'Registering...' : 'Register device'}
            </button>
          </div>
        </form>
      </dialog>}
    </>
  )
}

export default App
