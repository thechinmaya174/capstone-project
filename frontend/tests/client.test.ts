import assert from 'node:assert/strict'
import { afterEach, test } from 'node:test'
import { ApiError, createApiClient } from '../src/api/client.ts'

const originalFetch = globalThis.fetch
afterEach(() => { globalThis.fetch = originalFetch })

test('only the configured proxy receives Bearer tokens; credentials and redirects are disabled', async () => {
  const calls: string[] = []
  globalThis.fetch = async (input, options) => {
    calls.push(String(input))
    assert.equal(new Headers(options?.headers).get('Authorization'), 'Bearer in-memory-test-token')
    assert.equal(options?.credentials, 'omit')
    assert.equal(options?.redirect, 'error')
    return Response.json([])
  }
  const api = createApiClient('in-memory-test-token', new AbortController().signal, () => {})
  await api('/devices')
  await api('/devices?search=..')
  await api('/devices/router..01/status', { method: 'PATCH' })
  for (const path of ['https://outside.example/devices', '//outside.example', '/devices/../secret', '/devices\\secret']) {
    await assert.rejects(api(path), /Invalid API path/)
  }
  assert.deepEqual(calls, ['/api/devices', '/api/devices?search=..', '/api/devices/router..01/status'])
})

test('401 ends the session while 403 preserves it and returns a safe permission error', async () => {
  let logouts = 0
  const api = createApiClient('test-token', new AbortController().signal, () => { logouts += 1 })
  globalThis.fetch = async () => Response.json({ detail: 'do-not-display' }, { status: 403 })
  await assert.rejects(api('/devices'), (error: unknown) =>
    error instanceof ApiError && error.status === 403 && !error.message.includes('do-not-display'))
  assert.equal(logouts, 0)
  globalThis.fetch = async () => Response.json({}, { status: 401 })
  await assert.rejects(api('/devices'), (error: unknown) => error instanceof ApiError && error.status === 401)
  assert.equal(logouts, 1)
})

test('422 errors never expose raw inputs or server messages; network errors are generic', async () => {
  const api = createApiClient(null, new AbortController().signal, () => {})
  globalThis.fetch = async () => Response.json({
    detail: [{ loc: ['body', 'device_id'], msg: 'sensitive-server-message', input: 'sensitive-input' }],
  }, { status: 422 })
  await assert.rejects(api('/devices'), (error: unknown) =>
    error instanceof ApiError && error.status === 422 &&
    error.fieldErrors.device_id === 'Check this value and try again.' &&
    !JSON.stringify(error).includes('sensitive'))
  globalThis.fetch = async () => { throw new TypeError('sensitive-network-details') }
  await assert.rejects(api('/devices'), (error: unknown) =>
    error instanceof ApiError && error.status === 0 && !error.message.includes('sensitive'))
})

test('aborted sessions ignore even a completed stale response', async () => {
  const controller = new AbortController()
  globalThis.fetch = async () => {
    controller.abort()
    return Response.json([{ device_id: 'stale' }])
  }
  const api = createApiClient('test-token', controller.signal, () => {})
  await assert.rejects(api('/devices'), { name: 'AbortError' })
})

test('login requests carry no Authorization header and invalid JSON is an explicit error', async () => {
  const api = createApiClient(null, new AbortController().signal, () => {})
  globalThis.fetch = async (_input, options) => {
    assert.equal(new Headers(options?.headers).has('Authorization'), false)
    return new Response('not json', { status: 200 })
  }
  await assert.rejects(api('/auth/login', { method: 'POST' }), /invalid response/)
})
