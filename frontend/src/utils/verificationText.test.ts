import { describe, expect, it } from 'vitest'
import { findingLabel, matchLabel, readinessLabels } from './verificationText'

describe('clerk-facing verification text', () => {
  it('labels findings and preserves a safe fallback for unknown codes', () => {
    expect(findingLabel('LINE_AMOUNT_MISMATCH')).toBe('Incorrect line item amount')
    expect(findingLabel('DUPLICATE_IDENTITY_APPROVED')).toBe('Matching invoice already approved')
    expect(findingLabel('POSSIBLE_DUPLICATE_APPROVED')).toBe('Possible duplicate invoice')
    expect(findingLabel('FUTURE_CODE')).toBe('Check needs attention')
  })
  it('uses readable match and readiness labels', () => {
    expect(matchLabel('invoice_identity')).toBe('Same supplier and invoice number')
    expect(readinessLabels.blocked).toBe('Blocked')
    expect(readinessLabels.needs_review).toBe('Needs review')
  })
})
