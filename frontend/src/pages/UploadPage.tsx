import { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { UploadCloud, FileText, X, ArrowRight } from 'lucide-react'
import { api } from '../api/invoices'
import { ApiError } from '../api/client'
import { useDocuments } from '../context/Documents'
import { fileProblem } from '../utils/files'
import { Loading, Notice } from '../components/ui'

export function UploadPage() {
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState('')
  const [failedId, setFailedId] = useState<string>()
  const [busy, setBusy] = useState(false)
  const [dragging, setDragging] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const lock = useRef(false)
  const documents = useDocuments()
  const navigate = useNavigate()
  async function loadExample(scenario: string) {
    if (lock.current) return
    lock.current = true; setBusy(true); setError('')
    try {
      const record = await api.demo(scenario)
      const blob = await api.demoDocument(scenario)
      await documents.attach(record.id, record.file.sha256, new File([blob], record.file.filename, { type: 'application/pdf' }))
      navigate('/invoices/' + record.id)
    }
    catch (e) { setError(e instanceof ApiError ? e.message : 'The example could not be loaded.') }
    finally { lock.current = false; setBusy(false) }
  }
  function select(selected?: File) {
    if (!selected || lock.current) return
    const problem = fileProblem(selected)
    setError(problem ?? ''); setFailedId(undefined); setFile(problem ? null : selected)
    if (input.current) input.current.value = ''
  }
  async function extract() {
    if (!file || lock.current) return
    lock.current = true; setBusy(true); setError(''); setFailedId(undefined)
    try {
      const record = await api.upload(file)
      try { await documents.attach(record.id, record.file.sha256, file) } catch { /* Review can reselect and verify the original. */ }
      navigate('/invoices/' + record.id)
    } catch (e) {
      const problem = e instanceof ApiError ? e : new ApiError('UNKNOWN', 'Extraction could not be completed.')
      setError(problem.message)
      if (problem.invoiceId) setFailedId(problem.invoiceId)
    } finally { lock.current = false; setBusy(false) }
  }
  return <div className="page narrow"><div className="eyebrow">INVOICE INTAKE</div>
    <div className="page-heading"><div><h1>Upload invoice</h1><p>Submit one supplier document for extraction and review.</p></div></div>
    <section className="panel padded">
      <h2>Choose a document</h2><p className="muted">PDF, PNG or JPEG · Maximum 10 MiB per file</p>
      <div className={'dropzone ' + (dragging ? 'dragging' : '')}
        onDragOver={e => { e.preventDefault(); if (!busy) setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={e => { e.preventDefault(); setDragging(false); if (e.dataTransfer.files.length !== 1) { setError('Choose one invoice at a time.'); return }; select(e.dataTransfer.files[0]) }}>
        <div className="empty-icon"><UploadCloud size={26} /></div><strong>Drag and drop an invoice here</strong><span className="muted">or choose a file from your device</span>
        <input ref={input} type="file" accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg" className="sr-only" tabIndex={-1} onChange={e => select(e.target.files?.[0])} />
        <button className="button" disabled={busy} onClick={() => input.current?.click()}>Browse files</button>
      </div>
      {file && <div className="selected-file"><FileText size={22} /><div><strong>{file.name}</strong><small>{(file.size / 1024).toFixed(1)} KiB</small></div>
        <button className="icon-button" aria-label="Remove selected file" disabled={busy} onClick={() => { setFile(null); setError(''); setFailedId(undefined) }}><X size={17} /></button></div>}
      {error && <Notice error>{error} <Link className="text-link" to="/invoices">Check invoice history</Link>{failedId && <> · <Link className="text-link" to={'/invoices/' + failedId}>View failed record</Link></>}</Notice>}
      {busy ? <Loading label="Extracting invoice information" /> : <div className="form-actions"><button className="button primary" disabled={!file} onClick={() => void extract()}>Extract invoice <ArrowRight size={16} /></button></div>}
      <p className="fine-print">Selecting a file stays on this device. Extract invoice sends it to the backend and Gemini for processing. InvoiceGuard does not permanently store the original file.</p>
    </section>
    <section className="panel padded" style={{ marginTop: 20 }}>
      <h2>Prepared synthetic examples</h2>
      <p className="muted">Offline prepared data for review. These examples do not call Gemini.</p>
      <div className="form-actions">{[
        ['valid', 'Valid invoice'], ['financial-discrepancy', 'Incorrect calculation'],
        ['missing-information', 'Missing information'], ['duplicate', 'Duplicate invoice'],
      ].map(([key, label]) => <button key={key} className="button" disabled={busy} onClick={() => void loadExample(key)}>{label}</button>)}</div>
      <p className="fine-print">To explore duplicate detection, approve the valid example through normal review, then load the duplicate.</p>
    </section>
  </div>
}
