import {
  BookOpen, BriefcaseBusiness, ClipboardCheck, FileText, FolderOpen,
  HandHeart, LayoutDashboard, LogOut, Menu, MessageSquare, PanelLeftClose, PanelLeftOpen, Plus, Settings, ShieldCheck, Users, X,
} from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { readableError } from './api'
import type { Role } from './api'
import { useSession } from './session'
import { Brand, Feedback } from './ui'
import { CitizenSession, useCitizenSession } from './citizen-session'
import { AdvocateSession, useAdvocateInbox } from './professional/advocate-session'
import './citizen-design.css'
import './professional/portal-design.css'

const citizenNav = [
  { label: 'Dashboard', path: '', icon: LayoutDashboard },
  { label: 'My Cases', path: '/cases', icon: FolderOpen },
  { label: 'New Case', path: '/cases/new', icon: Plus },
  { label: 'Legal Aid', path: '/legal-aid', icon: HandHeart },
  { label: 'Find an Advocate', path: '/find-advocate', icon: Users },
  { label: 'Messages', path: '/messages', icon: MessageSquare },
  { label: 'Settings', path: '/settings', icon: Settings },
]

const advocateNav = [
  { label: 'Dashboard', path: '', icon: LayoutDashboard },
  { label: 'My Cases', path: '/cases', icon: FolderOpen },
  { label: 'New Case', path: '/cases/new', icon: Plus },
  { label: 'Client Requests', path: '/client-requests', icon: Users },
  { label: 'Messages', path: '/messages', icon: MessageSquare },
  { label: 'Legal Research', path: '/research', icon: BookOpen },
  { label: 'Drafting Studio', path: '/drafting', icon: FileText },
  { label: 'Settings', path: '/settings', icon: Settings },
]

const adminNav = [{ label: 'Advocate verification', path: '', icon: ClipboardCheck }]
const titles: Record<Role, string> = { citizen: 'Citizen portal', advocate: 'Advocate portal', admin: 'Administration' }

export function PortalLayout({ role }: { role: Role }) {
  const { account } = useSession()
  if (role === 'citizen') return <CitizenSession key={account?.id}><CitizenShell /></CitizenSession>
  if (role === 'advocate') return <AdvocateSession key={account?.id}><AdvocateShell /></AdvocateSession>
  return <PortalShell role={role} />
}

function CitizenShell() {
  const { connections, largeText } = useCitizenSession()
  return <PortalShell role="citizen" largeText={largeText}
    unread={connections?.reduce((sum, record) => sum + (record.unread ?? 0), 0) ?? 0} />
}

function AdvocateShell() {
  const { data } = useAdvocateInbox()
  const unread = data?.filter(item => item.status === 'accepted').reduce((sum, item) => sum + (item.unread ?? 0), 0)
  return <PortalShell role="advocate" unread={unread} pending={data?.filter(item => item.in_app && item.status === 'pending').length} />
}

function PortalShell({ role, unread = 0, pending = 0, largeText = false }: { role: Role; unread?: number; pending?: number; largeText?: boolean }) {
  const { account, signOut } = useSession()
  const navigate = useNavigate()
  const location = useLocation()
  const [openedAt, setOpenedAt] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [collapsed, setCollapsed] = useState(false)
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

  const citizen = role === 'citizen'
  const portal = role !== 'admin'
  const activeLink = links.find(link => link.path && location.pathname === base + link.path)?.label ??
    (location.pathname.startsWith(base + '/cases/') ? 'Case workspace' : titles[role])
  return <div className={'portal-layout' + (portal ? ' workspace-portal ' + role + '-portal' : '') + (collapsed ? ' cit-collapsed' : '') +
    (largeText ? ' cit-large-text' : '')}>
    <a className="skip-link" href="#workspace-content">Skip to content</a>
    <aside className="portal-sidebar">
      <div className="sidebar-top"><Brand to={base} /><button className="icon-button menu-toggle" type="button" aria-label={menu ? 'Close navigation' : 'Open navigation'} aria-expanded={menu} aria-controls="portal-nav" onClick={() => setOpenedAt(menu ? '' : location.key)}>{menu ? <X size={22} /> : <Menu size={22} />}</button></div>
      <div id="portal-nav" className={menu ? 'sidebar-body is-open' : 'sidebar-body'}>
        <span className="sidebar-label">{titles[role]}</span>
        <nav aria-label={titles[role]}>{links.map(({ label, path, icon: Icon }) =>
          <NavLink key={path} to={base + path} end className={({ isActive }) => isActive ||
            (portal && path === '/cases' && location.pathname.startsWith(base + '/cases/') && location.pathname !== base + '/cases/new') ? 'active' : undefined}
            aria-label={path === '/messages' && unread ? 'Messages, ' + unread + ' unread' : path === '/client-requests' && pending ? 'Client Requests, ' + pending + ' pending' : label}
            title={collapsed ? label : undefined} onClick={() => setOpenedAt('')}><Icon size={19} aria-hidden="true" />
            {portal ? <><span className="cit-nav-text">{label}</span>{path === '/messages' && unread > 0 &&
              <span aria-hidden="true" className="cit-unread">{unread}</span>}{path === '/client-requests' && pending > 0 &&
              <span aria-hidden="true" className="cit-unread pro-pending">{pending}</span>}</> : label}</NavLink>,
        )}</nav>
        <div className="sidebar-bottom">
          <button className="sidebar-home" type="button" aria-label="Sign Out" disabled={busy} onClick={logout}><LogOut size={17} aria-hidden="true" />
            <span className={portal ? 'cit-nav-text' : undefined}>{busy ? 'Signing out…' : 'Sign Out'}</span></button>
        </div>
      </div>
    </aside>
    <div className="portal-main">
      <header className="portal-topbar"><div className="cit-top-label">{portal && <button type="button" className="icon-button cit-collapse"
        aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} aria-controls="portal-nav" aria-expanded={!collapsed}
        onClick={() => setCollapsed(!collapsed)}>{collapsed ? <PanelLeftOpen size={19} /> : <PanelLeftClose size={19} />}</button>}
        <span>{portal ? activeLink : titles[role]}</span></div>{portal ? <NavLink className="account-inline" to={base + '/settings'} aria-label="Account settings">
          <span className="avatar" aria-hidden="true">{account?.name.trim().slice(0, 1).toUpperCase()}</span><span>{account?.name}</span>
          {!citizen && <VerificationStatus verified={account?.verification_status === 'verified'} rejected={account?.verification_status === 'rejected'} />}</NavLink> :
          <div className="account-inline"><span className="avatar" aria-hidden="true">{account?.name.trim().slice(0, 1).toUpperCase()}</span><span>{account?.name}</span></div>}</header>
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
