export type UserProfile = {
  id: number
  username: string
  role: 'admin' | 'viewer'
  is_active: boolean
  created_at: string
}

export function isUserProfile(value: unknown): value is UserProfile {
  if (typeof value !== 'object' || value === null) return false
  const user = value as Record<string, unknown>
  return Number.isInteger(user.id) && typeof user.username === 'string' &&
    (user.role === 'admin' || user.role === 'viewer') &&
    user.is_active === true && typeof user.created_at === 'string'
}
