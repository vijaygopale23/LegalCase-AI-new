import { StrictMode, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes, useLocation } from 'react-router-dom'
import { AdminVerification } from './admin'
import { AuthPage } from './auth-page'
import { CaseRoute, CasesIndex, NewCase } from './cases'
import { Dashboard } from './dashboard'
import { PortalLayout, Profile } from './portal'
import { PublicHome } from './public'
import { Protected, SessionProvider } from './session'
import { ComingSoon, NotFound } from './ui'
import './styles.css'

const portals = ['citizen', 'advocate'] as const

const planned = {
  citizen: [
    ['assistant', 'AI Legal Assistant', 'Evidence-grounded legal information and a guided interview are planned for a later phase. You can record the details of a matter in My Cases.'],
    ['decoder', 'Document Decoder', 'Private document upload, text extraction, and plain-language explanations are planned for a later phase.'],
    ['legal-aid', 'Legal Aid', 'Guidance for finding legal aid resources in India is planned for a later phase.'],
  ],
  advocate: [
    ['research', 'Legal Research', 'Searchable legal sources and citation-linked research are planned for a later phase.'],
    ['drafting', 'Drafting Studio', 'Drafting, revision, and document export are planned for a later phase.'],
  ],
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
          <Route index element={<Dashboard role={role} />} />
          <Route path="cases" element={<CasesIndex key={role + '-cases'} role={role} />} />
          <Route path="cases/new" element={<NewCase role={role} />} />
          <Route path="cases/:caseId" element={<CaseRoute role={role} />} />
          <Route path="cases/:caseId/edit" element={<CaseRoute role={role} edit />} />
          <Route path="cases/:caseId/:section" element={<CaseRoute role={role} />} />
          <Route path="profile" element={<Profile role={role} />} />
          {role === 'advocate' && <Route path="shared" element={<CasesIndex key="advocate-shared" role={role} shared />} />}
          {planned[role].map(([path, title, description]) => <Route key={path} path={path} element={<ComingSoon standalone title={title} description={description} />} />)}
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
