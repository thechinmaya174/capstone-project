import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { createApiClient } from '../api/client'
import { AuthContext, type AuthSession } from './AuthContext'
import { isUserProfile } from './types'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<AuthSession | null>(null)
  const activeRequest = useRef<AbortController | null>(null)

  const logout = useCallback(() => {
    activeRequest.current?.abort()
    activeRequest.current = null
    setSession(null)
  }, [])

  useEffect(() => logout, [logout])

  async function login(username: string, password: string) {
    logout()
    const controller = new AbortController()
    activeRequest.current = controller
    try {
      const publicApi = createApiClient(null, controller.signal, () => {})
      const result = await publicApi('/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      })
      if (typeof result !== 'object' || result === null || !('access_token' in result) ||
        typeof result.access_token !== 'string' || !result.access_token ||
        !('token_type' in result) || result.token_type !== 'bearer') {
        throw new Error('Invalid authentication response.')
      }
      const api = createApiClient(result.access_token, controller.signal, () => {
        if (activeRequest.current === controller) logout()
      })
      const user = await api('/auth/me')
      if (!isUserProfile(user)) throw new Error('Invalid profile response.')
      if (!controller.signal.aborted && activeRequest.current === controller) {
        setSession({ user, api })
      }
    } catch (error) {
      controller.abort()
      if (activeRequest.current === controller) activeRequest.current = null
      throw error
    }
  }

  return <AuthContext.Provider value={{ session, login, logout }}>{children}</AuthContext.Provider>
}
