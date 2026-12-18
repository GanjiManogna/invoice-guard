import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { applicabilityReasons, discardReasons, ReasonSelect } from './ReasonSelect'
import { FieldReview } from './FieldReview'
import { ImagePreview } from './ImagePreview'
import { FinancialFindings } from './Findings'
import { outstandingFields, reviewIssue, ReviewSummary } from './ReviewSummary'
import type { ExtractedField, FinancialIssue, Readiness, Reviewed, ReviewedField } from '../types/invoice'

function ReasonForm({ field }: { field?: string }) {
  const [reason, setReason] = useState<string | null>(null)
  return <><ReasonSelect label="Reason" options={field ? applicabilityReasons(field) : discardReasons}
    supplierDetails={!!field} onValidityChange={setReason} />
    <button disabled={!reason}>Submit</button><output>{reason}</output></>
}
describe('structured reasons', () => {
  it('requires an explicit discard selection and combines optional notes', () => {
    render(<ReasonForm />)
    expect(screen.getByLabelText('Reason')).toHaveValue('')
    expect(screen.getByText('Submit')).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Reason'), { target: { value: 'Duplicate invoice' } })
    expect(screen.getByText('Submit')).toBeEnabled()
    fireEvent.change(screen.getByLabelText('Additional notes (optional)'), { target: { value: 'Same file' } })
    expect(screen.getByRole('status')).toHaveTextContent('Duplicate invoice — Same file')
  })
  it('requires a nonblank custom discard explanation', () => {
    render(<ReasonForm />)
    fireEvent.change(screen.getByLabelText('Reason'), { target: { value: 'Other reason' } })
    fireEvent.change(screen.getByLabelText('Custom explanation'), { target: { value: '  ' } })
    expect(screen.getByText('Submit')).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Custom explanation'), { target: { value: 'Wrong account' } })
    expect(screen.getByRole('status')).toHaveTextContent('Wrong account')
  })
  it.each([['tax_amount', 'Tax'], ['discount_amount', 'Discount'], ['additional_charges', 'Additional charges']])(
    'provides field-specific reasons for %s', (field, label) => {
      render(<ReasonForm field={field} />)
      expect(screen.getByRole('option', { name: label + ' explicitly marked as not applicable' })).toBeInTheDocument()
      expect(screen.getByText('Submit')).toBeDisabled()
    })
  it('requires supporting supplier details and custom explanations', () => {
    render(<ReasonForm field="tax_amount" />)
    fireEvent.change(screen.getByLabelText('Reason'), { target: { value: 'Non-applicability confirmed with the supplier' } })
    expect(screen.getByText('Submit')).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Supporting supplier details (required)'), { target: { value: 'Contact confirmed' } })
    expect(screen.getByText('Submit')).toBeEnabled()
    fireEvent.change(screen.getByLabelText('Reason'), { target: { value: 'Other reason' } })
    expect(screen.getByText('Submit')).toBeDisabled()
  })
  it('cancels non-applicability without changing missing evidence', () => {
    const change = vi.fn()
    const original: ExtractedField = { value: null, status: 'not_present', source_text: null, page_number: null, note: null }
    const current: ReviewedField = { value: null, review: { status: 'unreviewed', reason: null } }
    render(<FieldReview id="field-tax_amount" label="Tax" original={original} current={current} editable optional onChange={change} />)
    fireEvent.click(screen.getByRole('button', { name: 'Not applicable' }))
    expect(screen.getByText(/missing tax value does not establish tax exemption/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(change).not.toHaveBeenCalled()
    expect(current.value).toBeNull()
  })
})

const empty: ReviewedField = { value: null, review: { status: 'unreviewed', reason: null } }
function data(): Reviewed {
  return { ...Object.fromEntries(['vendor_name', 'invoice_number', 'invoice_date', 'due_date', 'currency', 'subtotal',
    'tax_amount', 'discount_amount', 'additional_charges', 'total_amount'].map(k => [k, structuredClone(empty)])),
    line_items: { status: 'extracted', items: [] } } as unknown as Reviewed
}
describe('review presentation', () => {
  it('distinguishes missing and unreviewed fields and links to them', () => {
    const d = data()
    d.vendor_name.value = 'Supplier'
    d.invoice_number = { value: 'A', review: { status: 'confirmed', reason: null } }
    expect(outstandingFields(d)).toHaveLength(9)
    render(<ReviewSummary data={d} issues={[]} stale />)
    expect(screen.getByText(/1 reviewed · 9 remaining/)).toBeInTheDocument()
    expect(screen.getAllByText(/No value recorded/).length).toBe(8)
    expect(screen.getByRole('button', { name: 'Supplier' })).toBeInTheDocument()
  })
  it('groups review issues while preserving financial discrepancies and stale labels', () => {
    const issue = (code: string) => ({ code, severity: 'error', field_path: 'subtotal', message: code,
      expected: '750.00', actual: '700.00', difference: '50.00', line_item_id: null }) as FinancialIssue
    expect(reviewIssue(issue('FIELD_REVIEW_REQUIRED'))).toBe(true)
    expect(reviewIssue(issue('LINE_AMOUNT_MISMATCH'))).toBe(false)
    const readiness = { financial: { issues: [issue('FIELD_REVIEW_REQUIRED'), issue('LINE_AMOUNT_MISMATCH')] } } as Readiness
    render(<FinancialFindings readiness={readiness} currency="GBP" stale />)
    expect(screen.getByText('Incorrect line item amount')).toBeInTheDocument()
    expect(screen.getByText('GBP 700.00')).toBeInTheDocument()
    expect(screen.getByText(/Last saved validation/)).toBeInTheDocument()
    expect(screen.queryByText('FIELD_REVIEW_REQUIRED')).not.toBeInTheDocument()
  })
})

it('rotates, zooms, fits and resets the displayed image only', () => {
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
  render(<ImagePreview url="blob:original" />)
  const image = screen.getByRole('img', { name: 'Original invoice' })
  fireEvent.load(image)
  fireEvent.click(screen.getByRole('button', { name: 'Rotate right' }))
  expect(image.style.transform).toContain('rotate(90deg)')
  fireEvent.click(screen.getByRole('button', { name: 'Rotate left' }))
  expect(image.style.transform).toContain('rotate(0deg)')
  for (let i = 0; i < 20; i++) fireEvent.click(screen.getByRole('button', { name: 'Zoom in' }))
  expect(screen.getByRole('button', { name: 'Zoom in' })).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'Fit to view' }))
  expect(screen.getByRole('button', { name: 'Zoom in' })).toBeEnabled()
  fireEvent.click(screen.getByRole('button', { name: 'Rotate left' }))
  fireEvent.click(screen.getByRole('button', { name: 'Reset view' }))
  expect(image.style.transform).toContain('rotate(0deg)')
  expect(image).toHaveAttribute('src', 'blob:original')
  vi.unstubAllGlobals()
})
