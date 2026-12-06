import { createContext, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { ApiError, api, readableError } from './api'
import type { Account, Role } from './api'

type Session = {
  account: Account | null
  loading: boolean
  error: string
  setAccount: (account: Account) => void
  signOut: () => Promise<void>
}

const SessionContext = createContext<Session | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState<Account | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    function endSession() {
      setAccount(null)
    }
    window.addEventListener('legalcase:session-ended', endSession)
    api.me(controller.signal).then(setAccount).catch((problem: unknown) => {
      if (!controller.signal.aborted && !(problem instanceof ApiError && problem.status === 401)) {
        setError(readableError(problem))
      }
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })
    return () => {
      controller.abort()
      window.removeEventListener('legalcase:session-ended', endSession)
    }
  }, [])

  function acceptAccount(user: Account) {
    setError('')
    setAccount(user)
  }

  async function signOut() {
    await api.logout()
    setAccount(null)
  }

  return (
    <SessionContext.Provider value={{ account, setAccount: acceptAccount, loading, error, signOut }}>
      {children}
    </SessionContext.Provider>
  )
}

export function useSession() {
  const context = useContext(SessionContext)
  if (!context) throw new Error('SessionProvider is missing')
  return context
}

export function Protected({ role }: { role: Role }) {
  const { account, loading, error } = useSession()
  const location = useLocation()
  if (loading) return <main className="route-state" role="status">Checking your session…</main>
  if (error) return <main className="route-state" role="alert">{error} <button className="button button-outline" onClick={() => window.location.reload()}>Retry</button></main>
  if (!account) return <Navigate to={'/' + role + '/login'} state={{ from: location.pathname + location.search + location.hash }} replace />
  if (account.role !== role) return <Navigate to={'/' + account.role} replace />
  return <Outlet />
}
