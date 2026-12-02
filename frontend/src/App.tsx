import { useEffect, useState } from 'react'
import './App.css'

type Device = {
  device_id: string
  name: string
  device_type: 'router' | 'switch' | 'server'
  ip_address: string
  status: 'online' | 'offline'
}

type DeviceState =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; devices: Device[] }

function isDevice(value: unknown): value is Device {
  if (typeof value !== 'object' || value === null) return false
  const device = value as Record<string, unknown>
  return (
    typeof device.device_id === 'string' &&
    typeof device.name === 'string' &&
    (device.device_type === 'router' ||
      device.device_type === 'switch' ||
      device.device_type === 'server') &&
    typeof device.ip_address === 'string' &&
    (device.status === 'online' || device.status === 'offline')
  )
}

function App() {
  const [state, setState] = useState<DeviceState>({ kind: 'loading' })

  useEffect(() => {
    const controller = new AbortController()

    async function loadDevices() {
      try {
        const response = await fetch('/api/devices', { signal: controller.signal })
        if (!response.ok) throw new Error(`Request failed (HTTP ${response.status}).`)
        const data: unknown = await response.json()
        if (!Array.isArray(data) || !data.every(isDevice)) {
          throw new Error('The server returned an invalid device list.')
        }
        setState({ kind: 'loaded', devices: data })
      } catch (error) {
        if (!controller.signal.aborted) {
          setState({
            kind: 'error',
            message: error instanceof Error ? error.message : 'An unexpected error occurred.',
          })
        }
      }
    }

    void loadDevices()
    return () => controller.abort()
  }, [])

  const devices = state.kind === 'loaded' ? state.devices : []
  const onlineCount = devices.filter((device) => device.status === 'online').length
  const metrics = [
    { label: 'Total Devices', value: devices.length, tone: 'total' },
    { label: 'Online Devices', value: onlineCount, tone: 'online' },
    { label: 'Offline Devices', value: devices.length - onlineCount, tone: 'offline' },
  ]

  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">N</span>
            <span>NetPulse</span>
          </div>
          <span className="topbar-label">Network overview</span>
        </div>
      </header>
      <main className="dashboard">
        <div className="page-heading">
          <p className="eyebrow">NETWORK MANAGEMENT</p>
          <h1>Device dashboard</h1>
          <p>Monitor your network devices and their current status.</p>
        </div>

        {state.kind === 'loading' && (
          <div className="state-message" role="status">Loading devices...</div>
        )}
        {state.kind === 'error' && (
          <div className="state-message error" role="alert">
            <strong>Unable to load devices.</strong> {state.message} Check that the API is running.
          </div>
        )}
        {state.kind === 'loaded' && (
          <>
            <section className="metrics" aria-label="Device overview">
              {metrics.map((metric) => (
                <article className={`metric-card ${metric.tone}`} key={metric.label}>
                  <h2>{metric.label}</h2>
                  <p>{metric.value}</p>
                </article>
              ))}
            </section>

            <section className="inventory" aria-labelledby="inventory-heading">
              <div className="inventory-heading">
                <div>
                  <h2 id="inventory-heading">Device inventory</h2>
                  <p>All registered devices in your network.</p>
                </div>
                <span className="device-count">{devices.length} devices</span>
              </div>
              {devices.length === 0 ? (
                <p className="empty-state" role="status">No devices found.</p>
              ) : (
                <div className="table-scroll" tabIndex={0} role="region" aria-label="Device inventory table">
                  <table>
                    <thead>
                      <tr>
                        <th scope="col">ID</th>
                        <th scope="col">Name</th>
                        <th scope="col">Type</th>
                        <th scope="col">IP address</th>
                        <th scope="col">Status</th>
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
    </>
  )
}

export default App
