import { AlertTriangle, CheckCircle2, ShieldAlert } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { Finding, FinancialIssue, Readiness } from '../types/invoice'
import { findingLabel, matchLabel } from '../utils/verificationText'
import { lifecycleLabels } from './ui'
import { reviewIssue } from './ReviewSummary'

export function FinancialFindings({ readiness, currency, stale = false }: { readiness: Readiness; currency?: string | null; stale?: boolean }) {
  const issues = readiness.financial?.issues.filter(issue => !reviewIssue(issue))
  return <section className="review-section"><h2>Financial verification</h2>
    {stale && <p className="stale-label">Last saved validation · refresh required</p>}
    {!issues ? <p className="muted">Financial checks unavailable.</p> : issues.length === 0 ? <p className={stale ? 'muted' : 'success-text'}>{!stale && <CheckCircle2 size={16} />} {stale ? 'No discrepancies in the last saved checks' : 'No financial discrepancies reported'}</p> :
      (['error', 'warning', 'info'] as const).map(severity => {
        const group = issues.filter(i => i.severity === severity)
        return group.length > 0 && <div key={severity}><h3 className="subheading">{severity === 'info' ? 'Information' : severity === 'error' ? 'Errors' : 'Warnings'}</h3>
          {group.map((issue, i) => <FinancialIssueCard key={issue.code + issue.field_path + i} issue={issue} currency={currency} />)}</div>
      })}
  </section>
}
function FinancialIssueCard({ issue, currency }: { issue: FinancialIssue; currency?: string | null }) {
  const field = /^(vendor_name|invoice_number|invoice_date|due_date|currency|subtotal|tax_amount|discount_amount|additional_charges|total_amount)$/.test(issue.field_path) ? 'field-' + issue.field_path : null
  const itemField = issue.field_path.split('.').at(-1)
  const target = field ?? (issue.line_item_id && itemField && ['description', 'quantity', 'unit_price', 'amount'].includes(itemField) ? 'item-' + issue.line_item_id + '-' + itemField : null)
  const amount = (value: string) => currency ? currency + ' ' + value : value
  return <div className={'finding ' + issue.severity}><div className="finding-title"><AlertTriangle size={16} /> <strong>{findingLabel(issue.code)}</strong></div>
    <p>{issue.message}</p>
    {(issue.expected != null || issue.actual != null || issue.difference != null) && <div className="finding-values">
      {issue.expected != null && <span>Expected <b>{amount(issue.expected)}</b></span>}{issue.actual != null && <span>Actual <b>{amount(issue.actual)}</b></span>}{issue.difference != null && <span>Difference <b>{amount(issue.difference)}</b></span>}</div>}
    <details className="evidence"><summary>Technical details</summary><small>{issue.severity} · {issue.code} · {issue.field_path}</small></details>
    {target && <button className="text-link" onClick={() => { const el = document.getElementById(target); const parent = el?.closest('details'); if (parent) parent.open = true; el?.scrollIntoView({ block: 'center', behavior: 'smooth' }); el?.focus() }}>Go to field</button>}
  </div>
}
export function DuplicateFindings({ readiness, onAcknowledge, editable, acknowledgements, stale = false }: { readiness: Readiness; onAcknowledge: (finding: Finding) => void; editable: boolean; acknowledgements: { fingerprint: string; reason: string }[]; stale?: boolean }) {
  return <section className="review-section"><h2>Duplicate verification</h2>
    {stale && <p className="stale-label">Last saved validation · refresh required</p>}
    {!readiness.duplicates ? <p className="muted">Duplicate checks unavailable.</p> : <>
      {Object.entries(readiness.duplicates.checks).filter(([, v]) => v.state !== 'completed').map(([name, v]) => <p className="muted" key={name}>{matchLabel(name)} check unavailable. {v.reason}</p>)}
      {readiness.findings.length === 0 && <p className={stale ? 'muted' : 'success-text'}>{!stale && <CheckCircle2 size={16} />} {readiness.duplicates.status === 'no_matches' ? (stale ? 'No matches in the last saved checks' : 'No duplicate matches found') : 'No findings returned'}</p>}
      {readiness.findings.map(entry => <div className={'finding ' + entry.finding.severity} key={entry.fingerprint}>
        <div className="finding-title"><ShieldAlert size={17} /><strong>{findingLabel(entry.finding.code)}</strong></div>
        {entry.finding.code === 'PREVIOUS_EXTRACTION_FAILED' && <p>This document was submitted before, but extraction failed.</p>}
        {entry.finding.match_types.includes('possible_duplicate') && <p>Compare the documents to determine whether these are separate invoices.</p>}
        <p>{entry.finding.vendor_name ?? '—'} · {entry.finding.invoice_number ?? '—'} · {entry.finding.invoice_date ?? '—'}</p>
        <small>{entry.finding.currency} {entry.finding.total_amount ?? '—'} · {lifecycleLabels[entry.finding.matched_status]}</small>
        <p className="muted">Match: {entry.finding.match_types.map(matchLabel).join('; ')}</p>
        <details className="evidence"><summary>Technical details</summary><small>{entry.finding.severity} · {entry.finding.code} · {entry.finding.match_types.join(', ')}</small></details>
        {entry.acknowledged && <p>Investigation: {acknowledgements.find(a => a.fingerprint === entry.fingerprint)?.reason ?? 'Recorded'}</p>}
        <div className="field-actions"><Link className="text-link" to={'/invoices/' + entry.finding.matched_invoice_id}>Open matched invoice</Link>
          {entry.acknowledged && <span className="review-label confirmed">Investigated</span>}
          {editable && entry.acknowledgeable && !entry.acknowledged && <button className="mini-button" onClick={() => onAcknowledge(entry)}>Investigate</button>}</div>
      </div>)}
    </>}
  </section>
}
