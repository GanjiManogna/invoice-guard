import { useState } from 'react'
import { Check, Pencil, MinusCircle } from 'lucide-react'
import type { ExtractedField, ReviewedField } from '../types/invoice'
import { Dialog } from './ui'
import { applicabilityReasons, ReasonSelect } from './ReasonSelect'

const extractionLabels: Record<string, string> = { extracted: 'Extracted', not_present: 'Not found in document', unreadable: 'Unable to read', ambiguous: 'Multiple possible values', not_applicable: 'Not applicable', unknown: 'Unable to determine', invalid: 'Extraction issue' }
const reviewLabels: Record<string, string> = { unreviewed: 'Awaiting review', unresolved: 'Unresolved', confirmed: 'Confirmed', corrected: 'Corrected', confirmed_not_applicable: 'Confirmed not applicable' }

export function FieldReview({ label, original, current, onChange, editable, optional = false, numeric = false, id }: {
  label: string; original: ExtractedField; current: ReviewedField; onChange: (value: ReviewedField) => void; editable: boolean; optional?: boolean; numeric?: boolean; id: string
}) {
  const [mode, setMode] = useState<'correct' | 'na' | null>(null)
  const [value, setValue] = useState('')
  const [reason, setReason] = useState('')
  const invalidNumber = numeric && !!value.trim() && !/^-?\d{1,30}(\.\d{1,15})?$/.test(value.trim())
  function open(next: 'correct' | 'na') { setValue(current.value ?? ''); setReason(''); setMode(next) }
  return <div className="field-review" id={id} tabIndex={-1}>
    <div className="field-top"><strong>{label}</strong><span className={'review-label ' + current.review.status}>{reviewLabels[current.review.status]}</span></div>
    <div className="field-values"><div><small>{original.status === 'extracted' ? 'Original extraction' : extractionLabels[original.status]}</small><span>{original.value ?? '—'}</span></div>
      <div><small>Reviewed value</small><span>{current.value ?? '—'}</span></div></div>
    {(original.source_text || original.page_number || original.note) && <details className="evidence"><summary>AI-reported source information</summary>
      {original.source_text && <p>{original.source_text}</p>}{original.page_number && <p>Page {original.page_number}</p>}{original.note && <p>{original.note}</p>}</details>}
    {current.review.reason && <small className="muted">Reason: {current.review.reason}</small>}
    {editable && <div className="field-actions">
      {original.status === 'extracted' && original.value !== null && <button className="mini-button" onClick={() => onChange({ value: original.value, review: { status: 'confirmed', reason: null } })}><Check size={14} /> Confirm</button>}
      <button className="mini-button" onClick={() => open('correct')}><Pencil size={14} /> Correct</button>
      {optional && original.status !== 'extracted' && <button className="mini-button" onClick={() => open('na')}><MinusCircle size={14} /> Not applicable</button>}
      {current.review.status !== 'unreviewed' && <button className="mini-button" onClick={() => onChange({ value: original.status === 'extracted' ? original.value : null, review: { status: 'unreviewed', reason: null } })}>Reset review</button>}
    </div>}
    {mode && <Dialog title={mode === 'correct' ? 'Correct ' + label : 'Confirm non-applicability'} onClose={() => setMode(null)}>
      {mode === 'correct' ? <p>Compare with the original document. Correct extraction mistakes to match the supplier’s document.</p> :
        <p>Examine the original document before deciding. Missing information does not establish non-applicability{label === 'Tax' ? ', and a missing tax value does not establish tax exemption' : ''}.</p>}
      <form onSubmit={e => { e.preventDefault(); if (!reason.trim() || (mode === 'correct' && (!value.trim() || invalidNumber))) return
        onChange({ value: mode === 'na' ? null : value.trim(), review: { status: mode === 'na' ? 'confirmed_not_applicable' : 'corrected', reason: reason.trim() } }); setMode(null) }}>
        {mode === 'correct' && <label>Corrected value<input value={value} onChange={e => setValue(e.target.value)} required aria-invalid={invalidNumber} aria-describedby={invalidNumber ? 'decimal-error' : undefined} />
          {invalidNumber && <small id="decimal-error" role="alert">Enter a decimal value with up to 15 fractional digits.</small>}</label>}
        {mode === 'na' ? <ReasonSelect label="Reason this component does not apply" options={applicabilityReasons(id.replace('field-', ''))}
          supplierDetails onValidityChange={r => setReason(r ?? '')} /> :
          <label>Correction reason<textarea value={reason} onChange={e => setReason(e.target.value)} required maxLength={2000} /></label>}
        <div className="form-actions"><button type="button" className="button" onClick={() => setMode(null)}>Cancel</button><button className="button primary" disabled={!reason.trim() || (mode === 'correct' && (!value.trim() || invalidNumber))}>Save field</button></div>
      </form>
    </Dialog>}
  </div>
}
