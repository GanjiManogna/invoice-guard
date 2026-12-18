import { useEffect, useRef, type ReactNode } from 'react'
import { AlertCircle, CheckCircle2, Circle, FileX, Archive, X } from 'lucide-react'
import type { Lifecycle } from '../types/invoice'

export const lifecycleLabels: Record<Lifecycle, string> = { draft: 'Draft', approved: 'Approved', discarded: 'Discarded', extraction_failed: 'Extraction failed' }
export function StatusBadge({ status }: { status: Lifecycle }) {
  const Icon = { draft: Circle, approved: CheckCircle2, discarded: Archive, extraction_failed: FileX }[status]
  return <span className={'badge ' + status}><Icon size={13} aria-hidden />{lifecycleLabels[status]}</span>
}
export function Notice({ children, error = false }: { children: ReactNode; error?: boolean }) {
  return <div className={'notice ' + (error ? 'notice-error' : '')} role={error ? 'alert' : 'status'}><AlertCircle size={17} aria-hidden /><div>{children}</div></div>
}
export function Dialog({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    const dialog = ref.current!
    const previous = document.activeElement as HTMLElement | null
    dialog.showModal()
    return () => { dialog.close(); previous?.focus() }
  }, [])
  return <dialog ref={ref} className="dialog" aria-label={title} onCancel={e => { e.preventDefault(); close.current() }}>
    <div className="dialog-head"><h2>{title}</h2><button className="icon-button" aria-label="Close dialog" onClick={onClose}><X size={18} /></button></div>
    {children}
  </dialog>
}
export function Loading({ label = 'Loading invoices' }: { label?: string }) {
  return <div className="loading" role="status"><span className="spinner" aria-hidden />{label}…</div>
}
