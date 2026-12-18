import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { LayoutDashboard, Upload, Files, CircleHelp, ShieldCheck, LogOut } from 'lucide-react'
import { Dialog } from './ui'
import { api } from '../api/invoices'
import { useDemoLogout } from './DemoAccess'

export function Shell() {
  const logout = useDemoLogout()
  const [help, setHelp] = useState(false)
  const [connection, setConnection] = useState<'checking' | 'online' | 'offline'>('checking')
  const location = useLocation()
  const review = location.pathname.startsWith('/invoices/')
  useEffect(() => {
    const controller = new AbortController()
    api.health(controller.signal).then(result => {
      if (!controller.signal.aborted) setConnection(result.status === 'ok' ? 'online' : 'offline')
    }).catch(() => { if (!controller.signal.aborted) setConnection('offline') })
    return () => controller.abort()
  }, [])
  const links = [{ to: '/', label: 'Overview', icon: LayoutDashboard }, { to: '/upload', label: 'Upload invoice', icon: Upload }, { to: '/invoices', label: 'All invoices', icon: Files }]
  return <div className={'shell ' + (review ? 'review-shell' : '')}>
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><ShieldCheck size={23} /></div><div className="brand-text"><strong>InvoiceGuard</strong><small>Invoice verification &amp; review</small></div></div>
      <nav aria-label="Main navigation">{links.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} end={to === '/'} title={label} aria-label={label} className={({ isActive }) => 'nav-link ' + (isActive ? 'active' : '')}><Icon size={19} /><span>{label}</span></NavLink>)}
      <button className="nav-link help-link" title="Help & guidance" aria-label="Help & guidance" onClick={() => setHelp(true)}><CircleHelp size={19} /><span>Help &amp; guidance</span></button>
      {logout && <button className="nav-link" title="Log out" aria-label="Log out" onClick={logout}><LogOut size={19} /><span>Log out</span></button>}</nav>
      <div className="sidebar-foot" role="status"><span className={'connection-dot ' + connection} /> API {connection === 'checking' ? 'connecting' : connection === 'online' ? 'connected' : 'unavailable'}</div>
    </aside>
    <main className="main"><Outlet /></main>
    {help && <Dialog title="Help & guidance" onClose={() => setHelp(false)}>
      <p>Review with confidence. Upload an invoice, compare the extracted fields with the original, and confirm or correct each value. Validate the financial and duplicate findings before approving.</p>
      <ul className="help-list"><li>Extracted values still need human review.</li><li>Missing values are not zero.</li><li>Possible duplicates require investigation.</li><li>Approval records a decision and does not initiate payment.</li><li>Original documents are kept only in this browser session.</li></ul>
      <button className="button primary" onClick={() => setHelp(false)}>Done</button>
    </Dialog>}
  </div>
}
