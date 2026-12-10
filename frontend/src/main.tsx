import { lazy, StrictMode, Suspense, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { AdminVerification } from './admin'
import { AuthPage } from './auth-page'
import { CaseRoute, CasesIndex } from './cases'
import { CitizenCases, CitizenDashboard, MyAdvocate } from './citizen'
import { PortalLayout } from './portal'
import { SettingsPage } from './settings'
import { PublicHome } from './public'
import { Protected, SessionProvider } from './session'
import { NotFound } from './ui'
import './styles.css'
import './workbench/styles.css'
import './phase2/styles.css'
import './design.css'

const portals = ['citizen', 'advocate'] as const
const CitizenNewCase = lazy(() => import('./citizen-intake').then(module => ({ default: module.CitizenNewCase })))
const AdvocateCases = lazy(() => import('./professional/entry').then(module => ({ default: module.AdvocateCases })))
const AdvocateDashboard = lazy(() => import('./professional/entry').then(module => ({ default: module.AdvocateDashboard })))
const AdvocateNewCase = lazy(() => import('./professional/entry').then(module => ({ default: module.AdvocateNewCase })))
const MessagesPage = lazy(() => import('./messaging').then(module => ({ default: module.MessagesPage })))
const AssistantPage = lazy(() => import('./phase2/assistant').then(module => ({ default: module.AssistantPage })))
const DocumentDecoder = lazy(() => import('./phase2/documents').then(module => ({ default: module.DocumentDecoder })))
const LegalAidChat = lazy(() => import('./legal-aid/chat').then(module => ({ default: module.LegalAidChat })))
const AdvocateStudio = lazy(() => import('./professional/advocate-studio').then(module => ({ default: module.AdvocateStudio })))
const AdvocateResearch = lazy(() => import('./professional/research-chat').then(module => ({ default: module.AdvocateResearch })))

function RouteAlias({ to }: { to: string }) {
  const { search, hash } = useLocation()
  return <Navigate to={to + search + hash} replace />
}

function AppRoutes() {
  const { pathname, hash } = useLocation()

  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView()
    else window.scrollTo(0, 0)
  }, [pathname, hash])

  return <Suspense fallback={<p className="loading-state" role="status">Loading workspace…</p>}><Routes>
    <Route path="/" element={<PublicHome />} />
    {portals.map((role) => <Route key={role} path={role}>
      <Route path="login" element={<AuthPage key={role + '-login'} role={role} mode="login" />} />
      <Route path="register" element={<AuthPage key={role + '-register'} role={role} mode="register" />} />
      <Route element={<Protected role={role} />}>
        <Route element={<PortalLayout key={role} role={role} />}>
          <Route index element={role === 'citizen' ? <CitizenDashboard /> : <AdvocateDashboard />} />
          <Route path="cases" element={role === 'citizen' ? <CitizenCases /> : <AdvocateCases />} />
          <Route path="cases/new" element={role === 'citizen' ? <CitizenNewCase /> : <AdvocateNewCase />} />
          <Route path="cases/:caseId" element={<CaseRoute role={role} />} />
          <Route path="cases/:caseId/edit" element={<CaseRoute role={role} edit />} />
          <Route path="cases/:caseId/:section" element={<CaseRoute role={role} />} />
          <Route path="settings" element={<SettingsPage role={role} />} />
          <Route path="profile" element={<RouteAlias to={'/' + role + '/settings'} />} />
          {role === 'citizen' ? <>
            <Route path="assistant" element={<AssistantPage />} />
            <Route path="decoder" element={<DocumentDecoder />} />
            <Route path="legal-aid" element={<LegalAidChat />} />
            <Route path="find-advocate" element={<MyAdvocate />} />
            <Route path="my-advocate" element={<RouteAlias to="/citizen/find-advocate" />} />
            <Route path="messages" element={<MessagesPage role={role} />} />
          </> : <>
            <Route path="client-requests" element={<CasesIndex key="advocate-shared" role={role} shared />} />
            <Route path="messages" element={<MessagesPage role={role} />} />
            <Route path="shared" element={<RouteAlias to="/advocate/client-requests" />} />
            <Route path="research" element={<AdvocateResearch />} />
            <Route path="drafting" element={<AdvocateStudio />} />
          </>}
        </Route>
      </Route>
    </Route>)}
    <Route path="admin/login" element={<AuthPage role="admin" mode="login" />} />
    <Route path="admin" element={<Protected role="admin" />}>
      <Route element={<PortalLayout role="admin" />}><Route index element={<AdminVerification />} /></Route>
    </Route>
    <Route path="*" element={<NotFound />} />
  </Routes></Suspense>
}

createRoot(document.getElementById('root')!).render(<StrictMode><BrowserRouter><SessionProvider><AppRoutes /></SessionProvider></BrowserRouter></StrictMode>)
