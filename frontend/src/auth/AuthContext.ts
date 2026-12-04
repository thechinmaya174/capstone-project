import { createContext, useContext } from 'react'
import { type ApiClient } from '../api/client'
import { type UserProfile } from './types'

export type AuthSession = { user: UserProfile; api: ApiClient }
type AuthValue = {
  session: AuthSession | null
  login: (username: string, password: string) => Promise<void>
  logout: () => void
}

export const AuthContext = createContext<AuthValue | null>(null)

export function useAuth(): AuthValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('AuthProvider is required.')
  return context
}
