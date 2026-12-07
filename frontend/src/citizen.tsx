import { ArrowRight, FolderOpen, MoreHorizontal, Plus } from 'lucide-react'
import { useCallback, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, readableError, request } from './api'
import { phase2 } from './phase2/api'
import { useResource } from './resources'
import { useSession } from './session'
import { ActionDialog, Breadcrumb, EmptyState, Feedback, PageHeading, ResourceState, formatDate } from './ui'
import type { Source } from './workbench/api'
import { work } from './workbench/api'
import { Badge, SourceList } from './workbench/common'
import './citizen.css'
import { SharePanel } from './workbench/sharing'

type Action = { title: string; detail: string; target: 'preparation' | 'documents' | 'legal-aid' }
type Finding = { label: string; value: string; state: 'reported' | 'document_record' | 'disputed' | 'unknown' | 'estimated'; source: Source | null }
type Overview = {
  title: string; category: string; subtype: string; location: string; jurisdiction: string; stage: string
  summary: string; outcome: string; facts: Finding[]; parties: Finding[]; events: Finding[]; issues: string[]
  evidence: Source[]; questions: string[]; next_action: Action; notice: string
  mode: 'local' | 'gemini' | 'fallback'; highlights: Source[]
}
type Card = Pick<Overview, 'title' | 'category' | 'subtype' | 'stage' | 'summary' | 'next_action'> & {
  id: string; status: 'open' | 'closed' | 'in_progress'; updated_at: string
}

const listCases = (signal: AbortSignal) => request<Card[]>('/assistant/preparation', 'GET', undefined, signal)
const casePath = (id: string) => '/citizen/cases/' + id
const actionPath = (id: string, action: Action) => action.target === 'legal-aid' ? '/citizen/legal-aid' : casePath(id) + '/' + action.target
const askGemini = (id: string) => request<Overview>('/cases/' + id + '/preparation/assist', 'POST', { fictional_for_gemini: true })
const adviceLabels = { reported: 'Reported', document_record: 'Document record', disputed: 'Disputed', unknown: 'Unknown', estimated: 'Approximate' }

function Intake({ compact = false }: { compact?: boolean }) {
  const navigate = useNavigate()
  const attempt = useRef({ key: '', id: '' })
  const uploaded = useRef(new Set<File>())
  const files = useRef<File[]>([])
  const inFlight = useRef(false)
  const [caseId, setCaseId] = useState('')
  const [progress, setProgress] = useState('')
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (inFlight.current) return
    const form = new FormData(event.currentTarget)
    const description = String(form.get('description') ?? '').trim()
    const location = String(form.get('location') ?? '').trim()
    const outcome = String(form.get('outcome') ?? '').trim()
    if (description.length < 12) {
      setError('Add a sentence about what happened so we can begin.')
      return
    }
    inFlight.current = true
    setError('')
    try {
      const key = JSON.stringify([description, location, outcome])
      if (attempt.current.key !== key) {
        attempt.current = { key, id: crypto.randomUUID() }
        uploaded.current.clear()
      }
      setProgress('Analyzing your case…')
      const record = await request<Card>('/assistant/preparation', 'POST', { description, location, outcome, request_id: attempt.current.id })
      setCaseId(record.id)
      for (const file of files.current) {
        if (uploaded.current.has(file)) continue
        setProgress('Reading ' + file.name + '…')
        try {
          await phase2.upload(record.id, file, 'other')
        } catch (problem) {
          throw new Error(file.name + ' — ' + readableError(problem))
        }
        uploaded.current.add(file)
      }
      if (form.has('fictional')) {
        setProgress('Checking fictional case details with Gemini…')
        await askGemini(record.id)
      }
      navigate(casePath(record.id))
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Analysis could not finish. Try again.')
    } finally {
      inFlight.current = false
      setProgress('')
    }
  }

  return <form className="form-stack citizen-intake" onSubmit={submit}>
    {error && <Feedback error>{error}</Feedback>}
    <label>Describe your legal problem<textarea name="description" required minLength={12} maxLength={10000} rows={compact ? 4 : 6}
      readOnly={Boolean(progress || caseId)} placeholder="Tell us what happened and who was involved." /></label>
    {compact ? <p className="muted">For example, a shop refused to repair a laptop under warranty, or a landlord kept your security deposit.</p> : <>
      <div className="form-columns">
        <label>Where did the incident happen? <span className="optional-label">Optional</span>
          <input name="location" maxLength={180} readOnly={Boolean(progress || caseId)} placeholder="City and state" />
        </label>
        <label>What outcome do you want? <span className="optional-label">Optional</span>
          <input name="outcome" maxLength={500} readOnly={Boolean(progress || caseId)} placeholder="For example, a refund" />
        </label>
      </div>
      <label>Upload supporting documents <span className="optional-label">Optional</span>
        <input type="file" multiple accept=".pdf,.docx,.txt,.png,.jpg,.jpeg" disabled={Boolean(progress)}
          onChange={(event) => { files.current = Array.from(event.target.files ?? []) }} />
      </label>
      <label className="check-row"><input type="checkbox" name="fictional" disabled={Boolean(progress)} />
        All case text is fictional. Allow Gemini to prioritize reported details.</label>
    </>}
    <div className="phase-actions">
      <button className="button button-primary" type="submit" disabled={Boolean(progress)}>
        {error ? 'Retry case analysis' : compact ? 'Analyze & Start Case' : 'Analyze Case'} <ArrowRight size={17} aria-hidden="true" />
      </button>
      {caseId && error && <Link className="button button-outline" to={casePath(caseId)}>Open saved case</Link>}
      {progress && <span role="status">{progress}</span>}
    </div>
  </form>
}

export function CitizenNewCase() {
  return <><Breadcrumb to="/citizen/cases" label="My Cases" current="New Case" /><PageHeading title="New Case" />
    <section className="panel form-panel"><Intake /></section></>
}

export function CitizenDashboard() {
  const { account } = useSession()
  const result = useResource(listCases)
  const active = result.data?.filter((item) => item.status !== 'closed')
  return <>
    <PageHeading title={'Welcome, ' + (account?.name.split(/\s+/)[0] ?? '')} />
    <section className="panel intake-panel"><Intake compact /></section>
    {!active ? <ResourceState error={result.error} retry={result.retry} label="cases" /> : active.length ? <div className="dashboard-grid">
      <section className="panel list-panel">
        <div className="list-heading"><h2>Recent cases</h2><Link className="text-link" to="/citizen/cases">View all cases</Link></div>
        <ul className="case-list">{active.slice(0, 4).map((item) => <li className="citizen-list-row" key={item.id}>
          <div><strong>{item.title}</strong><p className="muted">{item.category} · {item.stage}</p></div>
          <Link className="button button-outline button-small" to={casePath(item.id)}>Continue Case</Link>
        </li>)}</ul>
      </section>
      <section className="panel detail-panel next-panel"><h2>Pending actions</h2>
        {active.slice(0, 3).map((item) => <div className="next-item" key={item.id}>
          <Link className="text-link" to={actionPath(item.id, item.next_action)}>{item.next_action.title} <ArrowRight size={15} /></Link>
          <span className="muted">{item.title}</span>
        </div>)}
      </section>
    </div> : <EmptyState icon={FolderOpen} title="No active cases" description="Describe your problem to start preparing your case." />}
  </>
}

export function CitizenCases() {
  const result = useResource(listCases)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [archive, setArchive] = useState(false)
  const [selection, setSelection] = useState<Card>()
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const query = search.trim().toLowerCase()
  const categories = Array.from(new Set(result.data?.map((item) => item.category) ?? [])).sort()
  const visible = result.data?.filter((item) => (item.status === 'closed') === archive && (!category || item.category === category)
    && [item.title, item.category, item.subtype, item.summary].some((value) => value.toLowerCase().includes(query)))

  async function manage(item: Card, action: 'archive' | 'reopen' | 'delete') {
    setError('')
    setMessage('')
    setBusy(true)
    try {
      if (action === 'delete') await api.deleteCase(item.id)
      else await api.updateCase(item.id, { status: action === 'archive' ? 'closed' : 'open' })
      result.setData(result.data?.filter((entry) => entry.id !== item.id))
      setSelection(undefined)
      setMessage(action === 'delete' ? 'Case deleted.' : action === 'archive' ? 'Case archived.' : 'Case reopened.')
      result.retry()
    } catch (problem) {
      setError(readableError(problem))
    } finally {
      setBusy(false)
    }
  }

  return <>
    <PageHeading title="My Cases"><Link to="/citizen/cases/new" className="button button-primary"><Plus size={17} /> New Case</Link></PageHeading>
    {message && <Feedback>{message}</Feedback>}
    {error && !selection && <Feedback error>{error}</Feedback>}
    {!visible ? <ResourceState error={result.error} retry={result.retry} label="cases" /> :
      <section className="panel list-panel">
        <div className="list-heading citizen-filters">
          <label>Search cases<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
          <label>Category<select value={category} onChange={(event) => setCategory(event.target.value)}>
            <option value="">All categories</option>{categories.map((item) => <option key={item}>{item}</option>)}
          </select></label>
          <label>Case view<select value={archive ? 'archived' : 'active'} onChange={(event) => setArchive(event.target.value === 'archived')}>
            <option value="active">Active cases</option><option value="archived">Archived cases</option>
          </select></label>
        </div>
        {visible.length ? <ul className="case-list">{visible.map((item) => <li className="citizen-list-row" key={item.id}>
          <div className="citizen-row-content">
            <h2>{item.title}</h2>
            <p className="muted">{item.category} · {item.subtype} · Updated {formatDate(item.updated_at)}</p>
            <p>{item.summary}</p>
            <p className="muted"><strong>{item.stage}</strong>{item.status !== 'closed' && <> · {item.next_action.title}</>}</p>
          </div>
          <div className="citizen-row-controls">
            <Link className="button button-outline button-small" to={casePath(item.id)}>Open Case</Link>
            <details className="case-management">
              <summary className="icon-button" aria-label={'Manage ' + item.title}><MoreHorizontal size={21} /></summary>
              <div>
                <button type="button" disabled={busy} onClick={() => void manage(item, item.status === 'closed' ? 'reopen' : 'archive')}>
                  {item.status === 'closed' ? 'Reopen case' : 'Archive case'}</button>
                <button type="button" disabled={busy} onClick={(event) => {
                  event.currentTarget.closest('details')?.removeAttribute('open')
                  setSelection(item)
                  setError('')
                }}>Delete case</button>
              </div>
            </details>
          </div>
        </li>)}</ul> : <EmptyState icon={FolderOpen} title="No matching cases" description="Choose another filter or start a case." />}
      </section>}
    <ActionDialog open={Boolean(selection)} title="Permanently delete this case?" danger confirmLabel="Delete case" busy={busy} error={error}
      onClose={() => { setSelection(undefined); setError('') }} onConfirm={() => { if (selection) void manage(selection, 'delete') }}>
      This permanently removes {selection?.title} from your workspace.
    </ActionDialog>
  </>
}

function Findings({ items, id }: { items: Finding[]; id: string }) {
  return <dl className="citizen-findings">{items.map((item, index) => <div key={item.label + index}>
    <dt>{item.label}</dt><dd>{item.value}<Badge status={adviceLabels[item.state]} />
      {item.source && <details><summary>Source</summary><SourceList items={[item.source]} caseId={id} role="citizen" /></details>}</dd>
  </div>)}</dl>
}

export function MyAdvocate() {
  const cases = useResource(listCases)
  const result = useResource(work.connections)
  const [selected, setSelected] = useState('')
  return <><PageHeading title="My Advocate" description="Connect a case to a verified advocate you already know." />
    <section className="panel detail-panel form-stack"><label>Choose a case<select value={selected} onChange={event => setSelected(event.target.value)}>
      <option value="">Select a case</option>{cases.data?.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
    </select></label>
      {!cases.data && <ResourceState error={cases.error} retry={cases.retry} label="cases" />}
      <p className="muted">You choose which case records to share. If you need help finding a legal adviser, <Link className="text-link" to="/citizen/legal-aid">ask Legal Aid</Link>.</p>
    </section>
    {selected && <SharePanel key={selected} caseId={selected} onChanged={result.retry} />}
    <section className="panel detail-panel"><h2>Case requests and connections</h2>
      {!result.data ? <ResourceState error={result.error} retry={result.retry} label="connections" /> : result.data.length ?
        <ul className="case-list">{result.data.map(item => <li className="citizen-list-row" key={item.id}>
          <div><strong>{item.advocate_name || item.email}</strong><p>{item.case_title} · {item.status}</p>
            {!!item.unread && <p>{item.unread} unread {item.unread === 1 ? 'message' : 'messages'}</p>}</div>
          <div className="phase-actions"><button type="button" className="button button-outline button-small" onClick={() => setSelected(item.case_id)}>Manage request</button>
            {item.status === 'accepted' && (item.selection.messages || item.selection.evidence_requests) &&
              <Link className="text-link" to={casePath(item.case_id) + '/case-updates?view=messages&thread=' + item.id}>Open conversation</Link>}</div>
        </li>)}</ul> : <p className="muted">No requests or active connections.</p>}
    </section></>
}

export function CitizenOverview({ caseId, children }: { caseId: string; children: React.ReactNode }) {
  const load = useCallback((signal: AbortSignal) => request<Overview>('/cases/' + caseId + '/preparation', 'GET', undefined, signal), [caseId])
  const result = useResource(load)
  const [consent, setConsent] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const data = result.data
  if (!data) return <ResourceState label="case overview" error={result.error} retry={result.retry} />

  async function assist() {
    setBusy(true)
    setError('')
    try {
      result.setData(await askGemini(caseId))
    } catch (problem) {
      setError(readableError(problem))
    } finally {
      setBusy(false)
    }
  }

  return <>
    <Breadcrumb to="/citizen/cases" label="My Cases" current={data.title} />
    <PageHeading title={data.title} description={data.category + ' · ' + data.subtype}>
      <Badge status={data.stage} />
      <Link className="button button-outline button-small" to={casePath(caseId) + '/case-updates?view=share'}>Connect with Advocate</Link>
    </PageHeading>
    <p className="citizen-location muted">{data.location}{data.jurisdiction === 'Jurisdiction to confirm' ? ' · Jurisdiction to confirm' : ''}</p>
    {children}
    <section className="panel detail-panel citizen-next">
      <h2>Immediate next action</h2><strong>{data.next_action.title}</strong><p>{data.next_action.detail}</p>
      <Link className="button button-primary button-small" to={actionPath(caseId, data.next_action)}>
        {data.next_action.target === 'documents' ? 'Open Documents' : data.next_action.target === 'legal-aid' ? 'Open Legal Aid' : 'Open Preparation'}
        <ArrowRight size={16} aria-hidden="true" />
      </Link>
    </section>
    <section className="panel detail-panel citizen-overview">
      {data.facts.length > 0 && <section className="citizen-key-facts"><h2>Key case information</h2><Findings items={data.facts} id={caseId} /></section>}
      <section className="citizen-narrative"><h2>Case summary</h2><p>{data.summary}</p><p className="muted">{data.notice}</p></section>
      <section><h2>Parties involved</h2>{data.parties.length ? <Findings items={data.parties} id={caseId} /> : <p>Parties and roles to confirm.</p>}</section>
      <section><h2>Desired outcome</h2><p>{data.outcome}</p></section>
      <section><h2>Important events</h2>
        {data.events.length ? <Findings items={data.events.map((item) => ({ ...item, value: item.value === 'Unknown' ? 'Date not provided' : item.value }))} id={caseId} />
          : <p>No incident dates recorded yet.</p>}
      </section>
      <section><h2>Important findings and missing information</h2>
        <ul className="citizen-issues">{data.issues.map((item) => <li key={item}>{item}</li>)}</ul>
        <details><summary>Available supporting documents ({data.evidence.length})</summary><SourceList items={data.evidence} caseId={caseId} role="citizen" /></details>
      </section>
      <details><summary>{data.mode === 'gemini' ? 'Gemini-selected case excerpts' : data.mode === 'fallback' ? 'Local analysis after Gemini was unavailable' : 'Local analysis and optional Gemini review'}</summary>
        {data.highlights.length > 0 && <SourceList items={data.highlights} caseId={caseId} role="citizen" />}
        {error && <Feedback error>{error}</Feedback>}
        <label className="check-row"><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
          All case text and interview answers are fictional. Allow Gemini to prioritize reported details.</label>
        <button className="button button-outline button-small" disabled={!consent || busy} onClick={() => void assist()}>
          {busy ? 'Reviewing fictional details…' : 'Review fictional details with Gemini'}
        </button>
      </details>
    </section>
  </>
}
