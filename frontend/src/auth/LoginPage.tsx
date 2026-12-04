import { useState, type FormEvent } from 'react'
import { useAuth } from './AuthContext'

export function LoginPage() {
  const { login } = useAuth()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (loading) return
    setLoading(true)
    setError('')
    try {
      await login(username.trim(), password)
    } catch {
      setError('Unable to sign in. Check your credentials and connection, then try again.')
    } finally {
      setPassword('')
      setLoading(false)
    }
  }

  return (
    <main className="login-page">
      <section className="login-intro" aria-labelledby="netpulse-title">
        <div className="brand login-brand"><span className="brand-mark" aria-hidden="true">N</span>NetPulse</div>
        <p className="login-kicker">NETWORK VISIBILITY, SIMPLIFIED</p>
        <h1 id="netpulse-title">Your network.<br />One clear view.</h1>
        <p>Monitor device health, follow alerts, and keep your inventory connected.</p>
        <div className="login-pulse" aria-hidden="true"><span /><span /><span /><span /><span /></div>
      </section>
      <section className="login-card" aria-labelledby="login-title">
        <p className="eyebrow">WELCOME TO NETPULSE</p>
        <h2 id="login-title">Sign in</h2>
        <p className="login-description">Use your NetPulse account to access your dashboard.</p>
        <form onSubmit={submit} aria-busy={loading}>
          <label htmlFor="login-username">Username</label>
          <input id="login-username" name="username" autoComplete="username"
            autoCapitalize="none" spellCheck={false} required maxLength={64}
            value={username} disabled={loading}
            onChange={(event) => setUsername(event.target.value)} />
          <label htmlFor="login-password">Password</label>
          <div className="password-field">
            <input id="login-password" name="password"
              type={showPassword ? 'text' : 'password'} autoComplete="current-password"
              required maxLength={1024} value={password} disabled={loading}
              onChange={(event) => setPassword(event.target.value)} />
            <button type="button" aria-controls="login-password" aria-pressed={showPassword}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              onClick={() => setShowPassword((value) => !value)}>
              {showPassword ? 'Hide' : 'Show'}
            </button>
          </div>
          {error && <p className="form-error" role="alert">{error}</p>}
          <button className="primary-button login-submit" disabled={loading} type="submit">
            {loading ? 'Signing in...' : 'Sign in'}
          </button>
          <p className="login-note" role="status">{loading ? 'Verifying your account...' : 'Access is limited to authorized users.'}</p>
        </form>
      </section>
    </main>
  )
}
