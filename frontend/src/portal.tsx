import {
  BookOpen, BriefcaseBusiness, ChevronRight, ClipboardCheck, FileScan, FileText, FolderOpen,
  HandHeart, LayoutDashboard, LogOut, Menu, Settings, ShieldCheck, Sparkles, Users, X,
} from 'lucide-react'
import { useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { readableError } from './api'
import type { PortalRole, Role } from './api'
import { useSession } from './session'
import { Brand, Feedback, PageHeading } from './ui'

const citizenNav = [
  { label: 'Dashboard', path: '', icon: LayoutDashboard },
  { label: 'AI Legal Assistant', path: '/assistant', icon: Sparkles },
  { label: 'My Cases', path: '/cases', icon: FolderOpen },
  { label: 'Document Decoder', path: '/decoder', icon: FileScan },
  { label: 'Legal Aid', path: '/legal-aid', icon: HandHeart },
  { label: 'Profile & Settings', path: '/profile', icon: Settings },
]

const advocateNav = [
  { label: 'Dashboard', path: '', icon: LayoutDashboard },
  { label: 'My Cases', path: '/cases', icon: FolderOpen },
  { label: 'Shared Cases', path: '/shared', icon: Users },
  { label: 'Legal Research', path: '/research', icon: BookOpen },
  { label: 'Drafting Studio', path: '/drafting', icon: FileText },
  { label: 'Profile & Settings', path: '/profile', icon: Settings },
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
          <NavLink key={path} to={base + path} end={!path} onClick={() => setOpenedAt('')}><Icon size={18} aria-hidden="true" />{label}</NavLink>,
        )}</nav>
        <div className="sidebar-bottom">
          <Link className="sidebar-home" to="/">Public website <ChevronRight size={16} aria-hidden="true" /></Link>
          <button className="sidebar-home" type="button" disabled={busy} onClick={logout}><LogOut size={17} aria-hidden="true" />{busy ? 'Signing out…' : 'Sign out'}</button>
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

export function Profile({ role }: { role: PortalRole }) {
  const { account } = useSession()
  return <>
    <PageHeading title="Profile & Settings" description="Review your account details and workspace access." />
    <section className="panel detail-panel"><h2>Account details</h2><dl className="detail-list">
      <div><dt>Name</dt><dd>{account?.name}</dd></div>
      <div><dt>Email address</dt><dd>{account?.email}</dd></div>
      <div><dt>Portal</dt><dd>{titles[role]}</dd></div>
      {role === 'advocate' && <div><dt>Advocate verification</dt><dd><VerificationStatus verified={account?.verification_status === 'verified'} rejected={account?.verification_status === 'rejected'} />{account?.verification_reason && <p className="muted">{account.verification_reason}</p>}</dd></div>}
    </dl></section>
  </>
}

export function VerificationStatus({ verified, rejected = false }: { verified: boolean; rejected?: boolean }) {
  return <span className={'status-badge ' + (verified ? 'status-open' : 'status-in_progress')}>{verified ? <ShieldCheck size={14} aria-hidden="true" /> : <BriefcaseBusiness size={14} aria-hidden="true" />}{verified ? 'Verified' : rejected ? 'Verification rejected' : 'Verification pending'}</span>
}
