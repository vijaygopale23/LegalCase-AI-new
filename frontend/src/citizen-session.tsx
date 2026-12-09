import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import { useResource } from './resources'
import type { Invitation } from './workbench/api'
import { work } from './workbench/api'

export type IntakeDraft = { description: string; location: string; outcome: string; title: string; step: number }
const emptyDraft: IntakeDraft = { description: '', location: '', outcome: '', title: '', step: 0 }
type Workspace = {
  draft: IntakeDraft; setDraft: (draft: IntakeDraft) => void; clearDraft: () => void
  connections: Invitation[] | undefined; connectionError: string; reloadConnections: () => void
  largeText: boolean; setLargeText: (value: boolean) => void
}
const Context = createContext<Workspace | null>(null)

export function CitizenSession({ children }: { children: ReactNode }) {
  const result = useResource(work.connections)
  const { pathname, search } = useLocation()
  const [draft, setDraft] = useState(emptyDraft)
  const [largeText, setLargeText] = useState(() => {
    try { return localStorage.getItem('legalcase-citizen-large-text') === 'true' } catch { return false }
  })
  const reloadConnections = result.retry
  useEffect(() => {
    function refresh() { if (document.visibilityState === 'visible') reloadConnections() }
    window.addEventListener('legalcase:connections-updated', refresh)
    window.addEventListener('focus', refresh)
    const interval = window.setInterval(refresh, 10000)
    return () => {
      window.removeEventListener('legalcase:connections-updated', refresh)
      window.removeEventListener('focus', refresh)
      window.clearInterval(interval)
    }
  }, [reloadConnections])
  useEffect(() => {
    if (pathname.endsWith('/messages') || pathname.endsWith('/my-advocate') || pathname.endsWith('/find-advocate')) reloadConnections()
  }, [pathname, search, reloadConnections])
  useEffect(() => {
    try { localStorage.setItem('legalcase-citizen-large-text', String(largeText)) } catch { /* Use the in-memory setting. */ }
  }, [largeText])
  const value = useMemo(() => ({
    draft, setDraft, clearDraft: () => setDraft(emptyDraft),
    connections: result.data, connectionError: result.error ?? '', reloadConnections, largeText, setLargeText,
  }), [draft, result.data, result.error, reloadConnections, largeText])
  return <Context.Provider value={value}>{children}</Context.Provider>
}

export function useCitizenSession() {
  const context = useContext(Context)
  if (!context) throw new Error('Citizen workspace is unavailable.')
  return context
}
