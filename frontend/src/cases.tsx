import { ArrowLeft, ArrowRight, ChevronRight, FileText, FolderOpen, Pencil, Plus, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Link, NavLink, Navigate, useLocation, useNavigate, useParams } from 'react-router-dom'
import { api, readableError } from './api'
import type { CaseFields, CaseRecord, CaseStatus, PortalRole } from './api'
import { useResource } from './resources'
import { Breadcrumb, CaseStatusBadge, ComingSoon, EmptyState, Feedback, PageHeading, formatDate, statusLabels } from './ui'

const categories = ['Consumer', 'Housing & property', 'Employment', 'Family', 'Civil', 'Criminal', 'Other']

const citizenSections = [
  ['overview', 'Overview', ''],
  ['interview', 'Legal interview', 'Adaptive questions to help capture relevant details are planned for a later phase.'],
  ['evidence', 'Evidence checklist', 'Case-specific evidence checklists will be available in a later phase.'],
  ['roadmap', 'Action roadmap', 'Case-specific next steps will be available in a later phase.'],
  ['documents', 'Documents', 'Private document upload and document processing are planned for a later phase.'],
  ['complaints', 'Complaint generator', 'Evidence-linked complaint drafting and document export are planned for a later phase.'],
  ['share', 'Share with Advocate', 'Case invitations and access management are planned for a later phase.'],
  ['messages', 'Messages', 'Case messaging is planned for a later phase.'],
]

const advocateSections = [
  ['overview', 'Overview', ''],
  ['documents', 'Documents', 'Private document upload and multi-document analysis are planned for a later phase.'],
  ['mind-map', 'Mind Map', 'Interactive maps will link people, events and claims to supporting material in a later phase.'],
  ['timeline', 'Timeline', 'Evidence-linked timelines are planned for a later phase.'],
  ['contradictions', 'Contradictions & Evidence Gaps', 'Source-linked contradiction and missing evidence review are planned for a later phase.'],
  ['matrix', 'Argument-Evidence Matrix', 'Mapping arguments to supporting and conflicting evidence is planned for a later phase.'],
  ['notes', 'Private Notes', 'Private advocate notes are planned for a later phase.'],
]

export function CaseRows({ items, base }: { items: CaseRecord[]; base: string }) {
  return <ul className="case-list">{items.map((item) => <li key={item.id}>
    <Link to={base + '/cases/' + item.id} className="case-row">
      <span className="record-icon"><FileText size={19} aria-hidden="true" /></span>
      <span className="case-row-title"><strong>{item.title}</strong><small>{item.category}</small></span>
      <CaseStatusBadge status={item.status} />
      <span className="case-date">{formatDate(item.updated_at)}</span>
      <ChevronRight className="case-chevron" size={17} aria-hidden="true" />
    </Link>
  </li>)}</ul>
}

export function ResourceState({ error, retry, label }: { error: string; retry: () => void; label: string }) {
  return error ? <Feedback error><span>{error}</span><button className="button button-outline button-small" onClick={retry}>Retry</button></Feedback> : <p className="loading-state" role="status">Loading {label}…</p>
}

export function CasesIndex({ role, shared = false }: { role: PortalRole; shared?: boolean }) {
  const base = '/' + role
  const { data, error, retry } = useResource(api.cases)
  const [search, setSearch] = useState('')
  const location = useLocation()
  const visible = data?.filter((item) => item.can_edit !== shared) ?? []
  const query = search.trim().toLocaleLowerCase('en-IN')
  const filtered = visible.filter((item) => (item.title + ' ' + item.category).toLocaleLowerCase('en-IN').includes(query))
  const deleted = (location.state as { deleted?: boolean } | null)?.deleted

  return <>
    <PageHeading title={shared ? 'Shared Cases' : 'My Cases'} description={shared ? 'Review matters where you have been granted access.' : 'Review or update the matters in your workspace.'}>
      {!shared && <Link className="button button-primary" to={base + '/cases/new'}><Plus size={18} aria-hidden="true" /> New case</Link>}
    </PageHeading>
    {deleted && <Feedback>Case deleted.</Feedback>}
    {shared && <div className="space-y-4"><ComingSoon title="Case invitations" description="Sending and accepting case invitations will be available in a later phase." /></div>}
    {!data ? <ResourceState error={error} retry={retry} label="cases" /> : <section className="panel list-panel mt-4">
      <div className="list-heading"><h2>{shared ? 'Cases you can view' : 'Case records'}</h2>{visible.length > 0 && <label className="search-label"><span className="sr-only">Search cases</span><input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search cases" /></label>}</div>
      {filtered.length ? <CaseRows items={filtered} base={base} /> : <EmptyState icon={FolderOpen} title={query ? 'No matching cases' : shared ? 'No shared cases' : 'No cases yet'} description={query ? 'Try another title or category.' : shared ? 'Cases you have access to will appear here.' : 'Create a case to start keeping track of a matter.'} />}
    </section>}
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

export function ActionDialog({ open, title, confirmLabel, busy, error, danger, onClose, onConfirm, children }: {
  open: boolean; title: string; confirmLabel: string; busy: boolean; error: string; danger?: boolean;
  onClose: () => void; onConfirm: () => void; children: ReactNode
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const element = dialog.current
    if (!element) return
    if (open && !element.open) element.showModal()
    if (!open && element.open) element.close()
  }, [open])

  return <dialog ref={dialog} className="action-dialog" aria-label={title} onCancel={(event) => { event.preventDefault(); if (!busy) onClose() }}>
    <h2>{title}</h2><p>{children}</p>
    {error && <Feedback error>{error}</Feedback>}
    <div className="form-actions">
      <button className="button button-outline" type="button" disabled={busy} onClick={onClose}>Cancel</button>
      <button className={'button ' + (danger ? 'button-danger' : 'button-primary')} type="button" disabled={busy} onClick={onConfirm}>{busy ? 'Please wait…' : confirmLabel}</button>
    </div>
  </dialog>
}

function CaseWorkspace({ role, id, edit }: { role: PortalRole; id: string; edit: boolean }) {
  const navigate = useNavigate()
  const location = useLocation()
  const { section = 'overview' } = useParams()
  const load = useCallback((signal: AbortSignal) => api.case(id, signal), [id])
  const { data, error, retry } = useResource(load)
  const [deleting, setDeleting] = useState(false)
  const [busy, setBusy] = useState(false)
  const [deleteError, setDeleteError] = useState('')
  const base = '/' + role
  const list = base + (data && !data.can_edit ? '/shared' : '/cases')
  const casePath = base + '/cases/' + id
  const listLabel = data && !data.can_edit ? 'Shared Cases' : 'My Cases'
  const saved = (location.state as { saved?: string } | null)?.saved

  async function remove() {
    setBusy(true)
    setDeleteError('')
    try {
      await api.deleteCase(id)
      navigate(list, { replace: true, state: { deleted: true } })
    } catch (problem) {
      setDeleteError(readableError(problem))
    } finally {
      setBusy(false)
    }
  }

  if (!data) return <><Link className="text-link back-link" to={list}><ArrowLeft size={16} aria-hidden="true" />{listLabel}</Link><ResourceState error={error} retry={retry} label="case" /></>
  if (edit) return data.can_edit
    ? <><Breadcrumb to={casePath} label={data.title} current="Edit" /><PageHeading title="Edit case" /><CaseForm base={base} record={data} /></>
    : <Navigate to={casePath} replace />

  const sections = role === 'citizen' ? citizenSections : advocateSections
  const selected = sections.find(([slug]) => slug === section)
  const contextual = [
    ['draft', 'Draft a document', 'Drafting from case records and exporting documents are planned for a later phase.'],
    ['request-evidence', 'Request evidence', 'Sending evidence requests is planned for a later phase.'],
    ['messages', 'Message citizen', 'Case messaging is planned for a later phase.'],
  ]
  const action = role === 'advocate' ? contextual.find(([slug]) => slug === section) : undefined
  if (!selected && !action) return <Navigate to={casePath} replace />
  return <>
    <Breadcrumb to={list} label={listLabel} current={data.title} />
    <PageHeading title={data.title} description={data.category}>
      <div className="heading-actions"><CaseStatusBadge status={data.status} />{data.can_edit && <Link className="button button-outline" to={casePath + '/edit'}><Pencil size={16} aria-hidden="true" /> Edit case</Link>}</div>
    </PageHeading>
    {saved && <Feedback>{saved}</Feedback>}
    <nav className="case-tabs" aria-label="Case workspace">
      {sections.map(([slug, label]) => <NavLink key={slug} end to={slug === 'overview' ? casePath : casePath + '/' + slug}>{label}</NavLink>)}
    </nav>
    {section === 'overview' ? <div className="case-overview">
      <section className="panel detail-panel"><h2>Case description</h2>
        <p className="description-text">{data.description || 'The case description is empty.'}</p>
        {role === 'advocate' && <div className="summary-placeholder"><h3>Structured summary</h3><p>Evidence-linked summaries will be available in a later phase.</p></div>}
      </section>
      <section className="panel detail-panel"><h2>Case details</h2><dl className="detail-list">
        <div><dt>Category</dt><dd>{data.category}</dd></div>
        <div><dt>Created</dt><dd>{formatDate(data.created_at)}</dd></div>
        <div><dt>Last updated</dt><dd>{formatDate(data.updated_at)}</dd></div>
        {!data.can_edit && <div><dt>Access</dt><dd>View only</dd></div>}
      </dl></section>
    </div> : <ComingSoon title={(action ?? selected)![1]} description={(action ?? selected)![2]} />}
    {role === 'advocate' && <div className="context-actions" aria-label="Case actions"><span>Case actions</span>{contextual.map(([slug, label]) => <NavLink end key={slug} to={casePath + '/' + slug} className="button button-outline button-small">{label}</NavLink>)}</div>}
    {section === 'overview' && data.can_edit && <div className="delete-area"><button type="button" className="button button-outline button-danger-text" onClick={() => { setDeleteError(''); setDeleting(true) }}><Trash2 size={16} aria-hidden="true" />Delete case</button></div>}
    <ActionDialog open={deleting} title="Delete this case?" confirmLabel="Delete case" busy={busy} error={deleteError} danger onClose={() => setDeleting(false)} onConfirm={remove}>This will permanently remove “{data.title}” from your workspace.</ActionDialog>
  </>
}

export function CaseRoute({ role, edit = false }: { role: PortalRole; edit?: boolean }) {
  const { caseId } = useParams()
  if (!caseId) return <Navigate to={'/' + role + '/cases'} replace />
  return <CaseWorkspace key={caseId + String(edit)} role={role} id={caseId} edit={edit} />
}
