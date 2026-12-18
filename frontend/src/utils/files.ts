export const MAX_FILE_BYTES = 10 * 1024 * 1024
export function fileProblem(file: File): string | null {
  if (!/\.(pdf|png|jpe?g)$/i.test(file.name) || (file.type && !['application/pdf', 'image/png', 'image/jpeg'].includes(file.type))) return 'Choose a PDF, PNG or JPEG file.'
  if (!file.size) return 'The selected file is empty.'
  if (file.size > MAX_FILE_BYTES) return 'The file exceeds the 10 MiB upload limit.'
  return null
}
export async function sha256(file: Blob): Promise<string> {
  if (!globalThis.crypto?.subtle) throw new Error('Document verification requires a secure browser context.')
  const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer())
  return Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, '0')).join('')
}
export function money(value: string | null | undefined, currency?: string | null): string {
  if (value == null) return '—'
  return (currency ? currency + ' ' : '') + value
}
