import { ArrowRight, ClipboardCheck, FileText, FolderOpen, MoreHorizontal, Plus, Scale } from 'lucide-react'
import { useDeferredValue, useEffect, useRef, useState } from 'react'
import { animate, useInView, useReducedMotion } from 'motion/react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, readableError } from '../api'
import { SlideUp, StaggerContainer } from '../components/motion'
import { CitizenStatus, CitizenSurface } from '../citizen-ui'
import { acceptedDocuments, preparationApi, validDocument } from '../preparation/api'
import { useResource } from '../resources'
import { useSession } from '../session'
import { ActionDialog, PageHeading, ResourceState, formatDate } from '../ui'
import { ActionFeedback, useAction } from '../workbench/common'
import { professional } from './api'
import type { Index } from './api'
import './style.css'

const base = '/advocate/cases/'
const button = 'button button-outline button-small'

function RecordRow({ item, children }: { item: Index['cases'][number]; children?: React.ReactNode }) {
  return <li className="cit-surface pro-case-card">
    <div className="pro-card-top"><CitizenStatus tone={item.shared ? 'info' : 'good'}>{item.shared ? 'Citizen-shared' : 'Independent'}</CitizenStatus>
      <span className="muted">{formatDate(item.updated_at)}</span></div>
    <h2><Link className="text-link" to={base + item.id}>{item.title}</Link></h2>
    <p className="muted">{item.category} · {item.subtype} · {item.stage}</p>
    {item.client && <p>Client · {item.client}</p>}
    {item.financial.length > 0 && <p>{item.financial.join(' · ')}</p>}
    {item.needs_review && <CitizenStatus tone="attention">Reconsideration requested</CitizenStatus>}
    {!!item.discrepancy_count && <Link className="text-link" to={base + item.id + '/evidence-analysis#contradictions'}>{item.discrepancy_count} discrepancies</Link>}
    {item.issue && <p className="pro-action">{item.issue}</p>}
    <div className="phase-actions">{children}</div>
  </li>
}

function CaseCount({ value }: { value: number }) {
  const element = useRef<HTMLElement>(null)
  const inView = useInView(element, { once: true })
  const reduced = useReducedMotion()
  const [display, setDisplay] = useState(0)
  const [animated, setAnimated] = useState(false)

  useEffect(() => {
    if (reduced || !inView || animated) return
    const playback = animate(0, value, {
      duration: 0.9,
      ease: 'easeOut',
      onUpdate: current => setDisplay(Math.round(current)),
      onComplete: () => setAnimated(true),
    })
    return () => playback.stop()
  }, [animated, inView, reduced, value])

  return <dd ref={element} aria-label={String(value)} className="tabular-nums">
    <span aria-hidden="true">{reduced || animated ? value : Math.min(display, value)}</span>
  </dd>
}

export function AdvocateDashboard() {
  const data = useResource(professional.index)
  const { account } = useSession()
  const cases = data.data?.cases.filter(item => !item.archived) ?? []
  const priorities = [...cases].filter(item => item.needs_review || item.issue || item.affected_drafts.length || item.discrepancy_count)
    .sort((a, b) => Number(b.needs_review) - Number(a.needs_review)).slice(0, 6)
  const metrics = [
    ['Active cases', cases.length], ['Independent', cases.filter(row => !row.shared).length], ['Citizen-shared', cases.filter(row => row.shared).length],
  ] as const
  return <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-10 [&_h1]:!text-3xl lg:[&_h1]:!text-4xl"><PageHeading title={account ? 'Welcome, ' + account.name : 'Advocate Dashboard'}>
    <Link className="button button-primary group hover:shadow-lg motion-safe:transition-transform motion-safe:hover:-translate-y-0.5 motion-safe:active:scale-[0.98]" to={base + 'new'}><Plus size={17} className="motion-safe:transition-transform motion-safe:group-hover:rotate-90" /> Create New Case</Link>
  </PageHeading>
    {!data.data ? <ResourceState error={data.error} retry={data.retry} label="advocate workspace" /> : <StaggerContainer className="grid items-start gap-6 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] lg:gap-8 [&_h2]:!text-lg [&_h2]:!text-slate-900 lg:[&_h2]:!text-xl">
      <SlideUp className="flex min-w-0 flex-col gap-6">
      <CitizenSurface title="Work queue" className="pro-queue [&_li>a]:!py-4 [&_li>a>svg:first-child]:h-10 [&_li>a>svg:first-child]:w-10 [&_li>a>svg:first-child]:rounded-lg [&_li>a>svg:first-child]:bg-blue-50 [&_li>a>svg:first-child]:p-2 [&_li_strong]:break-words [&_li_strong]:text-[15px] [&_li_strong]:font-medium [&_li_p]:text-sm">
        {priorities.length > 0 || data.data.requests.length > 0 ? <ul>
          {data.data.requests.slice(0, 3).map(item => <li key={item.id}><Link to="/advocate/client-requests"><ClipboardCheck size={19} />
            <div><strong>Review client request</strong><p className="muted">{item.case_title}</p></div><ArrowRight size={17} /></Link></li>)}
          {priorities.map(item => {
            const next = item.needs_review ? ['Reconsider a professional finding', '/evidence-analysis#review'] :
              item.affected_drafts.length ? ['Review a report affected by changes', '/reports-drafts'] :
              item.discrepancy_count ? ['Review the current discrepancies', '/evidence-analysis#contradictions'] : [item.issue, '/investigation#gaps']
            return <li key={item.id}><Link to={base + item.id + next[1]}><Scale size={19} />
              <div><strong>{next[0]}</strong><p className="muted">{item.title}</p></div><ArrowRight size={17} /></Link></li>
          })}
        </ul> : <><p className="muted">Start an independent matter, upload a judgment, or open an accepted client request.</p>
          <Link className={button} to={base + 'new'}>Open case intake</Link></>}
      </CitizenSurface>
      <CitizenSurface title="Recently updated cases" className="pro-activity [&_li>a]:!py-4 [&_li>a>svg]:h-10 [&_li>a>svg]:w-10 [&_li>a>svg]:rounded-lg [&_li>a>svg]:bg-blue-50 [&_li>a>svg]:p-2 [&_li_strong]:break-words [&_li_p]:text-sm"><ul>{cases.slice(0, 4).map(item => <li key={item.id}>
        <Link to={base + item.id + '/case-updates'}><FolderOpen size={17} /><div><strong>{item.title}</strong><p className="muted">{formatDate(item.updated_at)}</p></div></Link></li>)}</ul>
        {!cases.length && <p className="muted">No active cases yet.</p>}</CitizenSurface>
      </SlideUp>
      <SlideUp className="flex min-w-0 flex-col gap-6">
      <CitizenSurface title="Case load" className="pro-caseload"><dl className="pro-metrics !gap-3 [&>div]:!rounded-xl [&>div]:!border [&>div]:!border-slate-200 [&>div]:!bg-slate-50 [&>div]:!p-4 [&_dd]:!text-3xl [&_dd]:!font-bold [&_dt]:!text-sm motion-safe:[&>div]:transition-transform motion-safe:[&>div:hover]:-translate-y-0.5">{metrics.map(([name, count]) => <div key={name}><dt>{name}</dt><CaseCount value={count}/></div>)}
        <div><dt>Pending requests</dt><CaseCount value={data.data.pending_count}/></div></dl>
        <Link className="text-link" to="/advocate/cases">Open My Cases</Link></CitizenSurface>
      <CitizenSurface title="Recent evidence and drafts" className="pro-activity [&_li>a]:!py-4 [&_li>a>svg]:h-10 [&_li>a>svg]:w-10 [&_li>a>svg]:rounded-lg [&_li>a>svg]:bg-blue-50 [&_li>a>svg]:p-2 [&_li_strong]:break-words [&_li_p]:text-sm">
        {!data.data.evidence.length && !data.data.drafts.length && <p className="muted">Uploaded records and saved drafts appear here.</p>}
        <ul>{data.data.evidence.slice(0, 4).map(item => <li key={item.id}><Link to={base + item.case_id + '/documents?document=' + item.id}>
          <FileText size={17} /><div><strong>{item.name}</strong><p className="muted">{item.case_title} · {formatDate(item.at)}</p></div></Link></li>)}
          {data.data.drafts.slice(0, 2).map(item => <li key={item.id}><Link to={item.case_id ? base + item.case_id + '/reports-drafts' : '/advocate/drafting'}>
            <FileText size={17} /><div><strong>{item.title}</strong><p className="muted">Draft · {formatDate(item.updated_at)}</p></div></Link></li>)}</ul>
      </CitizenSurface>
      </SlideUp>
    </StaggerContainer>}</div>
}

export function AdvocateCases() {
  const resource = useResource(professional.index)
  const [query, setQuery] = useState('')
  const [origin, setOrigin] = useState('all')
  const [stage, setStage] = useState('all')
  const [category, setCategory] = useState('')
  const [sort, setSort] = useState('updated')
  const [limit, setLimit] = useState(12)
  const search = useDeferredValue(query.trim().toLocaleLowerCase('en-IN'))
  const [removing, setRemoving] = useState<Index['cases'][number]>()
  const action = useAction()
  const cases = resource.data?.cases ?? []
  const filtered = cases.filter(item => (origin === 'all' || item.shared === (origin === 'shared')) &&
    (stage === 'all' || item.stage === stage) && (!category || item.category === category) &&
    (item.title + ' ' + item.category + ' ' + item.client).toLocaleLowerCase('en-IN').includes(search))
  if (sort === 'title') filtered.sort((a, b) => a.title.localeCompare(b.title))
  if (sort === 'review') filtered.sort((a, b) => Number(b.needs_review) - Number(a.needs_review))
  return <><PageHeading title="My Cases"><Link className="button button-primary" to={base + 'new'}>Create New Case</Link></PageHeading>
    <div className="phase-stack"><div className="panel detail-panel professional-filters">
      <label>Search cases<input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Title, client or legal category" /></label>
      <label>Case source<select value={origin} onChange={event => setOrigin(event.target.value)}><option value="all">All cases</option>
        <option value="independent">Independent</option><option value="shared">Citizen-shared</option></select></label>
      <label>Investigation stage<select value={stage} onChange={event => setStage(event.target.value)}><option value="all">All stages</option>
        {[...new Set(cases.map(item => item.stage))].map(item => <option key={item}>{item}</option>)}</select></label>
      <label>Category<select value={category} onChange={event => setCategory(event.target.value)}><option value="">All categories</option>
        {[...new Set(cases.map(item => item.category))].map(item => <option key={item}>{item}</option>)}</select></label>
      <label>Sort<select value={sort} onChange={event => setSort(event.target.value)}><option value="updated">Recently updated</option>
        <option value="review">Review needed</option><option value="title">Case title</option></select></label>
    </div>
      {!removing && <ActionFeedback action={action} />}
      {!resource.data ? <ResourceState label="cases" error={resource.error} retry={resource.retry} /> :
        filtered.length ? <ul className="pro-cards">{filtered.slice(0, limit).map(item => <RecordRow key={item.id} item={item}>
          <Link className={button} to={base + item.id}>Open case</Link>
          {!item.shared && <details className="case-management cit-menu-wrap"><summary className="icon-button" aria-label={'Manage ' + item.title}><MoreHorizontal size={19} /></summary><div className="professional-options">
            <Link to={base + item.id + '/edit'}>Edit case</Link>
            <button className="text-link" type="button" onClick={() => void action.run(async () => {
              await api.updateCase(item.id, { status: item.archived ? 'open' : 'closed' }); resource.retry()
            }, item.archived ? 'Case reopened.' : 'Case archived.')}>{item.archived ? 'Reopen' : 'Archive'}</button>
            <button className="text-link" type="button" onClick={() => setRemoving(item)}>Delete</button>
          </div></details>}
        </RecordRow>)}</ul> : <p className="muted">No cases match the current filters.</p>}
      {filtered.length > limit && <button className={button} type="button" onClick={() => setLimit(limit + 12)}>Show more cases</button>}
    </div>
    <ActionDialog open={!!removing} title="Permanently delete this independent case?" confirmLabel="Delete case" danger busy={action.busy}
      error={action.error} onClose={() => setRemoving(undefined)} onConfirm={() => {
        if (!removing) return
        void action.run(async () => { await api.deleteCase(removing.id); setRemoving(undefined); resource.retry() }, 'Case deleted.')
      }}>{removing?.title}</ActionDialog>
  </>
}
export function AdvocateNewCase() {
  const data = useResource(api.cases)
  const [mode, setMode] = useState<'dispute' | 'documents' | 'shared'>('dispute')
  const [files, setFiles] = useState<File[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [preview, setPreview] = useState<{ title: string; category: string; subtype: string }>()
  const [title, setTitle] = useState('')
  const [progress, setProgress] = useState<{ name: string; value: number }>()
  const lock = useRef(false)
  const saved = useRef('')
  const payload = useRef<object | undefined>(undefined)
  const uploaded = useRef(new Set<File>())
  const navigate = useNavigate()
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (mode === 'shared' || lock.current) return
    if (mode === 'documents' && !files.length && !saved.current) { setError('Select at least one document.'); return }
    setBusy(true); setError('')
    lock.current = true
    const fields = new FormData(event.currentTarget)
    try {
      payload.current ??= { request_id: crypto.randomUUID(), mode, description: fields.get('description'), client: fields.get('client'),
        location: fields.get('location'), objective: fields.get('objective'), title }
      if (!saved.current) saved.current = (await professional.create(payload.current)).id
      for (const file of files) {
        if (uploaded.current.has(file)) continue
        setProgress({ name: file.name, value: 0 })
        await preparationApi.upload(saved.current, file, value => setProgress({ name: file.name, value }))
        uploaded.current.add(file)
      }
      await professional.identify(saved.current)
      navigate(base + saved.current, { state: { saved: 'Case workspace created.' } })
    } catch (error) {
      if (!saved.current) payload.current = undefined
      setError(readableError(error))
    } finally { lock.current = false; setBusy(false); setProgress(undefined) }
  }
  function queue(items: File[]) {
    if (lock.current) return
    const invalid = items.filter(item => !validDocument(item))
    setError(invalid.length ? 'Unsupported or empty files: ' + invalid.map(item => item.name).join(', ') : '')
    setFiles(current => [...new Map([...current, ...items.filter(validDocument)].map(item =>
      [item.name + item.size + item.lastModified, item])).values()])
  }
  const shared = data.data?.filter(item => !item.can_edit)
  return <><PageHeading title="Create New Case" description="Choose the material you want to investigate." />
    <section className="panel detail-panel"><div className="pro-intake-modes" role="group" aria-label="Case intake method">
      {([{ key: 'dispute', label: 'Independent dispute', hint: 'Start with a reported matter' },
        { key: 'documents', label: 'Document-first investigation', hint: 'Start with legal records' },
        { key: 'shared', label: 'Citizen-shared case', hint: 'Open an existing connection' }] as const).map(item =>
        <button key={item.key} type="button" disabled={busy || !!saved.current} aria-pressed={mode === item.key}
          onClick={() => { setMode(item.key); setPreview(undefined); setError('') }}><strong>{item.label}</strong><small>{item.hint}</small></button>)}</div>
      {mode === 'shared' ? <div className="form-stack">
        {!data.data ? <ResourceState error={data.error} retry={data.retry} label="shared cases" /> : shared?.length ?
          <ul className="phase-findings">{shared.map(item => <li key={item.id}><Link className="text-link" to={base + item.id}>{item.title}</Link><p>{item.category}</p></li>)}</ul> :
          <p>No accepted shared cases are available.</p>}
        <Link className={button} to="/advocate/client-requests">Open Client Requests</Link>
      </div> : <form className="form-stack" onSubmit={event => void create(event)}>
        {error && <p role="alert">{error}</p>}
        {saved.current && error && <Link className="text-link" to={base + saved.current + '/documents'}>Open the saved case and manage its documents</Link>}
        <div className="form-columns">
          <label>Client name, if applicable<input name="client" maxLength={180} readOnly={!!saved.current} /></label>
          <label>Location or jurisdiction<input name="location" maxLength={180} readOnly={!!saved.current} /></label>
        </div>
        <label>{mode === 'documents' ? 'Context, if available' : 'Description of the dispute'}
          <textarea name="description" rows={5} maxLength={10000} minLength={mode === 'dispute' ? 12 : undefined}
            onChange={() => setPreview(undefined)} required={mode === 'dispute'} readOnly={!!saved.current} /></label>
        <div className="form-columns"><label>Case title <span className="optional-label">Optional</span><input name="title" maxLength={140}
          value={title} placeholder={preview?.title || 'Suggested during case setup'} onChange={event => setTitle(event.target.value)} readOnly={!!saved.current} /></label>
          <div><button type="button" className={button} disabled={busy || !!saved.current} onClick={event => {
            const form = event.currentTarget.form
            if (!form) return
            const fields = new FormData(form)
            void professional.preview({ request_id: crypto.randomUUID(), mode, description: fields.get('description') })
              .then(setPreview).catch(problem => setError(readableError(problem)))
          }}>Preview classification</button>
            {preview && <p role="status" className="muted">{preview.title ? preview.category + ' · ' + preview.subtype : 'Case type will use the uploaded document.'}</p>}</div></div>
        <label>Client objective<textarea name="objective" rows={2} maxLength={1500} readOnly={!!saved.current} /></label>
        <div className="cit-drop-zone" onDragOver={event => event.preventDefault()} onDrop={event => { event.preventDefault(); queue(Array.from(event.dataTransfer.files)) }}>
          <label>Choose or drop legal records<input type="file" multiple accept={acceptedDocuments} disabled={busy}
            onChange={event => { queue(Array.from(event.target.files ?? [])); event.target.value = '' }} /></label>
        </div>
        {!!files.length && <ul className="cit-file-list">{files.map((file, index) => <li key={file.name + index}><FileText size={16} aria-hidden="true" />{file.name}
          <button className="button button-text" type="button" disabled={busy || uploaded.current.has(file)}
            onClick={() => setFiles(current => current.filter(item => item !== file))}>Remove</button></li>)}</ul>}
        {progress && <div role="status" className="cit-upload-progress"><p>{progress.value === 1 ? 'Reading ' : 'Uploading '}{progress.name}</p>
          <progress max={1} value={progress.value} aria-label="Current file transfer" /></div>}
        <button className="button button-primary w-fit" type="submit" disabled={busy}>{busy ? 'Preparing case…' : saved.current ? 'Retry case setup' : 'Analyze and create case'}</button>
      </form>}
    </section>
  </>
}
