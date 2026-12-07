import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, readableError } from '../api'
import { phase2 } from '../phase2/api'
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
  return <li className="professional-row"><div><strong>{item.title}</strong>
    <p className="muted">{item.category} · {item.shared ? 'Citizen-shared' : 'Independent'} · {item.stage}</p>
    {item.client && <p>Client · {item.client}</p>}
    {item.issue && <p>{item.issue}</p>}
    <p className="muted">Updated {formatDate(item.updated_at)}</p>
  </div><div className="phase-actions">{children}</div></li>
}

export function AdvocateDashboard() {
  const data = useResource(professional.index)
  const { account } = useSession()
  const cases = data.data?.cases.filter(item => !item.archived) ?? []
  const priorities = [...cases].filter(item => item.needs_review || item.issue)
    .sort((a, b) => Number(b.needs_review) - Number(a.needs_review)).slice(0, 5)
  return <><PageHeading title={account ? 'Welcome, ' + account.name : 'Advocate Dashboard'}>
    <Link className="button button-primary" to={base + 'new'}>Create New Case</Link>
  </PageHeading>
    {!data.data ? <ResourceState error={data.error} retry={data.retry} label="advocate workspace" /> : <div className="phase-stack">
      <section className="panel detail-panel"><h2>Needs your attention</h2>
        {data.data.requests.length > 0 && <ul className="phase-findings">{data.data.requests.map(item => <li key={item.id}>
          <Link className="text-link" to="/advocate/client-requests">{item.case_title}</Link>
          <p>{item.purpose || 'Pending client request'}</p></li>)}</ul>}
        {priorities.length > 0 ? <ul className="professional-list">{priorities.map(item => <RecordRow item={item} key={item.id}>
          {item.needs_review && <strong>Review affected by new evidence</strong>}<Link className={button} to={base + item.id}>Continue investigation</Link>
        </RecordRow>)}</ul> : !data.data.requests.length && <p className="muted">There are no pending requests or investigation priorities recorded.</p>}
      </section>
      <section className="panel detail-panel"><h2>Recent cases</h2>
        {cases.length ? <ul className="professional-list">{cases.slice(0, 6).map(item => <RecordRow item={item} key={item.id}>
          <Link className={button} to={base + item.id}>Open case</Link></RecordRow>)}</ul> : <p className="muted">New and shared cases appear here.</p>}
      </section>
      <section className="panel detail-panel"><h2>Recent evidence and drafts</h2>
        {!data.data.evidence.length && !data.data.drafts.length && <p className="muted">There are no accessible evidence records or drafts yet.</p>}
        <ul className="phase-findings">
          {data.data.evidence.map(item => <li key={item.id}><Link className="text-link" to={base + item.case_id + '/documents?document=' + item.id}>{item.name}</Link>
            <p className="muted">{item.case_title} · Uploaded {formatDate(item.at)}</p></li>)}
          {data.data.drafts.map(item => <li key={item.id}><Link className="text-link" to={item.case_id ? base + item.case_id + '/reports-drafts' : '/advocate/drafting'}>{item.title}</Link>
            <p className="muted">Draft · {formatDate(item.updated_at)}</p></li>)}
        </ul>
      </section>
    </div>}</>
}

export function AdvocateCases() {
  const resource = useResource(professional.index)
  const [query, setQuery] = useState('')
  const [origin, setOrigin] = useState('all')
  const [stage, setStage] = useState('all')
  const [removing, setRemoving] = useState<Index['cases'][number]>()
  const action = useAction()
  const cases = resource.data?.cases ?? []
  const filtered = cases.filter(item => (origin === 'all' || item.shared === (origin === 'shared')) &&
    (stage === 'all' || item.stage === stage) &&
    (item.title + ' ' + item.category + ' ' + item.client).toLocaleLowerCase('en-IN').includes(query.trim().toLocaleLowerCase('en-IN')))
  return <><PageHeading title="My Cases"><Link className="button button-primary" to={base + 'new'}>Create New Case</Link></PageHeading>
    <div className="panel detail-panel"><div className="professional-filters">
      <label>Search cases<input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Title, client or legal category" /></label>
      <label>Case source<select value={origin} onChange={event => setOrigin(event.target.value)}><option value="all">All cases</option>
        <option value="independent">Independent</option><option value="shared">Citizen-shared</option></select></label>
      <label>Investigation stage<select value={stage} onChange={event => setStage(event.target.value)}><option value="all">All stages</option>
        {[...new Set(cases.map(item => item.stage))].map(item => <option key={item}>{item}</option>)}</select></label>
    </div>
      {!removing && <ActionFeedback action={action} />}
      {!resource.data ? <ResourceState label="cases" error={resource.error} retry={resource.retry} /> :
        filtered.length ? <ul className="professional-list">{filtered.map(item => <RecordRow key={item.id} item={item}>
          <Link className={button} to={base + item.id}>Open case</Link>
          {!item.shared && <details><summary>Manage case</summary><div className="professional-options">
            <button className="text-link" type="button" onClick={() => void action.run(async () => {
              await api.updateCase(item.id, { status: item.archived ? 'open' : 'closed' }); resource.retry()
            }, item.archived ? 'Case reopened.' : 'Case archived.')}>{item.archived ? 'Reopen' : 'Archive'}</button>
            <button className="text-link" type="button" onClick={() => setRemoving(item)}>Delete</button>
          </div></details>}
        </RecordRow>)}</ul> : <p className="muted">No cases match the current filters.</p>}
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
  const saved = useRef('')
  const payload = useRef<object | undefined>(undefined)
  const uploaded = useRef(new Set<File>())
  const navigate = useNavigate()
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (mode === 'shared') return
    if (mode === 'documents' && !files.length && !saved.current) { setError('Select at least one document.'); return }
    setBusy(true); setError('')
    const fields = new FormData(event.currentTarget)
    try {
      payload.current ??= { request_id: crypto.randomUUID(), mode, description: fields.get('description'), client: fields.get('client'),
        location: fields.get('location'), objective: fields.get('objective') }
      if (!saved.current) saved.current = (await professional.create(payload.current)).id
      for (const file of files) {
        if (uploaded.current.has(file)) continue
        await phase2.upload(saved.current, file, 'other')
        uploaded.current.add(file)
      }
      await professional.identify(saved.current)
      navigate(base + saved.current, { state: { saved: 'Case workspace created.' } })
    } catch (error) {
      if (!saved.current) payload.current = undefined
      setError(readableError(error))
    } finally { setBusy(false) }
  }
  const shared = data.data?.filter(item => !item.can_edit)
  return <><PageHeading title="Create New Case" description="Choose the material you want to investigate." />
    <section className="panel detail-panel"><div className="professional-filters">
      <label>Case intake method<select value={mode} disabled={busy || !!saved.current} onChange={event => setMode(event.target.value as typeof mode)}>
        <option value="dispute">Investigate a legal dispute</option><option value="documents">Analyze legal documents or a court decision</option>
        <option value="shared">Continue a citizen-shared case</option></select></label></div>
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
            required={mode === 'dispute'} readOnly={!!saved.current} /></label>
        <label>Client objective<textarea name="objective" rows={2} maxLength={1500} readOnly={!!saved.current} /></label>
        <label>Supporting documents<input type="file" multiple accept=".pdf,.docx,.txt,.jpg,.jpeg,.png" disabled={busy}
          onChange={event => setFiles(Array.from(event.target.files ?? []))} /></label>
        {!!files.length && <ul className="phase-findings">{files.map((file, index) => <li key={file.name + index}>{file.name}</li>)}</ul>}
        <button className="button button-primary w-fit" type="submit" disabled={busy}>{busy ? 'Preparing case…' : saved.current ? 'Retry case setup' : 'Analyze and create case'}</button>
      </form>}
    </section>
  </>
}
