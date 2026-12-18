import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { FileText, Upload, CheckCircle2, FileX, Archive, ArrowRight, Search } from 'lucide-react'
import { api } from '../api/invoices'
import type { InvoiceSummary, Lifecycle } from '../types/invoice'
import { money } from '../utils/files'
import { Loading, Notice, StatusBadge, lifecycleLabels } from '../components/ui'

function useRecords() {
  const [records, setRecords] = useState<InvoiceSummary[] | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setRecords(null); setError('')
    async function load() {
      const all: InvoiceSummary[] = []
      for (let offset = 0; offset < 1000; offset += 100) {
        const page = await api.list(100, offset, controller.signal)
        all.push(...page)
        if (page.length < 100) break
      }
      if (!controller.signal.aborted) setRecords(all)
    }
    void load().catch(e => { if (!controller.signal.aborted) setError(e.message) })
    return () => controller.abort()
  }, [attempt])
  return { records, error, retry: () => setAttempt(n => n + 1) }
}
function RecordTable({ records }: { records: InvoiceSummary[] }) {
  return <div className="table-wrap"><table><thead><tr><th>Invoice</th><th>Supplier</th><th>Invoice date</th><th className="amount">Total</th><th>Status</th><th>Updated</th><th><span className="sr-only">Action</span></th></tr></thead>
    <tbody>{records.map(r => <tr key={r.id}><td className="strong">{r.invoice_number ?? r.filename}</td><td>{r.vendor_name ?? '—'}</td><td>{r.invoice_date ?? '—'}</td>
      <td className="amount">{money(r.total_amount, r.currency)}</td><td><StatusBadge status={r.status} /></td><td>{new Date(r.updated_at).toLocaleDateString()}</td>
      <td><Link className="text-link" to={'/invoices/' + r.id} aria-label={'Open invoice ' + (r.invoice_number ?? r.filename)}>Open <ArrowRight size={14} /></Link></td></tr>)}</tbody></table></div>
}
function LoadError({ error, retry }: { error: string; retry: () => void }) {
  return <Notice error>{error} <button className="text-link" onClick={retry}>Try again</button></Notice>
}
const cards = [
  { status: 'draft', label: 'Active drafts', icon: FileText },
  { status: 'approved', label: 'Approved', icon: CheckCircle2 },
  { status: 'extraction_failed', label: 'Extraction failed', icon: FileX },
  { status: 'discarded', label: 'Discarded', icon: Archive },
] as const
export function DashboardPage() {
  const { records, error, retry } = useRecords()
  return <div className="page">
    <div className="eyebrow">REVIEW WITH CONFIDENCE</div>
    <div className="page-heading"><div><h1>Invoice overview</h1><p>Verify supplier invoices, investigate discrepancies and prevent duplicate approvals.</p></div>
      <Link className="button primary" to="/upload"><Upload size={17} /> Upload invoice</Link></div>
    {error ? <LoadError error={error} retry={retry} /> : !records ? <Loading /> : <>
      <div className="stats">{cards.map(({ status, label, icon: Icon }) => <div className="stat" key={status}>
        <div className={'stat-icon ' + status}><Icon size={20} /></div><span>{label}</span><strong>{records.filter(r => r.status === status).length}</strong>
      </div>)}</div>
      {records.length === 1000 && <p className="muted">Counts cover the latest 1,000 loaded records.</p>}
      <section className="panel"><div className="panel-heading"><div><h2>Recent invoices</h2><p>Latest activity in your workspace</p></div><Link className="text-link" to="/invoices">View all invoices <ArrowRight size={15} /></Link></div>
        {records.length ? <RecordTable records={records.slice(0, 8)} /> : <div className="empty"><div className="empty-icon"><FileText size={24} /></div><h3>No invoices yet</h3><p>Upload your first supplier invoice to get started.</p><Link className="button primary" to="/upload"><Upload size={16} /> Upload invoice</Link></div>}
      </section>
    </>}
  </div>
}
export function InvoiceHistoryPage() {
  const { records, error, retry } = useRecords()
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('all')
  const [page, setPage] = useState(0)
  const filtered = useMemo(() => (records ?? []).filter(r => (status === 'all' || r.status === status) &&
    [r.invoice_number, r.vendor_name, r.filename].some(v => v?.toLowerCase().includes(query.toLowerCase().trim()))), [records, query, status])
  const pages = Math.max(1, Math.ceil(filtered.length / 12))
  const current = Math.min(page, pages - 1)
  return <div className="page"><div className="eyebrow">COUNCIL WORKSPACE</div>
    <div className="page-heading"><div><h1>All invoices</h1><p>Browse and investigate supplier invoice records.</p></div><Link className="button primary" to="/upload"><Upload size={17} /> Upload invoice</Link></div>
    <section className="panel"><div className="filters"><label className="search-input"><Search size={17} /><input placeholder="Search supplier, number or filename" value={query} onChange={e => { setQuery(e.target.value); setPage(0) }} /></label>
      <label>Status <select value={status} onChange={e => { setStatus(e.target.value); setPage(0) }}><option value="all">All statuses</option>{(Object.keys(lifecycleLabels) as Lifecycle[]).map(s => <option key={s} value={s}>{lifecycleLabels[s]}</option>)}</select></label></div>
      <p className="scope-note">Search and filters cover the latest 1,000 loaded records.</p>
      {error ? <LoadError error={error} retry={retry} /> : !records ? <Loading /> : filtered.length ? <>
        <RecordTable records={filtered.slice(current * 12, (current + 1) * 12)} /><div className="pagination"><span>Page {current + 1} of {pages} · {filtered.length} records</span>
          <button className="button" disabled={!current} onClick={() => setPage(current - 1)}>Previous</button><button className="button" disabled={current + 1 >= pages} onClick={() => setPage(current + 1)}>Next</button></div>
      </> : <div className="empty"><h3>{records.length ? 'No matching invoices' : 'No invoices yet'}</h3><p>{records.length ? 'Try a different search or status.' : 'Upload an invoice to begin.'}</p></div>}
    </section>
  </div>
}
