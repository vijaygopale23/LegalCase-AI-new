import { ArrowLeft, ArrowRight, ChevronRight, FileText, FolderOpen, MoreHorizontal, Pencil, Plus } from 'lucide-react'
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, NavLink, Navigate, useLocation, useNavigate, useParams } from 'react-router-dom'
import { api, readableError } from './api'
import type { CaseFields, CaseRecord, CaseStatus, PortalRole } from './api'
import { CitizenCaseHeader, CitizenCaseMenu, CitizenOverview, useOverview } from './citizen'
import { CitizenStatus } from './citizen-ui'
import { useResource } from './resources'
import { InvitationInbox, PrivateNotes, SharePanel } from './workbench/sharing'
import { ActionDialog, Breadcrumb, CaseStatusBadge, EmptyState, Feedback, PageHeading, ResourceState, formatDate, statusLabels } from './ui'

const CitizenResolution = lazy(() => import('./resolution/citizen').then(module => ({ default: module.CitizenResolution })))
const CitizenDrafts = lazy(() => import('./citizen-drafts/workspace').then(module => ({ default: module.CitizenDrafts })))
const CitizenUpdates = lazy(() => import('./citizen-drafts/updates').then(module => ({ default: module.CitizenUpdates })))
const CitizenDocuments = lazy(() => import('./preparation/documents').then(module => ({ default: module.CitizenDocuments })))
const CitizenPreparation = lazy(() => import('./preparation/interview').then(module => ({ default: module.CitizenPreparation })))
const CitizenEvidence = lazy(() => import('./evidence/citizen').then(module => ({ default: module.CitizenEvidence })))
const ProfessionalChanges = lazy(() => import('./professional/workspace').then(module => ({ default: module.ProfessionalChanges })))
const ProfessionalDocuments = lazy(() => import('./professional/workspace').then(module => ({ default: module.ProfessionalDocuments })))
const ProfessionalOverview = lazy(() => import('./professional/workspace').then(module => ({ default: module.ProfessionalOverview })))
const AdvocateInquiry = lazy(() => import('./professional/inquiry-workspace').then(module => ({ default: module.AdvocateInquiry })))
const InquiryChanges = lazy(() => import('./professional/inquiry-workspace').then(module => ({ default: module.InquiryChanges })))
const AdvocateStudio = lazy(() => import('./professional/advocate-studio').then(module => ({ default: module.AdvocateStudio })))
const StudioChanges = lazy(() => import('./professional/advocate-studio').then(module => ({ default: module.StudioChanges })))

const categories = ['Consumer', 'Housing & property', 'Employment', 'Family', 'Civil', 'Criminal', 'Other']

const citizenSections = [
  ['overview', 'Overview'],
  ['preparation', 'Preparation'],
  ['documents', 'Documents'],
  ['evidence', 'Evidence'],
  ['resolution', 'Resolution'],
  ['drafts-report', 'Drafts & Report'],
  ['case-updates', 'Case Updates'],
]

const advocateSections = [
  ['overview', 'Overview'],
  ['documents', 'Documents'],
  ['evidence-analysis', 'Evidence Analysis'],
  ['mind-map', 'Mind Map'],
  ['investigation', 'Investigation'],
  ['reports-drafts', 'Reports & Drafts'],
  ['case-updates', 'Case Updates'],
]

const citizenViews: Record<string, [string, string][]> = {
  preparation: [['interview', 'Legal interview']],
  resolution: [['roadmap', 'Action roadmap']],
  'drafts-report': [['complaints', 'Complaint generator']],
  'case-updates': [['updates', 'Activity'], ['messages', 'Conversation'], ['share', 'Sharing']],
}
const advocateViews: Record<string, [string, string][]> = {
  investigation: [['research', 'Case investigation'], ['notes', 'Private notes']],
  'reports-drafts': [['draft', 'Draft a document']],
  'case-updates': [['updates', 'Intelligence activity'], ['messages', 'Conversation']],
}

export function CaseRows({ items, base, manage }: { items: CaseRecord[]; base: string; manage?: (item: CaseRecord) => void }) {
  return <ul className="case-list">{items.map((item) => <li key={item.id} className={manage ? 'managed-case-row' : undefined}>
    <Link to={base + '/cases/' + item.id} className="case-row">
      <span className="record-icon"><FileText size={19} aria-hidden="true" /></span>
      <span className="case-row-title"><strong>{item.title}</strong><small>{item.category}</small></span>
      <CaseStatusBadge status={item.status} />
      <span className="case-date">{formatDate(item.updated_at)}</span>
      <ChevronRight className="case-chevron" size={17} aria-hidden="true" />
    </Link>
    {manage && item.can_edit && <details className="case-management advocate-management">
      <summary className="icon-button" aria-label={'Manage ' + item.title}><MoreHorizontal size={18} /></summary>
      <div><button type="button" onClick={(event) => {
        event.currentTarget.closest('details')?.removeAttribute('open')
        manage(item)
      }}>Delete case</button></div>
    </details>}
  </li>)}</ul>
}

export function CasesIndex({ role, shared = false }: { role: PortalRole; shared?: boolean }) {
  const base = '/' + role
  const { data, error, retry, setData } = useResource(api.cases)
  const [search, setSearch] = useState('')
  const location = useLocation()
  const visible = data?.filter((item) => !shared || !item.can_edit) ?? []
  const query = search.trim().toLocaleLowerCase('en-IN')
  const filtered = visible.filter((item) => (item.title + ' ' + item.category).toLocaleLowerCase('en-IN').includes(query))
  const deleted = (location.state as { deleted?: boolean } | null)?.deleted
  const [selection, setSelection] = useState<CaseRecord>()
  const [deleteError, setDeleteError] = useState('')
  const [deleting, setDeleting] = useState(false)

  async function remove() {
    if (!selection) return
    setDeleting(true)
    try {
      await api.deleteCase(selection.id)
      setData((items) => items?.filter((item) => item.id !== selection.id))
      setSelection(undefined)
    } catch (problem) {
      setDeleteError(readableError(problem))
    } finally {
      setDeleting(false)
    }
  }

  return <>
    <PageHeading title={shared ? 'Client Requests' : 'My Cases'} description={shared ? 'Review invitations and cases shared with you.' : 'Review or update the matters in your workspace.'}>
      {!shared && <Link className="button button-primary" to={base + '/cases/new'}><Plus size={18} aria-hidden="true" /> New case</Link>}
    </PageHeading>
    {deleted && <Feedback>Case deleted.</Feedback>}
    {shared && <InvitationInbox onChange={retry} />}
    {!data ? <ResourceState error={error} retry={retry} label="cases" /> : <section className="panel list-panel mt-4">
      <div className="list-heading"><h2>{shared ? 'Cases you can view' : 'Case records'}</h2>{visible.length > 0 && <label className="search-label"><span className="sr-only">Search cases</span><input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search cases" /></label>}</div>
      {filtered.length ? <CaseRows items={filtered} base={base} manage={shared ? undefined : setSelection} /> : <EmptyState icon={FolderOpen} title={query ? 'No matching cases' : shared ? 'No shared cases' : 'No cases yet'} description={query ? 'Try another title or category.' : shared ? 'Cases you have access to will appear here.' : 'Create a case to start keeping track of a matter.'} />}
    </section>}
    <ActionDialog open={Boolean(selection)} title="Permanently delete this case?" confirmLabel="Delete case" busy={deleting} error={deleteError}
      danger onClose={() => { setSelection(undefined); setDeleteError('') }} onConfirm={() => void remove()}>{selection?.title}</ActionDialog>
  </>
}

function CaseForm({ base, record, description = '' }: { base: string; record?: CaseRecord; description?: string }) {
  const navigate = useNavigate()
  const destination = record ? base + '/cases/' + record.id : base + '/cases'
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const allCategories = record && !categories.includes(record.category) ? [...categories, record.category] : categories

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const fields: CaseFields = {
      title: String(form.get('title')).trim(),
      category: String(form.get('category')),
      description: String(form.get('description')).trim(),
      status: form.get('status') as CaseStatus,
    }
    setBusy(true)
    setError('')
    try {
      const result = record ? await api.updateCase(record.id, fields) : await api.createCase(fields)
      navigate(base + '/cases/' + result.id, { replace: true, state: { saved: record ? 'Changes saved.' : 'Case created.' } })
    } catch (problem) {
      setError(readableError(problem))
    } finally {
      setBusy(false)
    }
  }

  return <section className="panel form-panel">
    <h2>Case details</h2>
    <form className="form-stack" onSubmit={submit}>
      {error && <Feedback error>{error}</Feedback>}
      <label>Case title<input name="title" defaultValue={record?.title} required maxLength={140} placeholder="For example, rental deposit dispute" /></label>
      <div className="form-columns">
        <label>Category<select name="category" defaultValue={record?.category ?? ''} required><option value="" disabled>Select a category</option>{allCategories.map((value) => <option key={value}>{value}</option>)}</select></label>
        <label>Status<select name="status" defaultValue={record?.status ?? 'open'}>{Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      </div>
      <label>Case description <span className="optional-label">Optional</span><textarea name="description" rows={6} defaultValue={record?.description ?? description} maxLength={10000} placeholder="Write down what happened and any dates you want to record." /></label>
      <div className="form-actions"><Link className="button button-outline" to={destination}>Cancel</Link><button className="button button-primary" type="submit" disabled={busy}>{busy ? 'Saving…' : record ? 'Save changes' : 'Create case'}<ArrowRight size={16} aria-hidden="true" /></button></div>
    </form>
  </section>
}

export function NewCase({ role }: { role: PortalRole }) {
  const location = useLocation()
  const description = (location.state as { description?: string } | null)?.description
  const base = '/' + role
  return <><Breadcrumb to={base + '/cases'} label="My Cases" current="New case" /><PageHeading title="Create a new case" description="Start with a few details about the matter. You can edit them later." /><CaseForm base={base} description={description} /></>
}

function CaseWorkspace({ role, id, edit }: { role: PortalRole; id: string; edit: boolean }) {
  const location = useLocation()
  const { section: slug = 'overview' } = useParams()
  const load = useCallback((signal: AbortSignal) => api.case(id, signal), [id])
  const { data, error, retry } = useResource(load)
  const citizen = role === 'citizen'
  const preparation = useOverview(citizen && !edit ? id : '')
  const base = '/' + role
  const list = base + (data && !data.can_edit ? '/client-requests' : '/cases')
  const casePath = base + '/cases/' + id
  const listLabel = data && !data.can_edit ? 'Client Requests' : 'My Cases'
  const saved = (location.state as { saved?: string } | null)?.saved
  const tabBar = useRef<HTMLElement>(null)
  const sections = citizen ? citizenSections : advocateSections
  const groups = citizen ? citizenViews : advocateViews
  const query = new URLSearchParams(location.search)
  const legacyView = query.get('view') ?? ''
  const evidenceAnchor = citizen ? '' : ['timeline', 'contradictions', 'matrix'].includes(slug) ? slug :
    slug === 'investigation' && legacyView === 'timeline' ? 'timeline' :
    slug === 'evidence-analysis' && ['contradictions', 'matrix'].includes(legacyView) ? legacyView : ''
  const alias = slug === 'request-evidence' ? 'case-updates' : Object.keys(groups).find((key) => groups[key].some(([name]) => name === slug))
  const section = alias ?? slug
  const views = groups[section]
  const requestedView = query.get('view') === 'request-evidence' ? 'messages' : query.get('view')
  const view = views?.find(([name]) => name === requestedView)?.[0] ?? views?.[0]?.[0] ?? section

  useEffect(() => {
    const bar = tabBar.current
    const tab = bar?.querySelector<HTMLElement>('[aria-current="page"]')
    if (!bar || !tab) return
    const viewport = bar.getBoundingClientRect()
    const active = tab.getBoundingClientRect()
    if (active.left < viewport.left) bar.scrollLeft += active.left - viewport.left - 5
    else if (active.right > viewport.right) bar.scrollLeft += active.right - viewport.right + 5
  }, [section, data])

  if (!data) return <><Link className="text-link back-link" to={list}><ArrowLeft size={16} aria-hidden="true" />{listLabel}</Link><ResourceState error={error} retry={retry} label="case" /></>
  if (edit) return data.can_edit
    ? <><Breadcrumb to={casePath} label={data.title} current="Edit" /><PageHeading title="Edit case" /><CaseForm base={base} record={data} /></>
    : <Navigate to={casePath} replace />
  if (evidenceAnchor) return <Navigate to={casePath + '/evidence-analysis#' + evidenceAnchor} state={location.state} replace />
  if (alias) {
    query.set('view', slug === 'request-evidence' ? 'messages' : slug)
    return <Navigate to={casePath + '/' + section + '?' + query.toString() + location.hash} state={location.state} replace />
  }
  if (!sections.some(([name]) => name === section)) return <Navigate to={casePath} replace />
  const messagesPath = '/' + role + '/messages?' + new URLSearchParams({ case: id, ...(query.get('thread') ? { thread: query.get('thread')! } : {}) })
  if (view === 'messages') return <Navigate to={messagesPath} replace />

  const tabs = <nav ref={tabBar} className="case-tabs" aria-label="Case workspace">
    {sections.map(([name, label]) => <NavLink key={name} end to={name === 'overview' ? casePath : casePath + '/' + name}>{label}</NavLink>)}
  </nav>
  return <>
    {citizen ? <CitizenCaseHeader caseId={id} title={preparation.data?.title || data.title} category={preparation.data?.category || data.category}
      closed={data.status === 'closed'} prepared={preparation.data ?? undefined} /> :
      <><Breadcrumb to={list} label={listLabel} current="Case workspace" />
        <header className="pro-case-header"><div><span>{data.category}</span><div className="phase-actions">
          <CitizenStatus tone={data.can_edit ? 'good' : 'info'}>{data.can_edit ? 'Independent' : 'Citizen-shared'}</CitizenStatus>
          <CaseStatusBadge status={data.status} /></div></div>
          <h1>{data.title}</h1>
          {data.can_edit && <div><Link className="button button-outline button-small" to={casePath + '/edit'}><Pencil size={16} aria-hidden="true" /> Edit case</Link>
            <CitizenCaseMenu id={id} title={data.title} closed={data.status === 'closed'} caseBase="/advocate/cases" onChanged={retry} /></div>}
        </header></>}
    {saved && <Feedback>{saved}</Feedback>}
    {tabs}
    {views && views.length > 1 && <nav className="case-subnav" aria-label="Section tools">{views.map(([name, label]) =>
      <Link key={name} className="button button-outline button-small" aria-current={name === view ? 'page' : undefined}
        to={name === 'messages' ? messagesPath : casePath + '/' + section + '?view=' + name}>{label}</Link>)}</nav>}
    <Suspense fallback={<p role="status" className="loading-state">Loading case section…</p>}>
    {section === 'overview' && (citizen ? <CitizenOverview caseId={id} result={preparation} hasReportedAccount={Boolean(data.description.trim())} /> : <ProfessionalOverview caseId={id} />)}
    {view === 'documents' && (citizen ? <CitizenDocuments caseId={id} /> : <ProfessionalDocuments caseId={id} canEdit={data.can_edit} />)}
    {citizen && view === 'interview' && <CitizenPreparation caseId={id} />}
    {citizen && view === 'evidence' && <CitizenEvidence caseId={id} />}
    {citizen && view === 'roadmap' && <CitizenResolution caseId={id} />}
    {!citizen && (section === 'mind-map' || section === 'evidence-analysis' || (section === 'investigation' && view !== 'notes')) &&
      <AdvocateInquiry key={section} caseId={id} section={section} hasReportedAccount={Boolean(data.description.trim())} />}
    {view === 'notes' && !citizen && <PrivateNotes caseId={id} />}
    {view === 'share' && citizen && <SharePanel caseId={id} />}
    {citizen && view === 'complaints' && <CitizenDrafts caseId={id} />}
    {citizen && view === 'updates' && <CitizenUpdates caseId={id} />}
    {!citizen && view === 'draft' && <AdvocateStudio caseId={id} />}
    {!citizen && section === 'case-updates' && view === 'updates' && <><InquiryChanges caseId={id} /><StudioChanges caseId={id} />
      <details className="panel detail-panel"><summary>Document and case detail history</summary><ProfessionalChanges caseId={id} /></details></>}
    {!citizen && view === 'overview' && <div className="context-actions" aria-label="Case actions">
      <Link to={casePath + '/reports-drafts'} className="button button-outline button-small">Draft a document</Link>
      <Link to={messagesPath} className="button button-outline button-small">Open case conversation</Link>
    </div>}
    </Suspense>
  </>
}

export function CaseRoute({ role, edit = false }: { role: PortalRole; edit?: boolean }) {
  const { caseId } = useParams()
  if (!caseId) return <Navigate to={'/' + role + '/cases'} replace />
  return <CaseWorkspace key={caseId + String(edit)} role={role} id={caseId} edit={edit} />
}

export { ActionDialog, ResourceState } from './ui'
