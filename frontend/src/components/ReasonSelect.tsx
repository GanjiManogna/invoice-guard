import { useState } from 'react'

export const discardReasons = ['Duplicate invoice', 'Incorrect invoice calculations', 'Incorrect supplier or invoice details',
  'Incomplete or unreadable document', 'Wrong document uploaded', 'Replacement invoice required', 'Accidental upload', 'Other reason']

export function applicabilityReasons(field: string) {
  const name = ({ tax_amount: 'Tax', discount_amount: 'Discount', additional_charges: 'Additional charges' } as Record<string, string>)[field]
  return name ? [`No ${name.toLowerCase()} specified on the original invoice`, `${name} explicitly marked as not applicable`,
    'Non-applicability confirmed with the supplier', 'Other reason'] : []
}

export function ReasonSelect({ options, label, supplierDetails = false, onValidityChange }: {
  options: string[]; label: string; supplierDetails?: boolean; onValidityChange: (reason: string | null) => void
}) {
  const [selected, setSelected] = useState('')
  const [notes, setNotes] = useState('')
  const [custom, setCustom] = useState('')
  const [supplier, setSupplier] = useState('')
  function update(selection: string, note: string, explanation: string, details: string) {
    const valid = !!selection && (selection !== 'Other reason' || !!explanation.trim()) &&
      (!supplierDetails || selection !== 'Non-applicability confirmed with the supplier' || !!details.trim())
    const parts = [selection, selection === 'Other reason' ? explanation.trim() : '',
      selection === 'Non-applicability confirmed with the supplier' ? details.trim() : '', note.trim()].filter(Boolean)
    const result = parts.join(' — ')
    onValidityChange(valid && result.length <= 2000 ? result : null)
  }
  return <>
    <label>{label}<select value={selected} onChange={e => { setSelected(e.target.value); update(e.target.value, notes, custom, supplier) }}>
      <option value="">Select a reason</option>{options.map(option => <option key={option}>{option}</option>)}
    </select></label>
    {selected === 'Other reason' && <label>Custom explanation<textarea value={custom} maxLength={1000}
      onChange={e => { setCustom(e.target.value); update(selected, notes, e.target.value, supplier) }} /></label>}
    {supplierDetails && selected === 'Non-applicability confirmed with the supplier' && <label>Supporting supplier details (required)
      <textarea value={supplier} maxLength={900} onChange={e => { setSupplier(e.target.value); update(selected, notes, custom, e.target.value) }} /></label>}
    <label>Additional notes (optional)
      <textarea value={notes} maxLength={900} onChange={e => { setNotes(e.target.value); update(selected, e.target.value, custom, supplier) }} /></label>
  </>
}
