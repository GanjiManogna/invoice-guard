import { describe, expect, it, vi } from 'vitest'
import { ApiError, request, setSessionToken } from './client'

describe('API error handling', () => {
  it('sends the in-memory bearer token and clears it on expiry', async () => {
    const fetch = vi.fn<typeof globalThis.fetch>().mockResolvedValue({ ok: false, status: 401,
      json: async () => ({ error: { code: 'SESSION_EXPIRED' } }) } as Response)
    vi.stubGlobal('fetch', fetch)
    const expired = vi.fn()
    window.addEventListener('invoiceguard-session-expired', expired)
    setSessionToken('test-token')
    await expect(request('/api/invoices')).rejects.toMatchObject({ code: 'SESSION_EXPIRED' })
    expect((fetch.mock.calls[0]![1]!.headers as Headers).get('Authorization')).toBe('Bearer test-token')
    expect(expired).toHaveBeenCalledOnce()
    window.removeEventListener('invoiceguard-session-expired', expired)
    await expect(request('/health')).rejects.toBeInstanceOf(ApiError)
    expect((fetch.mock.calls[1]![1]!.headers as Headers).has('Authorization')).toBe(false)
  })
  it('preserves a safe provider failure and persisted ID', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 503,
      json: async () => ({ error: { code: 'EXTRACTION_PROVIDER_UNAVAILABLE', retryable: true }, invoice_id: 'id' }) }))
    await expect(request('/api/invoices/extract')).rejects.toMatchObject({ code: 'EXTRACTION_PROVIDER_UNAVAILABLE', status: 503, invoiceId: 'id' })
  })
  it('reports ambiguous network failures without retrying', async () => {
    const fetch = vi.fn().mockRejectedValue(new TypeError('network'))
    vi.stubGlobal('fetch', fetch)
    await expect(request('/api/invoices/extract', { method: 'POST' })).rejects.toMatchObject({ code: 'NETWORK_ERROR' })
    expect(fetch).toHaveBeenCalledTimes(1)
  })
  it('distinguishes cancelled reads', async () => {
    const controller = new AbortController()
    controller.abort()
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('aborted')))
    await expect(request('/api/invoices', { signal: controller.signal })).rejects.toBeInstanceOf(ApiError)
    await expect(request('/api/invoices', { signal: controller.signal })).rejects.toMatchObject({ code: 'CANCELLED' })
  })
})
