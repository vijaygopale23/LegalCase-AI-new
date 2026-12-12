import { ArrowRight, CalendarDays, ClipboardList, FileCheck2, FolderOpen, HandHeart, MessageSquare, MoreHorizontal, Plus, Users } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, readableError, request } from './api'
import { ClassificationExplanation } from './components/explainability'
import { useCitizenSession } from './citizen-session'
import { CitizenNext, CitizenSources, CitizenStatus, CitizenSurface, RecordsReady, ViewSwitch, citizenCase, conversationPath, useCitizenView } from './citizen-ui'
import { AdvocateDiscovery } from './discovery'
import { useResource } from './resources'
import { useSession } from './session'
import { ActionDialog, Breadcrumb, EmptyState, Feedback, PageHeading, ResourceState, formatDate } from './ui'
import type { Source } from './workbench/api'
import { SharePanel } from './workbench/sharing'

type Action = { title: string; detail: string; target: 'preparation' | 'documents' | 'legal-aid' }
type Finding = { label: string; value: string; state: 'reported' | 'document_record' | 'disputed' | 'unknown' | 'estimated'; source: Source | null }
type Overview = {
  title: string; category: string; subtype: string; location: string; jurisdiction: string; stage: string
  summary: string; outcome: string; facts: Finding[]; parties: Finding[]; events: Finding[]; issues: string[]
  supporting_documents: Source[]; next_action: Action; notice: string
  mode: 'local' | 'gemini' | 'fallback'; highlights: Source[]; records_available: number; records_required: number
}
type Card = Pick<Overview, 'title' | 'category' | 'subtype' | 'stage' | 'summary' | 'next_action' | 'location' | 'records_available' | 'records_required'> & {
  id: string; status: 'open' | 'closed' | 'in_progress'; updated_at: string; financial_fact: string
}
type Next = { title: string; reason: string; priority: string; action: { target: string; key: string; label: string } }
type EvidenceSummary = {
  timeline: { title: string; date: string; status: string; sources: Source[] }[]
  gaps: { title: string; reason: string; action: string; priority: string; sources: Source[]; target: string }[]
}

const listCases = (signal: AbortSignal) => request<Card[]>('/assistant/preparation', 'GET', undefined, signal)
const actionPath = (id: string, action: Action) => action.target === 'legal-aid' ? '/citizen/legal-aid' : citizenCase(id) + '/' + action.target
const askGemini = (id: string) => request<Overview>('/cases/' + id + '/preparation/assist', 'POST', { fictional_for_gemini: true })
const factLabels = { reported: 'Reported', document_record: 'In a record', disputed: 'Disputed', unknown: 'To confirm', estimated: 'Estimated' }
const knownLocation = (value: string) => value && value !== 'Location to confirm' ? value : ''

function nextPath(id: string, action: Next['action']) {
  const base = citizenCase(id)
  if (['legal-aid', 'emergency'].includes(action.target)) return '/citizen/legal-aid'
  if (action.target === 'step') return base + '/resolution#resolution-step-' + action.key
  if (action.target === 'authority') return base + '/resolution#authority-' + action.key
  if (action.target === 'resolution-record') return base + '/resolution#resolution-record'
  if (action.target === 'drafts-report' && action.key) return base + '/drafts-report?kind=' + encodeURIComponent(action.key)
  return base + '/' + action.target
}

function useNext(caseId: string) {
  return useResource(useCallback(async (signal: AbortSignal) => caseId ?
    (await request<{ immediate: Next }>('/cases/' + caseId + '/resolution', 'GET', undefined, signal)).immediate : null, [caseId]))
}

export function CitizenDashboard() {
  const { account } = useSession()
  const { connections, connectionError, reloadConnections } = useCitizenSession()
  const result = useResource(listCases)
  const active = result.data?.filter(item => item.status !== 'closed').sort((a, b) =>
    Number(b.next_action.target === 'legal-aid') - Number(a.next_action.target === 'legal-aid')) ?? []
  const main = active[0]
  const immediate = useNext(main?.id ?? '')
  const connected = connections?.filter(item => item.status === 'accepted')
  const unread = connections?.reduce((sum, row) => sum + (row.unread ?? 0), 0)
  return <>
    <PageHeading title={'Welcome, ' + (account?.name.trim().split(/\s+/)[0] || 'there')}
      description={main ? 'Pick up where you left off and see what needs your attention.' : 'Prepare your case one step at a time.'}>
      <Link to="/citizen/cases/new" className="button button-primary"><Plus size={18} /> New Case</Link>
    </PageHeading>
    {!result.data ? <ResourceState error={result.error} retry={result.retry} label="cases" /> : <div className="cit-dashboard">
      {main ? <>
        <section className="cit-dashboard-hero">
          <div className="cit-case-kicker"><ClipboardList size={18} aria-hidden="true" /> {main.category}{knownLocation(main.location) && ' · ' + main.location}</div>
          <Link to={citizenCase(main.id)} className="cit-hero-case">{main.title}</Link>
          {main.financial_fact && <strong className="cit-case-amount">{main.financial_fact}</strong>}
          <div className="cit-hero-action"><span>Recommended next action</span><h2>{immediate.data?.title ?? main.next_action.title}</h2>
            <p>{immediate.data?.reason ?? main.next_action.detail}</p></div>
          <div className="phase-actions">
            <Link className="button button-primary" to={immediate.data ? nextPath(main.id, immediate.data.action) : actionPath(main.id, main.next_action)}>
              {immediate.data?.action.label ?? 'Take the next step'} <ArrowRight size={17} /></Link>
            <Link className="button button-outline" to={citizenCase(main.id)}>Continue case</Link>
          </div>
        </section>
        <CitizenSurface title="Case preparation" className="cit-dash-preparation">
          <RecordsReady count={main.records_available} total={main.records_required} />
          <Link className="text-link" to={citizenCase(main.id) + '/preparation'}>Review your checklist <ArrowRight size={15} /></Link>
          {active.length > 1 && <div className="cit-dash-other"><h3>Other actions</h3>{active.slice(1, 4).map(row =>
            <Link key={row.id} className="cit-compact-row" to={actionPath(row.id, row.next_action)}><div><strong>{row.next_action.title}</strong><p>{row.title}</p></div><ArrowRight size={16} /></Link>
          )}</div>}
        </CitizenSurface>
      </> : <section className="cit-dashboard-hero cit-dash-onboarding">
        <span className="cit-icon"><FolderOpen size={25} aria-hidden="true" /></span>
        <h2>Start with what happened</h2><p>Describe the problem in your own words. LegalCase-AI will help you identify useful records and decide what to do next.</p>
        <Link to="/citizen/cases/new" className="button button-primary">Start your first case <ArrowRight size={17} /></Link>
      </section>}
      <CitizenSurface title="Active cases" aside={<Link className="text-link" to="/citizen/cases">View all</Link>}>
        {active.length ? <ul className="cit-compact-list">{active.slice(0, 4).map(row => <li key={row.id}><Link to={citizenCase(row.id)} className="cit-compact-row">
          <span className="cit-icon"><FolderOpen size={18} /></span><div><strong>{row.title}</strong><p>{row.category} · {row.stage}</p></div><ArrowRight size={17} /></Link></li>)}</ul>
          : <p className="muted">Your active cases will appear here.</p>}
      </CitizenSurface>
      <CitizenSurface title="Help and connections">
        <Link to="/citizen/legal-aid" className="cit-compact-row"><span className="cit-icon"><HandHeart size={18} /></span><div><strong>Legal Aid</strong><p>Ask a question in a private conversation.</p></div><ArrowRight size={17} /></Link>
        <Link to="/citizen/find-advocate" className="cit-compact-row"><span className="cit-icon"><Users size={18} /></span><div><strong>Find an Advocate</strong>
          <p>{connected ? connected.length + (connected.length === 1 ? ' active connection' : ' active connections') : 'Manage case sharing'}</p></div><ArrowRight size={17} /></Link>
        <Link to="/citizen/messages" className="cit-compact-row"><span className="cit-icon"><MessageSquare size={18} /></span><div><strong>Messages</strong>
          <p>{unread ? unread + ' unread' : 'Case conversations and evidence requests'}</p></div><ArrowRight size={17} /></Link>
        {connectionError && <button type="button" className="text-link" onClick={reloadConnections}>Retry loading connections</button>}
      </CitizenSurface>
      {result.data.length > 0 && <CitizenSurface title="Recent case activity" className="cit-dash-activity">
        <ul className="cit-activity-grid">{result.data.slice(0, 3).map(row => <li key={row.id}>
          <CalendarDays size={17} aria-hidden="true" /><div><Link className="text-link" to={citizenCase(row.id) + '/case-updates'}>{row.title}</Link>
            <p>Updated {formatDate(row.updated_at)}</p></div></li>)}</ul>
      </CitizenSurface>}
    </div>}
  </>
}

export function CitizenCases() {
  const result = useResource(listCases)
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')
  const [archive, setArchive] = useState(false)
  const [sort, setSort] = useState('updated')
  const [page, setPage] = useState(1)
  const categories = Array.from(new Set(result.data?.map(item => item.category))).sort()
  useEffect(() => { const timer = setTimeout(() => setQuery(search.trim().toLocaleLowerCase()), 180); return () => clearTimeout(timer) }, [search])
  const records = result.data?.filter(item => (item.status === 'closed') === archive &&
    (!category || item.category === category) &&
    [item.title, item.category, item.subtype, item.summary].some(value => value.toLocaleLowerCase().includes(query)))
  if (sort === 'title') records?.sort((a, b) => a.title.localeCompare(b.title))
  return <>
    <PageHeading title="My Cases" description="Continue preparing a case or find an archived record.">
      <Link to="/citizen/cases/new" className="button button-primary"><Plus size={18} /> New Case</Link></PageHeading>
    <CitizenSurface className="cit-filters form-stack">
      <label>Search cases<input type="search" placeholder="Search by title or topic" value={search} onChange={event => { setSearch(event.target.value); setPage(1) }} /></label>
      <label>Category<select value={category} onChange={event => { setCategory(event.target.value); setPage(1) }}>
        <option value="">All categories</option>{categories.map(name => <option key={name}>{name}</option>)}</select></label>
      <label>View<select value={archive ? 'archived' : 'active'} onChange={event => { setArchive(event.target.value === 'archived'); setPage(1) }}>
        <option value="active">Active cases</option><option value="archived">Archived cases</option></select></label>
      <label>Sort<select value={sort} onChange={event => { setSort(event.target.value); setPage(1) }}>
        <option value="updated">Recently updated</option><option value="title">Title A–Z</option></select></label>
    </CitizenSurface>
    {!records ? <ResourceState error={result.error} retry={result.retry} label="cases" /> : records.length ?
      <><div className="cit-case-grid">{records.slice((page - 1) * 9, page * 9).map(item => <CitizenSurface key={item.id} className="cit-case-card">
        <div className="cit-case-meta"><span className="cit-icon"><FolderOpen size={19} /></span>
          <CitizenStatus tone={archive ? 'neutral' : 'info'}>{archive ? 'Archived' : item.stage}</CitizenStatus>
          <CitizenCaseMenu id={item.id} title={item.title} closed={archive} onChanged={result.retry} />
        </div>
        <div><Link className="cit-card-title" to={citizenCase(item.id)}>{item.title}</Link>
          <p className="muted">{[item.category, knownLocation(item.location)].filter(Boolean).join(' · ')}</p></div>
        {item.financial_fact && <strong className="cit-case-amount">{item.financial_fact}</strong>}
        <RecordsReady count={item.records_available} total={item.records_required} />
        {!archive && <p className="cit-card-action">{item.next_action.title}</p>}
        <div className="cit-card-footer"><span className="muted">{formatDate(item.updated_at)}</span>
          <Link className="text-link" to={citizenCase(item.id)}>Continue case <ArrowRight size={16} /></Link></div>
      </CitizenSurface>)}</div>
      {records.length > 9 && <div className="cit-page-controls"><button className="button button-outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
        <span>Page {page} of {Math.ceil(records.length / 9)}</span><button className="button button-outline" disabled={page * 9 >= records.length} onClick={() => setPage(page + 1)}>Next</button></div>}</>
      : <CitizenSurface><EmptyState icon={FolderOpen} title={archive ? 'No archived cases found' : 'No cases found'} description="Try changing the filters or start a new case." /></CitizenSurface>}
  </>
}

export function CitizenCaseMenu({ id, title, closed, onChanged, caseBase = '/citizen/cases' }: {
  id: string; title: string; closed: boolean; onChanged?: () => void; caseBase?: string
}) {
  const navigate = useNavigate()
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function manage(remove = false) {
    setError('')
    setBusy(true)
    try {
      if (remove) await api.deleteCase(id)
      else await api.updateCase(id, { status: closed ? 'open' : 'closed' })
      setConfirm(false)
      if (onChanged && !remove) onChanged()
      else if (remove && caseBase === '/citizen/cases' && onChanged) onChanged()
      else navigate(caseBase, { replace: true })
    } catch (problem) {
      setError(readableError(problem))
    } finally { setBusy(false) }
  }
  return <div className="cit-menu-wrap">
    <details className="case-management">
      <summary className="icon-button" aria-label={'Manage ' + title}><MoreHorizontal size={21} /></summary>
      <div><Link to={caseBase + '/' + id + '/edit'}>Edit case details</Link>
        <button type="button" disabled={busy} onClick={event => { event.currentTarget.closest('details')?.removeAttribute('open'); void manage() }}>
          {closed ? 'Reopen case' : 'Archive case'}</button>
        <button type="button" className="button-danger-text" disabled={busy} onClick={event => {
          event.currentTarget.closest('details')?.removeAttribute('open'); setError(''); setConfirm(true)
        }}>Delete case</button></div>
    </details>
    {error && !confirm && <Feedback error>{error}</Feedback>}
    <ActionDialog open={confirm} title="Permanently delete this case?" danger confirmLabel="Delete case" busy={busy} error={error}
      onClose={() => setConfirm(false)} onConfirm={() => void manage(true)}>This permanently removes {title} and its case records.</ActionDialog>
  </div>
}

export function CitizenCaseHeader({ caseId, title, category, closed, prepared }: {
  caseId: string; title: string; category: string; closed: boolean; prepared?: Overview
}) {
  const { connections } = useCitizenSession()
  const grant = connections?.find(item => item.case_id === caseId && item.status === 'accepted')
  const canConverse = grant && (grant.selection.messages || grant.selection.evidence_requests)
  return <>
    <Breadcrumb to="/citizen/cases" label="My Cases" current={title} />
    <header className="cit-case-header">
      <div className="cit-case-heading"><div><p>{category}{prepared && knownLocation(prepared.location) && ' · ' + prepared.location}</p>
        <h1>{title}</h1></div><div className="cit-case-toolbar">
        {grant ? <Link className="button button-outline" to={canConverse ? conversationPath(caseId, grant.id) : citizenCase(caseId) + '/case-updates?view=share'}>
          {canConverse ? <MessageSquare size={17} /> : <Users size={17} />} {grant.advocate_name || 'Connected advocate'}</Link> :
          <Link className="button button-outline" to={'/citizen/find-advocate?' + new URLSearchParams({ case: caseId })}><Users size={17} /> Find an Advocate</Link>}
        <CitizenCaseMenu id={caseId} title={title} closed={closed} /></div></div>
      <div className="cit-case-header-status">
        <CitizenStatus tone={closed ? 'neutral' : 'good'}>{closed ? 'Archived' : prepared?.stage ?? 'Active case'}</CitizenStatus>
        {!closed && prepared && <Link className="text-link" to={citizenCase(caseId) + '/resolution'}>Review next action <ArrowRight size={15} /></Link>}
      </div>
    </header>
  </>
}

export function MyAdvocate() {
  const cases = useResource(listCases)
  const { connections, connectionError, reloadConnections } = useCitizenSession()
  const [params, setParams] = useSearchParams()
  const selected = params.get('case') ?? ''
  const setSelected = (id: string) => setParams(id ? { case: id } : {})
  return <><PageHeading title="Find an Advocate" description="Choose a case to prepare a connection request or manage access." />
    <CitizenSurface title="Connect an advocate" className="form-stack"><label>Choose a case<select value={selected} onChange={event => setSelected(event.target.value)}>
      <option value="">Select a case</option>{cases.data?.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
    </select></label>
      {!cases.data && <ResourceState error={cases.error} retry={cases.retry} label="cases" />}
      <p>Need help finding an adviser? <Link className="text-link" to="/citizen/legal-aid">Open Legal Aid <ArrowRight size={15} /></Link></p>
    </CitizenSurface>
    <AdvocateDiscovery key={selected} caseId={selected} onSent={reloadConnections} />
    {selected && cases.data?.some(item => item.id === selected) && <details className="panel detail-panel" open={params.has('manage') || undefined}><summary>Private invitations and sharing settings</summary>
      <SharePanel key={selected} caseId={selected} onChanged={reloadConnections} /></details>}
    <CitizenSurface title="Your requests and connections">
      {!connections ? <ResourceState error={connectionError} retry={reloadConnections} label="connections" /> : connections.length ?
        <ul className="cit-compact-list cit-connections">{connections.map(item => <li className="cit-compact-row" key={item.id}>
          <span className="cit-icon"><Users size={18} /></span><div><strong>{item.advocate_name || item.email}</strong><p>{item.case_title}</p></div>
          <CitizenStatus tone={item.status === 'accepted' ? 'good' : 'neutral'}>{item.status}</CitizenStatus>
          <button type="button" className="button button-outline button-small" onClick={() => setParams({ case: item.case_id, manage: '1' })}>Manage</button>
        </li>)}</ul> : <p className="muted">No requests or active connections.</p>}
    </CitizenSurface></>
}

export function useOverview(caseId: string) {
  return useResource(useCallback((signal: AbortSignal) => caseId ?
    request<Overview>('/cases/' + caseId + '/preparation', 'GET', undefined, signal) : Promise.resolve(null), [caseId]))
}

function Findings({ items, id }: { items: Finding[]; id: string }) {
  return <dl className="cit-facts">{items.map((item, index) =>
    <div key={item.label + index}><dt>{item.label}</dt><dd><strong>{item.value}</strong>
      <CitizenStatus tone={item.state === 'document_record' ? 'good' : item.state === 'disputed' ? 'attention' : 'neutral'}>
        {factLabels[item.state]}</CitizenStatus>
      {item.source && <CitizenSources caseId={id} items={[item.source]} label={item.source.title || 'View source'} />}</dd></div>
  )}</dl>
}

export function CitizenOverview({ caseId, result, hasReportedAccount }: {
  caseId: string; result: ReturnType<typeof useOverview>; hasReportedAccount: boolean
}) {
  const immediate = useNext(caseId)
  const evidence = useResource(useCallback((signal: AbortSignal) =>
    request<EvidenceSummary>('/cases/' + caseId + '/investigation', 'GET', undefined, signal), [caseId]))
  const view = useCitizenView()
  const [, setParams] = useSearchParams()
  const [consent, setConsent] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const record = result.data
  if (!record) return <ResourceState label="case overview" error={result.error} retry={result.retry} />
  const next = immediate.data
  const timeline = evidence.data?.timeline.filter(item => item.date) ?? []
  const purchase = timeline.find(item => item.title === 'Purchase' && item.status !== 'disputed')
  const facts = [...record.facts]
  if (purchase && !facts.some(item => item.label === 'Purchase date')) {
    facts.splice(1, 0, { label: 'Purchase date', value: purchase.date, state: purchase.status === 'document-supported' ? 'document_record' : 'reported', source: purchase.sources.find(item => item.document_id) ?? purchase.sources[0] })
  }
  const docs = record.supporting_documents
  const gaps = evidence.data?.gaps ?? []
  async function assist() {
    setBusy(true); setError('')
    try { result.setData(await askGemini(caseId)) }
    catch (problem) { setError(readableError(problem)) }
    finally { setBusy(false) }
  }

  return <div className="cit-overview">
    <div className="cit-overview-view"><ViewSwitch {...view} /></div>
    <CitizenNext title={next?.title ?? record.next_action.title} detail={next?.reason ?? record.next_action.detail}
      to={next ? nextPath(caseId, next.action) : actionPath(caseId, record.next_action)}
      label={next?.action.label ?? 'Open next step'} urgent={next?.priority === 'urgent'} />
    <div className="cit-overview-grid">
      <CitizenSurface title="Your situation" className="cit-situation"><p>{record.summary}</p>
        {record.outcome && <div className="cit-preferred"><strong>Your preferred outcome</strong><p>{record.outcome}</p></div>}
        <p className="muted">{record.notice}</p>
        {hasReportedAccount && record.subtype && <ClassificationExplanation caseId={caseId} displayed={record.subtype} />}
      </CitizenSurface>
      <CitizenSurface title="What supports your case" className="cit-support">
        {docs.length ? <ul className="cit-support-list">{docs.slice(0, view.detailed ? docs.length : 3).map(item => <li key={item.id}>
          <FileCheck2 size={18} aria-hidden="true" /><Link className="text-link" to={citizenCase(caseId) + '/documents?' +
            new URLSearchParams({ document: item.document_id ?? '', ...(item.passage_id ? { passage: item.passage_id } : {}) })}>{item.title}</Link></li>)}</ul> :
          <p className="muted">Add records to connect them to the facts you reported.</p>}
        <RecordsReady count={record.records_available} total={record.records_required} />
        <Link className="text-link" to={citizenCase(caseId) + '/documents'}>Open Documents <ArrowRight size={15} /></Link>
      </CitizenSurface>
      <CitizenSurface title="Key case facts">
        {facts.length ? <Findings id={caseId} items={facts} /> : <p>No key facts are available yet.</p>}
      </CitizenSurface>
      <CitizenSurface title="What needs attention">
        {evidence.error && <ResourceState error={evidence.error} retry={evidence.retry} label="evidence" />}
        {gaps.length ? <ul className="cit-gap-list">{gaps.slice(0, view.detailed ? gaps.length : 3).map((row, index) =>
          <li key={row.title + index}><strong>{row.title}</strong><p>{row.action}</p>{view.detailed && <CitizenSources caseId={caseId} items={row.sources} />}</li>)}</ul> :
          <ul className="cit-gap-list">{record.issues.slice(0, view.detailed ? undefined : 3).map(item => <li key={item}>{item}</li>)}</ul>}
        <Link className="text-link" to={citizenCase(caseId) + '/evidence#evidence-gaps'}>Review evidence gaps <ArrowRight size={15} /></Link>
      </CitizenSurface>
      <CitizenSurface title="Case timeline" className="cit-overview-timeline" aside={<Link className="text-link" to={citizenCase(caseId) + '/evidence#case-timeline'}>Full timeline <ArrowRight size={15} /></Link>}>
        {timeline.length ? <ol className="cit-timeline">{timeline.slice(0, view.detailed ? timeline.length : 5).map((item, index) => <li key={item.title + index}>
          <time>{item.date}</time><div><strong>{item.title}</strong>{item.status === 'disputed' && <CitizenStatus tone="attention">Disputed date</CitizenStatus>}
            <CitizenSources caseId={caseId} items={item.sources} /></div></li>)}</ol> :
          <Findings id={caseId} items={record.events.filter(item => item.state !== 'unknown')} />}
      </CitizenSurface>
    </div>
    {view.detailed && <CitizenSurface title="Case details" className="cit-more-details">
      {record.parties.length > 0 && <Findings id={caseId} items={record.parties} />}
      <details className="cit-source"><summary>Local analysis and optional fictional Gemini review</summary>
        {record.highlights.length > 0 && <CitizenSources caseId={caseId} items={record.highlights} label="Gemini-selected excerpts" />}
        {error && <Feedback error>{error}</Feedback>}
        <label className="check-row"><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} />
          All case text and interview answers are fictional. Allow Gemini to prioritize reported details.</label>
        <button className="button button-outline" disabled={!consent || busy} onClick={() => void assist()}>
          {busy ? 'Reviewing fictional details…' : 'Review fictional details with Gemini'}</button>
      </details>
      <button type="button" className="text-link" onClick={() => setParams(previous => {
        const next = new URLSearchParams(previous); next.delete('detail'); return next
      }, { replace: true })}>Return to Simple view</button>
    </CitizenSurface>}
  </div>
}
