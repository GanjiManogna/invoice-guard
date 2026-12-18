import { createContext, useContext, useEffect, useState, type ReactNode, type FormEvent } from 'react'
import { Eye, EyeOff, ShieldCheck } from 'lucide-react'
import { ApiError, json, request, setSessionToken } from '../api/client'

const LogoutContext = createContext<(() => void) | null>(null)
export function useDemoLogout() { return useContext(LogoutContext) }

export function DemoAccess({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<'loading' | 'development' | 'locked' | 'signed-in' | 'offline'>('loading')
  const [code, setCode] = useState('')
  const [visible, setVisible] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [expires, setExpires] = useState(0)
  useEffect(() => {
    let active = true
    request<{ required: boolean }>('/api/access/status').then(s => {
      if (active) setMode(s.required ? 'locked' : 'development')
    }).catch(() => { if (active) setMode('offline') })
    return () => { active = false }
  }, [])
  useEffect(() => {
    const expired = () => {
      setSessionToken(''); setExpires(0); setCode(''); setMode('locked')
      setError('Your session has expired. Please sign in again.')
    }
    window.addEventListener('invoiceguard-session-expired', expired)
    const timer = expires ? window.setTimeout(expired, Math.max(0, expires * 1000 - Date.now())) : undefined
    return () => { window.removeEventListener('invoiceguard-session-expired', expired); window.clearTimeout(timer) }
  }, [expires])
  async function signIn(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setBusy(true); setError('')
    try {
      const session = await request<{ token: string; expires_at: number }>('/api/access/login', json('POST', { code }))
      setSessionToken(session.token); setExpires(session.expires_at); setCode(''); setVisible(false); setMode('signed-in')
    } catch (e) { setError(e instanceof ApiError ? e.message : 'Access is unavailable.') }
    finally { setBusy(false) }
  }
  async function signOut() {
    try { await request('/api/access/logout', { method: 'POST' }) } finally {
      setSessionToken(''); setExpires(0); setError(''); setMode('locked')
    }
  }
  if (mode === 'development') return <>{children}</>
  if (mode === 'signed-in') return <LogoutContext.Provider value={() => void signOut().catch(() => {})}>{children}</LogoutContext.Provider>
  if (mode === 'loading' || mode === 'offline') return <main className="access-screen"><p>{mode === 'loading' ? 'Connecting to InvoiceGuard…' : 'InvoiceGuard is unavailable. Please refresh to try again.'}</p></main>
  return <main className="access-screen"><section className="access-card">
    <div className="brand-mark"><ShieldCheck size={24} /></div>
    <div className="eyebrow">DEMONSTRATION WORKSPACE</div>
    <h1>InvoiceGuard</h1><p className="muted">AI-powered invoice verification</p>
    <form onSubmit={e => void signIn(e)}>
      <label htmlFor="demo-code">Demo access code</label>
      <div className="access-input"><input id="demo-code" type={visible ? 'text' : 'password'} autoComplete="off" value={code} onChange={e => setCode(e.target.value)} required maxLength={256} />
        <button type="button" className="icon-button" aria-label={visible ? 'Hide access code' : 'Show access code'} onClick={() => setVisible(!visible)}>{visible ? <EyeOff size={18} /> : <Eye size={18} />}</button></div>
      {error && <p role="alert" className="access-error">{error}</p>}
      <button className="button primary" disabled={busy || !code}>{busy ? 'Accessing…' : 'Access InvoiceGuard'}</button>
    </form>
    <p className="fine-print">Use synthetic documents only. This workspace is for demonstration purposes.</p>
  </section></main>
}
