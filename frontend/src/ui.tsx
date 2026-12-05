import { ArrowLeft, ChevronRight, Construction, Scale } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { ReactNode } from 'react'
import type { CaseStatus } from './api'

export function Brand({ to = '/' }: { to?: string }) {
  return <Link className="brand" to={to}><span className="brand-mark"><Scale size={20} aria-hidden="true" /></span>LegalCase<span className="brand-ai">-AI</span></Link>
}

export function PageHeading({ title, description, children }: { title: string; description?: string; children?: ReactNode }) {
  return <div className="page-heading"><div><h1>{title}</h1>{description && <p>{description}</p>}</div>{children}</div>
}

export function Breadcrumb({ to, label, current }: { to: string; label: string; current: string }) {
  return <nav aria-label="Breadcrumb" className="breadcrumb"><Link to={to}>{label}</Link><ChevronRight size={14} aria-hidden="true" /><span aria-current="page">{current}</span></nav>
}

export function Feedback({ error, children }: { error?: boolean; children: ReactNode }) {
  return <div className={error ? 'feedback feedback-error' : 'feedback'} role={error ? 'alert' : 'status'}>{children}</div>
}

export function EmptyState({ icon: Icon, title, description, children }: { icon: LucideIcon; title: string; description: string; children?: ReactNode }) {
  return <div className="empty-state"><span className="icon-tile"><Icon size={21} aria-hidden="true" /></span><h3>{title}</h3><p>{description}</p>{children}</div>
}

export function ComingSoon({ title, description, standalone = false }: { title: string; description: string; standalone?: boolean }) {
  return <>{standalone && <PageHeading title={title} />}<div className="panel">
    <EmptyState icon={Construction} title={standalone ? 'Planned feature' : title} description={description}>
      <span className="status-badge status-muted">Unavailable in Phase 1</span>
    </EmptyState>
  </div></>
}

export const statusLabels: Record<CaseStatus, string> = { open: 'Open', in_progress: 'In progress', closed: 'Closed' }

export function CaseStatusBadge({ status }: { status: CaseStatus }) {
  return <span className={'status-badge status-' + status}><span className="status-dot" />{statusLabels[status]}</span>
}

export function formatDate(value: string) {
  return new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeZone: 'Asia/Kolkata' }).format(new Date(value))
}

export function NotFound() {
  return <main className="route-state"><h1>Page unavailable</h1><p>Check the address or return to the homepage.</p><Link className="button button-outline" to="/"><ArrowLeft size={16} />Home</Link></main>
}
