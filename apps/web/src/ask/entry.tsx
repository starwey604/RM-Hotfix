import { createContext, lazy, Suspense, useContext, useState, type ReactNode } from 'react'
import { Sparkles } from 'lucide-react'
import { loadAll } from '../lib/library'

const Ask = lazy(async () => {
  const [panel] = await Promise.all([import('./panel'), loadAll()])
  return panel
})
export type Request = { query?: string }
const Open = createContext<(query?: string) => void>(() => {})
export function AskProvider({ children }: { children: ReactNode }) {
  const [request, set] = useState<Request | null>()
  return (
    <Open.Provider value={(query) => set({ query })}>
      {children}
      {request !== undefined && (
        <Suspense fallback={null}>
          <Ask request={request} close={() => set(null)} />
        </Suspense>
      )}
    </Open.Provider>
  )
}
export function AskButton({ query, close }: { query?: string; close?: () => void }) {
  const open = useContext(Open)
  return (
    <button
      className="ask-entry"
      aria-haspopup="dialog"
      aria-label={query ? '用 AI 搜索全站' : 'AI 答疑'}
      onClick={() => {
        close?.()
        open(query)
      }}
    >
      <Sparkles />
      AI 答疑
    </button>
  )
}
