import { createContext, useContext, useEffect, useRef, type ReactNode } from 'react'
import { sha256 } from '../utils/files'

interface DocumentEntry { file: File; hash: string; url: string }
interface Documents { get: (id: string, hash: string) => DocumentEntry | undefined; attach: (id: string, hash: string, file: File) => Promise<void> }
const Context = createContext<Documents | null>(null)
export function DocumentProvider({ children }: { children: ReactNode }) {
  const files = useRef(new Map<string, DocumentEntry>())
  useEffect(() => {
    const entries = files.current
    return () => { entries.forEach(entry => URL.revokeObjectURL(entry.url)); entries.clear() }
  }, [])
  const value: Documents = {
    get: (id, hash) => { const entry = files.current.get(id); return entry?.hash === hash ? entry : undefined },
    attach: async (id, hash, file) => {
      const computed = await sha256(file)
      if (computed !== hash) throw new Error('This document does not match the stored original.')
      const old = files.current.get(id)
      if (old) URL.revokeObjectURL(old.url)
      files.current.delete(id)
      files.current.set(id, { file, hash: computed, url: URL.createObjectURL(file) })
      if (files.current.size > 10) {
        const oldest = files.current.keys().next().value
        if (oldest !== undefined) {
          URL.revokeObjectURL(files.current.get(oldest)!.url)
          files.current.delete(oldest)
        }
      }
    },
  }
  return <Context.Provider value={value}>{children}</Context.Provider>
}
export function useDocuments() {
  const context = useContext(Context)
  if (!context) throw new Error('DocumentProvider is required')
  return context
}
