import { json, request, requestFile } from './client'
import type { Invoice, InvoiceSummary, Readiness, Reviewed } from '../types/invoice'

const root = '/api/invoices'
const path = (id: string) => root + '/' + encodeURIComponent(id)
export const api = {
  demo: (scenario: string) => request<Invoice>(root + '/demo/' + encodeURIComponent(scenario), { method: 'POST' }),
  demoDocument: (scenario: string) => requestFile(root + '/demo/' + encodeURIComponent(scenario) + '/document'),
  health: (signal?: AbortSignal) => request<{ status: string }>('/health', { signal }),
  list: (limit = 50, offset = 0, signal?: AbortSignal) => request<InvoiceSummary[]>(root + '?limit=' + limit + '&offset=' + offset, { signal }),
  get: (id: string, signal?: AbortSignal) => request<Invoice>(path(id), { signal }),
  upload: (file: File) => { const body = new FormData(); body.append('file', file); return request<Invoice>(root + '/extract', { method: 'POST', body }, 360000) },
  review: (id: string, version: number, reviewed_data: Reviewed) => request<Invoice>(path(id) + '/review', json('PUT', { expected_version: version, reviewed_data })),
  validate: (id: string, version: number) => request<Readiness>(path(id) + '/validate', json('POST', { expected_version: version })),
  acknowledge: (id: string, version: number, fingerprint: string, reason: string) => request<Invoice>(path(id) + '/resolve-warning', json('POST', { expected_version: version, fingerprint, reason })),
  discard: (id: string, version: number, reason: string, retained_invoice_id?: string) => request<Invoice>(path(id) + '/discard', json('POST', { expected_version: version, reason, retained_invoice_id })),
  approve: (id: string, version: number) => request<Invoice>(path(id) + '/approve', json('POST', { expected_version: version, confirm_review: true })),
}
