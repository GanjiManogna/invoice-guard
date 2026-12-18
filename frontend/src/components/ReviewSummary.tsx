import type { FinancialIssue, Reviewed, ReviewedField } from '../types/invoice'

const labels: Record<string, string> = { vendor_name: 'Supplier', invoice_number: 'Invoice number', invoice_date: 'Invoice date',
  due_date: 'Due date', currency: 'Currency', subtotal: 'Subtotal', tax_amount: 'Tax', discount_amount: 'Discount',
  additional_charges: 'Additional charges', total_amount: 'Invoice total', description: 'Description',
  quantity: 'Quantity', unit_price: 'Unit price', amount: 'Printed amount' }
const names = ['vendor_name', 'invoice_number', 'invoice_date', 'due_date', 'currency', 'subtotal', 'tax_amount',
  'discount_amount', 'additional_charges', 'total_amount'] as const
const itemNames = ['description', 'quantity', 'unit_price', 'amount'] as const
function resolved(field: ReviewedField) {
  return ['confirmed', 'corrected', 'confirmed_not_applicable'].includes(field.review.status)
}
export function outstandingFields(data: Reviewed | null) {
  if (!data) return []
  return [...names.map(name => ({ id: 'field-' + name, label: labels[name], field: data[name] })),
    ...data.line_items.items.flatMap(item => itemNames.map(name => ({ id: 'item-' + item.line_item_id + '-' + name,
      label: 'Line ' + item.original_position + ' · ' + labels[name], field: item[name] })))]
    .filter(entry => !resolved(entry.field))
}
export function reviewIssue(issue: FinancialIssue) {
  return reviewReason(issue.code)
}
export function reviewReason(code: string) {
  return ['FIELD_REVIEW_REQUIRED', 'DESCRIPTION_REVIEW_RECOMMENDED'].includes(code)
}
export function ReviewSummary({ data, issues, stale }: { data: Reviewed | null; issues: FinancialIssue[]; stale: boolean }) {
  const remaining = outstandingFields(data)
  const total = data ? 10 + data.line_items.items.length * 4 : 0
  return <section className="review-section" id="human-review"><h2>Human review requirements</h2>
    <p>{total - remaining.length} reviewed · {remaining.length} remaining</p>
    {stale && <p className="stale-label">Field progress is local. Server findings below are from the last saved version.</p>}
    {remaining.length > 0 && <ul className="review-links">{remaining.map(entry => <li key={entry.id}>
      <button className="text-link" onClick={() => {
        const el = document.getElementById(entry.id)
        const parent = el?.closest('details'); if (parent) parent.open = true
        el?.scrollIntoView({ block: 'center', behavior: 'smooth' }); el?.focus()
      }}>{entry.label}</button> · {entry.field.value == null ? 'No value recorded' : entry.field.review.status === 'unresolved' ? 'Unresolved' : 'Awaiting review'}
    </li>)}</ul>}
    {remaining.length === 0 && <p>All displayed fields have a review decision.</p>}
    {issues.length > 0 && <details className="evidence"><summary>Server review findings ({issues.length})</summary>
      {issues.map((issue, i) => <p key={i}>{issue.code} · {issue.field_path} · {issue.message}</p>)}</details>}
  </section>
}
