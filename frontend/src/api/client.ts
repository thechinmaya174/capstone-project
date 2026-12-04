// All API paths are relative to the same-origin backend proxy, never caller-supplied URLs.
const backendPrefix = '/api'

export class ApiError extends Error {
  readonly status: number
  readonly fieldErrors: Record<string, string>

  constructor(message: string, status: number, fieldErrors: Record<string, string> = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

export type ApiClient = ReturnType<typeof createApiClient>

export function createApiClient(
  token: string | null,
  sessionSignal: AbortSignal,
  onUnauthorized: () => void,
) {
  return async function request(
    path: string,
    options: RequestInit = {},
  ): Promise<unknown> {
    const pathname = path.split('?')[0]
    if (!/^\/(auth|devices|alerts|analytics)(\/|\?|$)/.test(path) ||
      pathname.includes('\\') ||
      /(?:^|\/)(?:\.|%2e){1,2}(?:\/|$)/i.test(pathname) || path.includes('#')) {
      throw new Error('Invalid API path.')
    }
    const headers = new Headers(options.headers)
    headers.delete('Authorization')
    if (token) headers.set('Authorization', `Bearer ${token}`)
    const signal = options.signal
      ? AbortSignal.any([sessionSignal, options.signal])
      : sessionSignal
    let response: Response
    try {
      response = await fetch(`${backendPrefix}${path}`, {
        ...options,
        headers,
        signal,
        credentials: 'omit',
        redirect: 'error',
      })
    } catch (error) {
      if (signal.aborted) throw error
      throw new ApiError('Unable to reach NetPulse. Please try again.', 0)
    }
    if (signal.aborted) throw new DOMException('Request cancelled', 'AbortError')
    if (response.status === 401) {
      onUnauthorized()
      throw new ApiError('Your session has ended. Please sign in again.', 401)
    }
    if (response.status === 403) {
      throw new ApiError('You do not have permission to perform this action.', 403)
    }
    const text = await response.text()
    let payload: unknown
    try {
      payload = text ? JSON.parse(text) : null
    } catch {
      throw new ApiError('NetPulse returned an invalid response. Please try again.', response.status)
    }
    if (!response.ok) {
      // Do not display raw server messages or validation inputs, which may contain secrets.
      if (response.status === 422) {
        const fields: Record<string, string> = {}
        if (typeof payload === 'object' && payload !== null && 'detail' in payload &&
          Array.isArray(payload.detail)) {
          for (const error of payload.detail) {
            if (typeof error !== 'object' || error === null || !Array.isArray(error.loc)) continue
            const field: unknown = error.loc.at(-1)
            if (typeof field === 'string' &&
              ['device_id', 'name', 'device_type', 'ip_address'].includes(field)) {
              fields[field] = 'Check this value and try again.'
            }
          }
        }
        throw new ApiError('Check the supplied values and try again.', 422, fields)
      }
      throw new ApiError(
        response.status === 409
          ? 'A device with this ID already exists.'
          : 'The request could not be completed. Please try again.',
        response.status,
      )
    }
    if (signal.aborted) throw new DOMException('Request cancelled', 'AbortError')
    return payload
  }
}
