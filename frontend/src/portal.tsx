import {
  BookOpen, BriefcaseBusiness, ClipboardCheck, FileText, FolderOpen,
  HandHeart, LayoutDashboard, LogOut, Menu, Plus, Settings, ShieldCheck, Users, X,
} from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { readableError } from './api'
import type { Role } from './api'
import { useSession } from './session'
import { Brand, Feedback } from './ui'

const citizenNav = [
  { label: 'Dashboard', path: '', icon: LayoutDashboard },
  { label: 'My Cases', path: '/cases', icon: FolderOpen },
  { label: 'New Case', path: '/cases/new', icon: Plus },
  { label: 'Legal Aid', path: '/legal-aid', icon: HandHeart },
  { label: 'My Advocate', path: '/my-advocate', icon: Users },
  { label: 'Settings', path: '/settings', icon: Settings },
]

const advocateNav = [
  { label: 'Dashboard', path: '', icon: LayoutDashboard },
  { label: 'My Cases', path: '/cases', icon: FolderOpen },
  { label: 'New Case', path: '/cases/new', icon: Plus },
  { label: 'Client Requests', path: '/client-requests', icon: Users },
  { label: 'Legal Research', path: '/research', icon: BookOpen },
  { label: 'Drafting Studio', path: '/drafting', icon: FileText },
  { label: 'Settings', path: '/settings', icon: Settings },
]

const adminNav = [{ label: 'Advocate verification', path: '', icon: ClipboardCheck }]
const titles: Record<Role, string> = { citizen: 'Citizen portal', advocate: 'Advocate portal', admin: 'Administration' }

export function PortalLayout({ role }: { role: Role }) {
  const { account, signOut } = useSession()
  const navigate = useNavigate()
  const location = useLocation()
  const [openedAt, setOpenedAt] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const menu = openedAt === location.key
  const base = '/' + role
  const links = role === 'citizen' ? citizenNav : role === 'advocate' ? advocateNav : adminNav

  async function logout() {
    setBusy(true)
    setError('')
    try {
      await signOut()
      navigate(base + '/login', { replace: true })
    } catch (problem) {
      setError(readableError(problem))
    } finally {
      setBusy(false)
    }
  }

  return <div className="portal-layout">
    <a className="skip-link" href="#workspace-content">Skip to content</a>
    <aside className="portal-sidebar">
      <div className="sidebar-top"><Brand to={base} /><button className="icon-button menu-toggle" type="button" aria-label={menu ? 'Close navigation' : 'Open navigation'} aria-expanded={menu} aria-controls="portal-nav" onClick={() => setOpenedAt(menu ? '' : location.key)}>{menu ? <X size={22} /> : <Menu size={22} />}</button></div>
      <div id="portal-nav" className={menu ? 'sidebar-body is-open' : 'sidebar-body'}>
        <span className="sidebar-label">{titles[role]}</span>
        <nav aria-label={titles[role]}>{links.map(({ label, path, icon: Icon }) =>
          <NavLink key={path} to={base + path} end onClick={() => setOpenedAt('')}><Icon size={18} aria-hidden="true" />{label}</NavLink>,
        )}</nav>
        <div className="sidebar-bottom">
          <button className="sidebar-home" type="button" disabled={busy} onClick={logout}><LogOut size={17} aria-hidden="true" />{busy ? 'Signing out…' : 'Sign Out'}</button>
        </div>
      </div>
    </aside>
    <div className="portal-main">
      <header className="portal-topbar"><span>{titles[role]}</span><div className="account-inline"><span className="avatar" aria-hidden="true">{account?.name.trim().slice(0, 1).toUpperCase()}</span><span>{account?.name}</span></div></header>
      <main className="portal-content" id="workspace-content" tabIndex={-1}>
        {error && <Feedback error>{error}</Feedback>}
        <Outlet />
      </main>
    </div>
  </div>
}


export function VerificationStatus({ verified, rejected = false }: { verified: boolean; rejected?: boolean }) {
  return <span className={'status-badge ' + (verified ? 'status-open' : 'status-in_progress')}>{verified ? <ShieldCheck size={14} aria-hidden="true" /> : <BriefcaseBusiness size={14} aria-hidden="true" />}{verified ? 'Verified' : rejected ? 'Verification rejected' : 'Verification pending'}</span>
}
