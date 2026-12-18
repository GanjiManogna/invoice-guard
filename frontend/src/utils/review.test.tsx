import { describe, expect, it, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { FieldReview } from '../components/FieldReview'
import { money, fileProblem, sha256 } from './files'
import { mayApprove, reviewProgress } from './review'
import type { ExtractedField, Invoice, Readiness, Reviewed, ReviewedField } from '../types/invoice'
import { webcrypto } from 'node:crypto'

const original: ExtractedField = { value: '123456789012345.123456789', status: 'extracted', source_text: null, page_number: null, note: null }
const current: ReviewedField = { value: original.value, review: { status: 'unreviewed', reason: null } }
function data(): Reviewed {
  const fields = Object.fromEntries(['vendor_name', 'invoice_number', 'invoice_date', 'due_date', 'currency',
    'subtotal', 'tax_amount', 'discount_amount', 'additional_charges', 'total_amount'].map(k => [k, structuredClone(current)]))
  return { ...fields, line_items: { status: 'extracted', items: [{ line_item_id: 'stable', original_position: 1,
    description: current, quantity: current, unit_price: current, amount: current }] } } as Reviewed
}
describe('review safeguards', () => {
  it('confirms only extracted values explicitly', () => {
    const change = vi.fn()
    const view = render(<FieldReview id="test" label="Total" original={original} current={current} editable onChange={change} />)
    expect(change).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }))
    expect(change).toHaveBeenCalledWith({ value: original.value, review: { status: 'confirmed', reason: null } })
    view.rerender(<FieldReview id="test" label="Total" original={{ ...original, value: null, status: 'invalid' }} current={{ ...current, value: null }} editable onChange={change} />)
    expect(screen.queryByRole('button', { name: 'Confirm' })).not.toBeInTheDocument()
  })
  it('requires a correction reason and preserves exact strings', () => {
    const change = vi.fn()
    render(<FieldReview id="test" label="Total" original={original} current={current} editable onChange={change} />)
    fireEvent.click(screen.getByRole('button', { name: 'Correct' }))
    fireEvent.change(screen.getByLabelText('Corrected value'), { target: { value: '999999999999.123456789' } })
    expect(screen.getByRole('button', { name: 'Save field' })).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Correction reason'), { target: { value: 'Read original' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save field' }))
    expect(change).toHaveBeenCalledWith({ value: '999999999999.123456789', review: { status: 'corrected', reason: 'Read original' } })
  })
  it('counts actual review states including line fields', () => {
    const d = data()
    d.vendor_name.review = { status: 'confirmed', reason: null }
    d.line_items.items[0].amount = { value: '1', review: { status: 'corrected', reason: 'Checked' } }
    expect(reviewProgress(d)).toEqual({ completed: 2, total: 14 })
    expect(reviewProgress(null)).toEqual({ completed: 0, total: 0 })
  })
  it('requires current server readiness, verified evidence and an idle clean draft', () => {
    const invoice = { status: 'draft', version: 3 } as Invoice
    const ready = { can_approve: true } as Readiness
    expect(mayApprove(invoice, ready, 3, true, false, false, false)).toBe(true)
    expect(mayApprove(invoice, ready, 2, true, false, false, false)).toBe(false)
    for (const flags of [[false, false, false, false], [true, true, false, false], [true, false, true, false], [true, false, false, true]]) {
      expect(mayApprove(invoice, ready, 3, ...flags as [boolean, boolean, boolean, boolean])).toBe(false)
    }
    expect(mayApprove({ ...invoice, status: 'approved' }, ready, 3, true, false, false, false)).toBe(false)
  })
  it('renders decimal strings without numeric conversion', () => {
    expect(money(original.value, 'GBP')).toBe('GBP 123456789012345.123456789')
    expect(money(null, 'GBP')).toBe('—')
  })
  it('validates basic upload constraints', () => {
    expect(fileProblem(new File([], 'empty.pdf', { type: 'application/pdf' }))).toMatch(/empty/)
    expect(fileProblem(new File(['x'], 'bad.txt', { type: 'text/plain' }))).toMatch(/PDF/)
    expect(fileProblem(new File(['x'], 'ok.png', { type: 'image/png' }))).toBeNull()
    expect(fileProblem({ name: 'large.pdf', type: 'application/pdf', size: 10485761 } as File)).toMatch(/exceeds/)
  })
  it('hashes bytes and fails closed without Web Crypto', async () => {
    vi.stubGlobal('crypto', webcrypto)
    const blob = { arrayBuffer: async () => new TextEncoder().encode('abc').buffer } as Blob
    expect(await sha256(blob)).toBe('ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
    vi.stubGlobal('crypto', {})
    await expect(sha256(blob)).rejects.toThrow(/secure browser/)
  })
})
