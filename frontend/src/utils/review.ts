import type { Invoice, Readiness, Reviewed, ReviewedField } from '../types/invoice'

export function reviewProgress(data: Reviewed | null) {
  if (!data) return { completed: 0, total: 0 }
  const fields: ReviewedField[] = [data.vendor_name, data.invoice_number, data.invoice_date, data.due_date, data.currency,
    data.subtotal, data.tax_amount, data.discount_amount, data.additional_charges, data.total_amount,
    ...data.line_items.items.flatMap(i => [i.description, i.quantity, i.unit_price, i.amount])]
  return { completed: fields.filter(f => ['confirmed', 'corrected', 'confirmed_not_applicable'].includes(f.review.status)).length, total: fields.length }
}
export function mayApprove(invoice: Invoice | null, ready: Readiness | null, validatedVersion: number | null,
  verified: boolean, dirty: boolean, busy: boolean, conflict: boolean) {
  return !!invoice && invoice.status === 'draft' && verified && !dirty && !busy && !conflict &&
    validatedVersion === invoice.version && ready?.can_approve === true
}
