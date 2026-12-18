const base = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')
let sessionToken = ''
export function setSessionToken(token: string) { sessionToken = token }
export async function requestFile(path: string): Promise<Blob> {
  const response = await fetch(base + path, { headers: sessionToken ? { Authorization: 'Bearer ' + sessionToken } : {} })
  if (response.status === 401 && sessionToken) {
    setSessionToken(''); window.dispatchEvent(new Event('invoiceguard-session-expired'))
  }
  if (!response.ok) throw new ApiError('FILE_UNAVAILABLE', 'The prepared document could not be loaded.', response.status)
  return response.blob()
}

export class ApiError extends Error {
  constructor(public code: string, message: string, public status = 0, public invoiceId?: string, public retryable?: boolean) { super(message) }
}
const messages: Record<string, string> = {
  STALE_INVOICE_VERSION: 'This invoice changed. Review the latest version before saving.',
  STALE_WARNING: 'This finding changed. Investigate the latest finding again.',
  APPROVAL_BLOCKED: 'Approval is blocked. Review the current findings.',
  DUPLICATE_APPROVAL_CONFLICT: 'An approved invoice conflicts with this record.',
  INVALID_LIFECYCLE_TRANSITION: 'This record can no longer be edited.',
  INVALID_REQUEST: 'The submitted information is invalid. Check your entries.',
  INVALID_REVIEW_DATA: 'Review values or reasons are invalid.',
  EXTRACTION_PROVIDER_UNAVAILABLE: 'Extraction is temporarily unavailable. Check history before retrying.',
  EXTRACTION_TIMEOUT: 'Extraction timed out. Check history before retrying.',
  INVOICE_NOT_FOUND: 'Invoice not found.',
}
export async function request<T>(path: string, options: RequestInit = {}, timeout = 15000): Promise<T> {
  const controller = new AbortController()
  const cancel = () => controller.abort()
  if (options.signal?.aborted) cancel()
  options.signal?.addEventListener('abort', cancel, { once: true })
  const timer = setTimeout(cancel, timeout)
  try {
    const headers = new Headers(options.headers)
    if (sessionToken) headers.set('Authorization', 'Bearer ' + sessionToken)
    const response = await fetch(base + path, { ...options, headers, signal: controller.signal })
    const body = await response.json().catch(() => null)
    if (!response.ok) {
      const code = body?.error?.code ?? 'SERVER_ERROR'
      if (sessionToken && (code === 'SESSION_EXPIRED' || code === 'SESSION_REQUIRED')) {
        setSessionToken('')
        window.dispatchEvent(new Event('invoiceguard-session-expired'))
      }
      throw new ApiError(code, messages[code] ?? body?.error?.message ?? 'The request could not be completed.', response.status, body?.invoice_id, body?.error?.retryable)
    }
    if (body === null) throw new ApiError('INVALID_RESPONSE', 'The server returned an unreadable response.')
    return body as T
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (options.signal?.aborted) throw new ApiError('CANCELLED', 'Request cancelled.')
    if (controller.signal.aborted) throw new ApiError('TIMEOUT', 'Request timed out. Check invoice history before retrying an upload.')
    throw new ApiError('NETWORK_ERROR', 'Connection lost. Check the backend and refresh history before retrying an upload.')
  } finally {
    clearTimeout(timer)
    options.signal?.removeEventListener('abort', cancel)
  }
}
export function json(method: string, body: unknown): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
}
