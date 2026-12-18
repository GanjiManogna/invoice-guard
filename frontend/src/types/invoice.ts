export type Lifecycle = 'draft' | 'approved' | 'discarded' | 'extraction_failed'
export type ExtractionStatus = 'extracted' | 'not_present' | 'unreadable' | 'ambiguous' | 'not_applicable' | 'unknown' | 'invalid'
export type ReviewStatus = 'unreviewed' | 'unresolved' | 'confirmed' | 'corrected' | 'confirmed_not_applicable'
export type FieldName = 'vendor_name' | 'invoice_number' | 'invoice_date' | 'due_date' | 'currency' | 'subtotal' | 'tax_amount' | 'discount_amount' | 'additional_charges' | 'total_amount'
export type ItemField = 'description' | 'quantity' | 'unit_price' | 'amount'
export type CollectionStatus = 'extracted' | 'partial' | 'not_present' | 'unreadable' | 'unknown' | 'invalid'
export interface ExtractedField { value: string | null; status: ExtractionStatus; source_text: string | null; page_number: number | null; note: string | null }
export interface ReviewedField { value: string | null; review: { status: ReviewStatus; reason: string | null } }
export type OriginalItem = Record<ItemField, ExtractedField> & { line_item_id: string; original_position: number }
export type ReviewedItem = Record<ItemField, ReviewedField> & { line_item_id: string; original_position: number }
export type Original = Record<FieldName, ExtractedField> & { line_items: { status: CollectionStatus; items: OriginalItem[] } }
export type Reviewed = Record<FieldName, ReviewedField> & { line_items: { status: CollectionStatus; items: ReviewedItem[] } }
export interface FinancialIssue { code: string; severity: 'error' | 'warning' | 'info'; field_path: string; message: string; line_item_id: string | null; expected: string | null; actual: string | null; difference: string | null }
export interface DuplicateFinding { code: string; severity: 'error' | 'warning' | 'info'; matched_invoice_id: string; matched_status: Lifecycle; matched_version: number; match_types: string[]; message: string; vendor_name: string | null; invoice_number: string | null; invoice_date: string | null; currency: string | null; total_amount: string | null }
export interface Finding { fingerprint: string; acknowledgeable: boolean; acknowledged: boolean; finding: DuplicateFinding }
export interface Readiness {
  status: 'blocked' | 'needs_review' | 'ready' | 'not_applicable'; can_approve: boolean; reasons: string[];
  financial: { status: string; financially_ready: boolean; issues: FinancialIssue[] } | null;
  duplicates: { status: string; duplicate_checks_passed: boolean; checks: Record<string, { state: string; reason: string | null }>; findings: DuplicateFinding[] } | null;
  findings: Finding[]; unresolved_findings: Finding[]
}
export interface InvoiceSummary { id: string; filename: string; vendor_name: string | null; invoice_number: string | null; invoice_date: string | null; currency: string | null; total_amount: string | null; status: Lifecycle; version: number; created_at: string; updated_at: string }
export interface Invoice {
  id: string; status: Lifecycle; version: number; extraction_outcome: string;
  file: { filename: string; sha256: string; size_bytes: number | null; mime_type: string | null };
  original_extraction: Original | null; reviewed_data: Reviewed | null; extraction_issues: Record<string, unknown>[];
  warning_acknowledgements: { fingerprint: string; invoice_id: string; reason: string; timestamp: string }[];
  readiness: Readiness; created_at: string; updated_at: string; reviewed_at: string | null; approved_at: string | null;
  discarded_at: string | null; discard_reason: string | null; retained_invoice_id: string | null
}
