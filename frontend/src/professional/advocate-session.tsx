import { createContext, useContext, useEffect } from 'react'
import type { ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import { useResource } from '../resources'
import { work } from '../workbench/api'

const Inbox = createContext<ReturnType<typeof useResource<Awaited<ReturnType<typeof work.inbox>>>> | null>(null)

export function AdvocateSession({ children }: { children: ReactNode }) {
  const result = useResource(work.inbox)
  const { pathname } = useLocation()
  const { retry } = result
  useEffect(() => {
    const refresh = () => { if (document.visibilityState === 'visible') retry() }
    window.addEventListener('focus', refresh)
    window.addEventListener('legalcase:connections-updated', refresh)
    const timer = window.setInterval(refresh, 10000)
    return () => {
      window.clearInterval(timer)
      window.removeEventListener('focus', refresh)
      window.removeEventListener('legalcase:connections-updated', refresh)
    }
  }, [retry])
  useEffect(() => {
    if (pathname.endsWith('/messages') || pathname.endsWith('/client-requests')) retry()
  }, [pathname, retry])
  return <Inbox.Provider value={result}>{children}</Inbox.Provider>
}

export function useAdvocateInbox() {
  const result = useContext(Inbox)
  if (!result) throw new Error('Advocate workspace is unavailable.')
  return result
}
