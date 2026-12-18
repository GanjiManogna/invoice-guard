import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useBlocker, useParams } from 'react-router-dom'
import { FileCheck2, FileText, ShieldCheck, ExternalLink } from 'lucide-react'
import { api } from '../api/invoices'
import { ApiError } from '../api/client'
import { useDocuments } from '../context/Documents'
import { FieldReview } from '../components/FieldReview'
import { PdfPreview } from '../components/PdfPreview'
import { ImagePreview } from '../components/ImagePreview'
import { ReviewSummary, reviewIssue, reviewReason } from '../components/ReviewSummary'
import { discardReasons, ReasonSelect } from '../components/ReasonSelect'
import { DuplicateFindings, FinancialFindings } from '../components/Findings'
import { Dialog, Loading, Notice, StatusBadge } from '../components/ui'
import type { FieldName, Finding, Invoice, ItemField, Readiness, Reviewed, ReviewedField } from '../types/invoice'
import { mayApprove, reviewProgress } from '../utils/review'
import { findingLabel, matchLabel, readinessLabels } from '../utils/verificationText'

const details: [FieldName, string][] = [['vendor_name', 'Supplier'], ['invoice_number', 'Invoice number'], ['invoice_date', 'Invoice date'], ['due_date', 'Due date'], ['currency', 'Currency']]
const totals: [FieldName, string][] = [['subtotal', 'Subtotal'], ['tax_amount', 'Tax'], ['discount_amount', 'Discount'], ['additional_charges', 'Additional charges'], ['total_amount', 'Invoice total']]
const items: [ItemField, string][] = [['description', 'Description'], ['quantity', 'Quantity'], ['unit_price', 'Unit price'], ['amount', 'Printed amount']]
const optional = new Set<FieldName>(['tax_amount', 'discount_amount', 'additional_charges'])
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

export function InvoiceReviewPage() {
  const { id = '' } = useParams()
  return <ReviewWorkspace key={id} id={id} />
}
function ReviewWorkspace({ id }: { id: string }) {
  const documents = useDocuments()
  const [invoice, setInvoice] = useState<Invoice | null>(null)
  const [draft, setDraft] = useState<Reviewed | null>(null)
  const [ready, setReady] = useState<Readiness | null>(null)
  const [validatedVersion, setValidatedVersion] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const [loading, setLoading] = useState(true)
  const [docState, setDocState] = useState<'unavailable' | 'verifying' | 'mismatch' | 'verified' | 'unsupported'>('unavailable')
  const [dialog, setDialog] = useState<'approve' | 'discard' | 'ack' | null>(null)
  const [finding, setFinding] = useState<Finding | null>(null)
  const [reason, setReason] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const [retained, setRetained] = useState('')
  const [conflict, setConflict] = useState<Reviewed | null>(null)
  const [tab, setTab] = useState<'document' | 'review'>('review')
  const [notice, setNotice] = useState('')
  const lock = useRef(false)
  const footerRef = useRef<HTMLElement>(null)
  const panelRef = useRef<HTMLDivElement>(null)
  const dirty = !!invoice && !same(draft, invoice.reviewed_data)
  const blocker = useBlocker(({ currentLocation, nextLocation }) => (dirty || !!conflict || !!busy) && currentLocation.pathname !== nextLocation.pathname)
  const originalFile = invoice ? documents.get(invoice.id, invoice.file.sha256) : undefined
  const verified = !!originalFile && docState === 'verified'
  const terminal = invoice?.status !== 'draft'
  const editable = !terminal && verified && !busy && !conflict
  const adopt = useCallback((record: Invoice) => {
    setInvoice(record); setDraft(record.reviewed_data ? structuredClone(record.reviewed_data) : null)
    setReady(null); setValidatedVersion(null)
  }, [])
  useEffect(() => {
    const controller = new AbortController()
    api.get(id, controller.signal).then(record => {
      if (controller.signal.aborted) return
      adopt(record)
      if (documents.get(record.id, record.file.sha256)) setDocState('verified')
      else {
        const examples: Record<string, string> = {
          'Prepared-SYN-001.pdf': 'valid', 'Prepared-SYN-004.pdf': 'financial-discrepancy',
          'Prepared-SYN-003.pdf': 'missing-information',
        }
        const scenario = examples[record.file.filename]
        if (scenario) void api.demoDocument(scenario).then(blob =>
          documents.attach(record.id, record.file.sha256, new File([blob], record.file.filename, { type: 'application/pdf' }))
        ).then(() => { if (!controller.signal.aborted) setDocState('verified') }).catch(() => {})
      }
    }).catch(e => { if (!controller.signal.aborted) setError(e.message) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
    // The document store is consulted on load and after explicit reselection.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, adopt])
  useEffect(() => {
    if (!dirty && !conflict && !busy) return
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = '' }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty, conflict, busy])
  useEffect(() => {
    const footer = footerRef.current
    const panel = panelRef.current
    if (!footer || !panel || typeof ResizeObserver === 'undefined') return
    const measure = () => panel.style.setProperty('--footer-space', footer.offsetHeight + 16 + 'px')
    const observer = new ResizeObserver(measure)
    observer.observe(footer); measure()
    return () => observer.disconnect()
  }, [invoice?.status])

  async function verify(file?: File) {
    if (!file || !invoice) return
    setDocState('verifying'); setError('')
    try { await documents.attach(invoice.id, invoice.file.sha256, file); setDocState('verified') }
    catch (e) { setDocState(!globalThis.crypto?.subtle ? 'unsupported' : 'mismatch'); setError(e instanceof Error ? e.message : 'Verification unavailable.') }
  }
  function changeField(name: FieldName, value: ReviewedField) {
    setDraft(d => d && ({ ...d, [name]: value })); setReady(null); setValidatedVersion(null); setNotice('')
  }
  function changeItem(itemId: string, name: ItemField, value: ReviewedField) {
    setDraft(d => d && ({ ...d, line_items: { ...d.line_items, items: d.line_items.items.map(item =>
      item.line_item_id === itemId ? { ...item, [name]: value } : item) } }))
    setReady(null); setValidatedVersion(null); setNotice('')
  }
  async function recover(problem: unknown) {
    const e = problem instanceof ApiError ? problem : new ApiError('UNKNOWN', 'The operation could not be completed.')
    setError(e.message)
    if (e.code === 'STALE_INVOICE_VERSION' || e.code === 'STALE_WARNING' || e.code === 'INVALID_LIFECYCLE_TRANSITION' ||
      e.code === 'APPROVAL_BLOCKED' || e.code === 'DUPLICATE_APPROVAL_CONFLICT') {
      try {
        const latest = await api.get(id)
        if (dirty && draft) setConflict(structuredClone(draft))
        adopt(latest); setDialog(null)
      } catch { setReady(null); setValidatedVersion(null) }
    }
  }
  async function operate(name: string, action: () => Promise<void>) {
    if (lock.current) return false
    lock.current = true; setBusy(name); setError(''); setNotice('')
    try { await action(); return true } catch (e) { await recover(e); return false }
    finally { lock.current = false; setBusy('') }
  }
  async function save(validate: boolean) {
    if (!invoice || !draft || !editable) return false
    return operate(validate ? 'Saving and validating' : 'Saving review', async () => {
      let current = invoice
      if (dirty) {
        current = await api.review(id, invoice.version, draft)
        adopt(current); setNotice('Review saved.')
      }
      if (validate) {
        try { const result = await api.validate(id, current.version); setReady(result); setValidatedVersion(current.version); setNotice('Validation complete.') }
        catch (e) { setReady(null); setValidatedVersion(null); throw e }
      }
    })
  }
  function validate() {
    if (!invoice || dirty || terminal) return
    void operate('Validating', async () => { setReady(await api.validate(id, invoice.version)); setValidatedVersion(invoice.version); setNotice('Validation complete.') })
  }
  function openDialog(type: 'approve' | 'discard' | 'ack', entry?: Finding) {
    setReason(''); setConfirmed(false); setRetained(''); setFinding(entry ?? null); setDialog(type)
  }
  async function submitDialog() {
    if (!invoice || !dialog || dirty || terminal) return
    if (dialog === 'approve' && (!confirmed || !verified || !ready?.can_approve || validatedVersion !== invoice.version)) return
    if (dialog !== 'approve' && !reason.trim()) return
    await operate('Saving decision', async () => {
      let result: Invoice
      if (dialog === 'approve') result = await api.approve(id, invoice.version)
      else if (dialog === 'discard') result = await api.discard(id, invoice.version, reason.trim(), retained || undefined)
      else if (finding) result = await api.acknowledge(id, invoice.version, finding.fingerprint, reason.trim())
      else return
      adopt(result); setDialog(null); setNotice(dialog === 'approve' ? 'Invoice approved. No payment was initiated.' : dialog === 'discard' ? 'Draft discarded.' : 'Investigation recorded.')
    })
  }
  if (loading) return <div className="page"><Loading label="Loading invoice" /></div>
  if (!invoice) return <div className="page"><h1>Invoice unavailable</h1><Notice error>{error || 'Invoice not found.'}</Notice><Link className="text-link" to="/invoices">Return to all invoices</Link></div>
  const original = invoice.original_extraction
  const { completed: progress, total } = reviewProgress(draft)
  const canApprove = mayApprove(invoice, ready, validatedVersion, verified, dirty, !!busy, !!conflict)
  const why = !verified ? 'Verify the original document first.' : dirty ? 'Save and validate your changes.' : conflict ? 'Review the latest version first.' :
    validatedVersion !== invoice.version ? 'Run validation on the current version.' : !ready?.can_approve ? 'Resolve the server-reported findings.' : ''
  const shown = ready ?? invoice.readiness
  const approved = invoice.status === 'approved' && !!invoice.approved_at
  const savedProgress = reviewProgress(invoice.reviewed_data)
  const reviewed = approved || (!!invoice.reviewed_at && savedProgress.total > 0 && savedProgress.completed === savedProgress.total && !dirty)
  const validated = approved || (validatedVersion === invoice.version && !!ready?.can_approve && !dirty)
  const stages = [invoice.extraction_outcome !== 'failed', reviewed, validated, approved]
  return <div className="workspace">
    <div className="workspace-head"><div className="breadcrumb"><Link to="/invoices">All invoices</Link> / Review workspace</div>
      <div className="page-heading"><div><h1>{draft?.invoice_number.value ?? invoice.file.filename}</h1><p>{draft?.vendor_name.value ?? 'Supplier unavailable'}</p></div>
        <div className="head-badges"><StatusBadge status={invoice.status} />{dirty && <span className="badge unsaved">Unsaved changes</span>}</div></div>
      <div className="steps" aria-label="Invoice workflow">{['Extract', 'Review', 'Validate', 'Approve'].map((s, i) => <span key={s} className={stages[i] ? 'step done' : 'step'}
        title={i === 2 && approved ? 'Validation completion is inferred from recorded approval. Historical check details are unavailable.' : undefined}>{i + 1}. {s}{stages[i] && <span className="sr-only"> completed</span>}</span>)}</div>
      {approved && <p className="fine-print">Validation completion is inferred from recorded approval. Individual historical check results are unavailable.</p>}
      {invoice.file.filename.startsWith('Prepared-SYN-') && <Notice>Prepared synthetic example. Extraction data is pre-extracted for demonstration and was not generated live.</Notice>}
      {error && <Notice error>{error}</Notice>}{notice && <Notice>{notice}</Notice>}
      {dirty && <p className="stale-label" role="status">Your review has changed. Save and validate to refresh financial and duplicate checks.</p>}
      {conflict && <Notice error>A newer version was loaded. <button className="text-link" onClick={() => setDialog(null)}>Inspect latest record</button>
        <details><summary>Inspect unsaved local values</summary><pre className="comparison">{JSON.stringify(conflict, null, 2)}</pre></details>
        <button className="button" onClick={() => { setConflict(null); setError(''); setNotice('Latest version retained. Review it before editing.') }}>Discard local changes and use latest</button></Notice>}
    </div>
    <div className="mobile-tabs"><button className={'button ' + (tab === 'document' ? 'primary' : '')} onClick={() => setTab('document')}>Document</button>
      <button className={'button ' + (tab === 'review' ? 'primary' : '')} onClick={() => setTab('review')}>Review</button></div>
    <div className="workspace-grid">
      <section className={'document-panel ' + (tab === 'document' ? 'mobile-visible' : '')}>
        <div className="panel-heading"><h2>Original document</h2><FileText size={18} /></div>
        <p className="doc-name">{invoice.file.filename}</p>
        {verified && originalFile ? <>
          <p className="success-text"><FileCheck2 size={16} /> Original document verified</p>
          <a className="text-link" href={originalFile.url} target="_blank" rel="noreferrer">Open original <ExternalLink size={14} /></a>
          {originalFile.file.type === 'application/pdf' || /\.pdf$/i.test(originalFile.file.name) ?
            <PdfPreview url={originalFile.url} /> :
            <ImagePreview key={originalFile.url} url={originalFile.url} />}
        </> : <div className="empty doc-empty"><div className="empty-icon"><ShieldCheck size={24} /></div>
          <strong>{docState === 'verifying' ? 'Verifying document' : docState === 'mismatch' ? 'Document does not match' : docState === 'unsupported' ? 'Verification unavailable' : 'Original document unavailable'}</strong>
          <p>Reselect the original to verify its SHA-256 before reviewing or approving.</p>
          <label className="button file-select">Reselect original<input type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={e => { void verify(e.target.files?.[0]); e.target.value = '' }} /></label></div>}
      </section>
      <div ref={panelRef} className={'review-panel ' + (tab === 'review' ? 'mobile-visible' : '')}>
        {invoice.status === 'extraction_failed' && <Notice error>Extraction failed. <Link className="text-link" to="/upload">Return to upload</Link></Notice>}
        {invoice.status === 'approved' && <Notice>Approved {invoice.approved_at && new Date(invoice.approved_at).toLocaleString()}. Approval does not initiate payment.</Notice>}
        {invoice.status === 'discarded' && <Notice>Discarded {invoice.discarded_at && new Date(invoice.discarded_at).toLocaleString()}. {invoice.discard_reason}
          {invoice.retained_invoice_id && <Link className="text-link" to={'/invoices/' + invoice.retained_invoice_id}> Open retained invoice</Link>}</Notice>}
        {draft && original && <>
          <section className="review-section"><div className="section-head"><h2>Review progress</h2><strong>{progress} / {total} fields</strong></div>
            <progress value={progress} max={total || 1} /><p className="muted">Review progress only. The server determines approval readiness.</p>
            <p className="fine-print">Correct extraction mistakes to match the original document. Preserve incorrect amounts printed by the supplier.</p></section>
          <section className="review-section"><h2>Invoice details</h2>{details.map(([name, label]) => <FieldReview key={name} id={'field-' + name} label={label} original={original[name]} current={draft[name]} editable={!!editable} onChange={v => changeField(name, v)} />)}</section>
          <section className="review-section"><h2>Line items <span className="count">{draft.line_items.items.length}</span></h2>
            {draft.line_items.items.map(item => {
              const source = original.line_items.items.find(i => i.line_item_id === item.line_item_id)
              return source && <details className="line-item" key={item.line_item_id}><summary>Line {item.original_position} · {item.description.value ?? 'Unresolved'}</summary>
                {items.map(([name, label]) => <FieldReview key={name} id={'item-' + item.line_item_id + '-' + name} label={label} original={source[name]} current={item[name]} numeric={name !== 'description'} editable={!!editable} onChange={v => changeItem(item.line_item_id, name, v)} />)}</details>
            })}
            {!draft.line_items.items.length && <p className="muted">No line items available.</p>}</section>
          <section className="review-section"><h2>Financial totals</h2>{totals.map(([name, label]) => <FieldReview key={name} id={'field-' + name} label={label} original={original[name]} current={draft[name]} numeric editable={!!editable} optional={optional.has(name)} onChange={v => changeField(name, v)} />)}</section>
        </>}
        {!terminal && draft && <ReviewSummary data={draft} stale={dirty} issues={shown.financial?.issues.filter(reviewIssue) ?? []} />}
        <FinancialFindings readiness={shown} stale={dirty} currency={invoice.reviewed_data?.currency.value} />
        <DuplicateFindings readiness={shown} stale={dirty} acknowledgements={invoice.warning_acknowledgements} editable={!!editable && !dirty} onAcknowledge={entry => openDialog('ack', entry)} />
        <section className="review-section"><h2>Approval readiness</h2><p className="strong">{terminal ? readinessLabels.not_applicable : dirty || validatedVersion !== invoice.version ? 'Validation required' : readinessLabels[shown.status]}</p>
          {!terminal && !dirty && shown.reasons.length > 0 && <ul className="reason-list">
            {shown.reasons.some(reviewReason) && <li><a className="text-link" href="#human-review">Review required fields</a></li>}
            {shown.reasons.filter(r => !reviewReason(r)).map(r => <li key={r}>{findingLabel(r)}</li>)}</ul>}
          {!terminal && shown.reasons.length > 0 && <details className="evidence"><summary>Technical reason codes</summary><small>{shown.reasons.join(', ')}</small></details>}
          <p className="muted">Approval records a decision in InvoiceGuard. It does not initiate payment.</p></section>
        {!terminal && <footer ref={footerRef} className="action-footer">
          {busy && <Loading label={busy} />}
          <div className="actions"><button className="button" disabled={!editable || !dirty} onClick={() => void save(false)}>Save review</button>
            <button className={dirty ? 'button primary' : 'button'} disabled={!editable} onClick={() => void save(true)}>Save &amp; validate</button>
            <button className="button" disabled={dirty || !!busy || !!conflict} onClick={validate}>Validate</button>
            <button className="button primary" disabled={!canApprove} onClick={() => openDialog('approve')}>Approve invoice</button></div>
          {!canApprove && <p className="fine-print">{why}</p>}
          <button className="text-link danger-text" disabled={dirty || !!busy || !!conflict} onClick={() => openDialog('discard')}>Discard draft</button>
        </footer>}
      </div>
    </div>
    {dialog && <Dialog title={dialog === 'approve' ? 'Confirm invoice approval' : dialog === 'discard' ? 'Discard draft' : 'Investigate possible duplicate'} onClose={() => { if (!busy) setDialog(null) }}>
      <p>{draft?.vendor_name.value ?? invoice.file.filename} · {draft?.invoice_number.value ?? '—'} · {draft?.currency.value} {draft?.total_amount.value ?? '—'}</p>
      <form onSubmit={e => { e.preventDefault(); void submitDialog() }}>
        {dialog === 'approve' ? <><p>Server readiness is ready. Approval does not initiate payment.</p><label className="check-label"><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} /> I verified that the original is an invoice, not a quotation, delivery note or credit note, and reviewed the extracted information and outstanding findings.</label></> :
          <>{dialog === 'ack' && finding && <p>Matched invoice {finding.finding.invoice_number ?? finding.finding.matched_invoice_id} · {finding.finding.vendor_name ?? '—'} · {finding.finding.invoice_date ?? '—'} · {finding.finding.currency} {finding.finding.total_amount ?? '—'} · {finding.finding.match_types.map(matchLabel).join(', ')} · {findingLabel(finding.finding.code)}</p>}
          {dialog === 'discard' && <><p>Original evidence and history remain stored.</p><label>Retained matching invoice (optional)
            <select value={retained} onChange={e => setRetained(e.target.value)}><option value="">None</option>
              {Array.from(new Map(shown.findings.filter(f => ['draft', 'approved'].includes(f.finding.matched_status)).map(f => [f.finding.matched_invoice_id, f])).values()).map(f =>
                <option key={f.finding.matched_invoice_id} value={f.finding.matched_invoice_id}>{f.finding.invoice_number ?? f.finding.matched_invoice_id}</option>)}</select></label>
            <ReasonSelect label="Discard reason" options={discardReasons} onValidityChange={r => setReason(r ?? '')} /></>}
          {dialog === 'ack' && <label>Investigation reason<textarea required maxLength={2000} value={reason} onChange={e => setReason(e.target.value)} /></label>}</>}
        <div className="form-actions"><button className="button" type="button" disabled={!!busy} onClick={() => setDialog(null)}>Cancel</button>
          <button className="button primary" disabled={!!busy || (dialog === 'approve' ? !confirmed : !reason.trim())}>{dialog === 'approve' ? 'Confirm approval' : dialog === 'discard' ? 'Discard draft' : 'Record investigation'}</button></div>
      </form>
    </Dialog>}
    {blocker.state === 'blocked' && <Dialog title="Leave review workspace?" onClose={() => blocker.reset()}>
      <p>{busy ? 'An operation is in progress. Stay until it finishes.' : 'Your local changes have not been saved.'}</p>
      <div className="form-actions"><button className="button" onClick={() => blocker.reset()}>Stay</button>
        {!busy && <><button className="button" onClick={() => blocker.proceed()}>Discard local changes &amp; leave</button>
          {dirty && editable && <button className="button primary" onClick={() => { void save(false).then(ok => { if (ok) blocker.proceed(); else blocker.reset() }) }}>Save &amp; leave</button>}</>}</div>
    </Dialog>}
  </div>
}
