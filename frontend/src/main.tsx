import { StrictMode, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { AdminVerification } from './admin'
import { AuthPage } from './auth-page'
import { CaseRoute, CasesIndex } from './cases'
import { AdvocateCases, AdvocateDashboard, AdvocateNewCase } from './professional/entry'
import { CitizenCases, CitizenDashboard, CitizenNewCase, MyAdvocate } from './citizen'
import { AssistantPage } from './phase2/assistant'
import { DocumentDecoder } from './phase2/documents'
import { LegalAidChat } from './legal-aid/chat'
import { PortalLayout } from './portal'
import { SettingsPage } from './settings'
import { PublicHome } from './public'
import { Protected, SessionProvider } from './session'
import { NotFound } from './ui'
import { AdvocateStudio } from './professional/advocate-studio'
import { AdvocateResearch } from './professional/research-chat'
import './styles.css'
import './workbench/styles.css'
import './phase2/styles.css'

const portals = ['citizen', 'advocate'] as const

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

  return <Routes>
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
            <Route path="my-advocate" element={<MyAdvocate />} />
          </> : <>
            <Route path="client-requests" element={<CasesIndex key="advocate-shared" role={role} shared />} />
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
  </Routes>
}

createRoot(document.getElementById('root')!).render(<StrictMode><BrowserRouter><SessionProvider><AppRoutes /></SessionProvider></BrowserRouter></StrictMode>)
