import { ArrowRight, ArrowUpRight, FileText } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api, readableError } from '../api'
import { useResource } from '../resources'
import { Feedback, PageHeading, ResourceState } from '../ui'
import { phase2 } from './api'
import type { Citation, EvidenceItem, EvidenceStatus, Point, Report, Workspace } from './api'
import { emergencyUrl } from './legal-aid'

const scopeLabels: Record<Workspace['scope'], string> = {
  maharashtra_rental: 'Maharashtra rental deposit', clarify: 'More information needed',
  unsupported: 'Outside current coverage', urgent: 'Urgent help',
}
const factLabels = { party: 'Party', location: 'Location', date: 'Date', amount: 'Amount', claim: 'Claim', legal_issue: 'Issue', event: 'Event' }
const statusLabels: Record<EvidenceStatus, string> = { available: 'Available', missing: 'Missing', disputed: 'Disputed', unreviewed: 'Unreviewed' }
const modes: Record<Report['mode'], string> = {
  hybrid: 'BM25 + FAISS', hybrid_numpy: 'BM25 + local semantic search', keyword: 'BM25', unavailable: 'Sources unavailable',
}

function Reference({ item }: { item: Citation }) {
  return <li className="phase-citation">
    <a className="text-link" href={item.pdf_url + '#page=' + item.page} target="_blank" rel="noreferrer">
      {item.act}, section {item.section}, PDF page {item.page} <ArrowUpRight size={15} aria-hidden="true" />
    </a>
    <blockquote>{item.quote}</blockquote>
    <small className="muted">{item.jurisdiction} · {item.version}</small>
  </li>
}

function Points({ items, numbered = false }: { items: Point[]; numbered?: boolean }) {
  const List = numbered ? 'ol' : 'ul'
  return <List className={'phase-findings' + (numbered ? ' phase-ordered' : '')}>{items.map((item, index) =>
    <li key={item.title + '-' + index}>
      <strong>{item.title}</strong><p>{item.text}</p>
      {item.citations.length > 0 && <ul>{item.citations.map((reference, position) =>
        <Reference key={reference.passage_id + '-' + position} item={reference} />)}</ul>}
    </li>,
  )}</List>
}

function Analysis({ result }: { result: Report }) {
  return <div className="phase-result">
    <p className="muted">{modes[result.mode]}{result.model ? ' · ' + result.model : ''}</p>
    <p>{result.message}</p>
    {result.explanation.length > 0 && <Points items={result.explanation} />}
    {result.sources.length > 0 && <details className="phase-details" open={result.explanation.length === 0}>
      <summary>Official source passages</summary>
      <ul>{result.sources.map((source) => <Reference key={source.passage_id} item={source} />)}</ul>
    </details>}
  </div>
}

function EvidenceCard({ item, caseId, busy, save }: { item: EvidenceItem; caseId: string; busy: boolean; save: (status: EvidenceStatus, note: string) => void }) {
  function review(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    save(data.get('status') as EvidenceStatus, String(data.get('note')))
  }

  return <li>
    <div className="phase-evidence-heading"><strong>{item.title}</strong><span className={'status-badge evidence-' + item.status}>{statusLabels[item.status]}</span></div>
    <p>{item.detail}</p>
    {item.references.length > 0 && <ul className="phase-references" aria-label="Evidence sources">{item.references.map((source) => <li key={source.id}>
      {source.source_type === 'document' ? <Link className="text-link" to={'/citizen/cases/' + caseId + '/documents?document=' + source.id}><FileText size={15} aria-hidden="true" />{source.label}</Link> :
        <Link className="text-link" to={'/citizen/cases/' + caseId + '/interview#' + source.id}>{source.label}</Link>}
    </li>)}</ul>}
    {item.reviewed && <p className="muted">Owner review{item.note ? ' · ' + item.note : ''}</p>}
    <details className="phase-details">
      <summary>Review evidence status</summary>
      <form className="form-stack phase-review" onSubmit={review}>
        <div className="form-columns">
          <label>Evidence status<select name="status" defaultValue={item.status}>{Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
          <label>Review note<input name="note" maxLength={1000} defaultValue={item.note} placeholder="Optional" /></label>
        </div>
        <button className="button button-outline button-small w-fit" type="submit" disabled={busy}>Save review</button>
      </form>
    </details>
  </li>
}

export function IntelligenceWorkspace({ caseId, section }: { caseId: string; section: 'interview' | 'evidence' | 'roadmap' }) {
  const load = useCallback((signal: AbortSignal) => phase2.workspace(caseId, signal), [caseId])
  const { data, error, retry, setData } = useResource(load)
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const [consent, setConsent] = useState(false)
  const [report, setReport] = useState<Report>()
  const { hash } = useLocation()
  useEffect(() => {
    if (data && hash) document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [data, hash])
  if (!data) return <ResourceState error={error} retry={retry} label="case information" />
  const next = data.next_question
  const activeReport = report ?? data.report
  const supported = data.scope === 'maharashtra_rental'

  async function perform(action: () => Promise<void>) {
    setBusy(true)
    setProblem('')
    try { await action() }
    catch (failure) { setProblem(readableError(failure)) }
    finally { setBusy(false) }
  }

  function submit(event: FormEvent<HTMLFormElement>, key: string) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    void perform(async () => {
      setData(await phase2.answer(caseId, key, String(form.get('answer'))))
      setReport(undefined)
      setConsent(false)
    })
  }

  function analyze() {
    void perform(async () => {
      const result = await phase2.analyze(caseId, consent)
      setReport(result)
      if (result.model) setData(await phase2.workspace(caseId))
    })
  }

  return <div className="phase-stack">
    {problem && <Feedback error>{problem}</Feedback>}
    {section === 'evidence' && <section className="panel detail-panel"><h2>Evidence checklist</h2>
      <p className="muted">Track what is available, missing, disputed or awaiting review. Owner reviews record your assessment.</p>
      <ul className="phase-findings">{data.evidence.map((item) => <EvidenceCard key={item.key + item.status + item.note} item={item} caseId={caseId} busy={busy}
        save={(status, note) => { void perform(async () => setData(await phase2.review(caseId, item.key, status, note))) }} />)}</ul>
    </section>}
    {section === 'roadmap' && <section className="panel detail-panel"><h2>Action roadmap</h2>
      <p className="muted">Preparation steps update with your evidence. Suggested legal steps with citations appear after analysis.</p>
      <Points items={data.roadmap} numbered />
      <Link className="text-link" to={'/citizen/cases/' + caseId + '/interview'}>Open the legal interview <ArrowRight size={16} aria-hidden="true" /></Link>
    </section>}
    {section === 'interview' && <>
      <section className="panel detail-panel">
        <div className="phase-evidence-heading"><h2>Legal interview</h2><span className="status-badge status-muted">{scopeLabels[data.scope]}</span></div>
        <p>{data.guidance}</p>
        {(data.scope === 'unsupported' || data.scope === 'urgent') && <div className="phase-actions">
          <Link to="/citizen/legal-aid" className="text-link">Find legal help <ArrowRight size={16} aria-hidden="true" /></Link>
          {data.scope === 'urgent' && <a href={emergencyUrl} className="text-link" target="_blank" rel="noreferrer">Emergency information <ArrowUpRight size={15} aria-hidden="true" /></a>}
        </div>}
        {data.description && <div id="intake" className="phase-message"><strong>Initial account</strong><p className="description-text">{data.description}</p></div>}
        {data.interview.length > 0 && <ul className="phase-findings">{data.interview.map((turn) =>
          <li id={turn.answer_id} key={turn.answer_id}><strong>{turn.text}</strong><p className="description-text">{turn.answer}</p></li>,
        )}</ul>}
        {next && <form key={next.key} className="form-stack phase-upload" onSubmit={(event) => submit(event, next.key)}>
          <label>{next.text}<textarea name="answer" rows={3} required maxLength={2200} placeholder="If you are unsure, say so." /></label>
          <button className="button button-primary w-fit" type="submit" disabled={busy}>Save answer <ArrowRight size={16} aria-hidden="true" /></button>
        </form>}
        {!next && supported && <p className="muted phase-message">The guided interview has no further questions for this account.</p>}
        {data.facts.length > 0 && <details className="phase-details"><summary>Structured case facts</summary>
          <ul className="phase-findings">{data.facts.map((fact, index) => <li key={fact.source_id + '-' + index}>
            <strong>{factLabels[fact.kind]} · {fact.review_status}</strong><p>{fact.value}</p>
            <blockquote>{fact.quote}</blockquote><a className="text-link" href={'#' + fact.source_id}>View recorded source</a>
          </li>)}</ul>
        </details>}
      </section>
      {supported && <section className="panel detail-panel">
        <h2>Legal explanation</h2>
        <p className="muted">Educational use only. A qualified advocate can assess the facts, agreement and applicable law.</p>
        {data.report_stale && !report && <Feedback>The interview changed. Refresh the explanation to use the updated details.</Feedback>}
        <div className="phase-actions">
          <label className="phase-check"><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} /> My case description and every answer are fictional and may be shared with Gemini.</label>
          <button className="button button-primary" type="button" disabled={busy} onClick={analyze}>{consent ? 'Generate legal explanation' : 'Show official sources'}</button>
          {busy && <span role="status" className="muted">Working…</span>}
        </div>
        {activeReport && <Analysis result={activeReport} />}
      </section>}
    </>}
  </div>
}

export function AssistantPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const request = useRef<{ description: string; id: string } | undefined>(undefined)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const cases = useResource(api.cases)
  const draft = (location.state as { description?: string } | null)?.description
  const [selected, setSelected] = useState('')
  const owned = cases.data?.filter((item) => item.can_edit) ?? []
  const caseId = selected || owned[0]?.id

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const description = String(new FormData(event.currentTarget).get('description')).trim()
    if (request.current?.description !== description) request.current = { description, id: crypto.randomUUID() }
    setBusy(true)
    setError('')
    try {
      const value = await phase2.start(description, request.current.id)
      navigate('/citizen/cases/' + value.case_id + '/interview')
    } catch (problem) { setError(readableError(problem)) }
    finally { setBusy(false) }
  }

  return <>
    <PageHeading title="AI Legal Assistant" description="Start or continue a guided interview for a Maharashtra rental deposit dispute." />
    <div className="phase-stack">
      <section className="panel detail-panel"><h2>Start a guided interview</h2>
        <p className="muted">Use fictional details for this academic prototype. The interview is saved to your private case.</p>
        {error && <Feedback error>{error}</Feedback>}
        <form className="form-stack phase-upload" onSubmit={submit}>
          <label>Describe the matter<textarea name="description" rows={5} defaultValue={draft} minLength={12} maxLength={10000} required /></label>
          <button className="button button-primary w-fit" type="submit" disabled={busy}>{busy ? 'Starting…' : 'Create case and begin'} <ArrowRight size={16} aria-hidden="true" /></button>
        </form>
      </section>
      <section className="panel detail-panel"><h2>Continue an existing case</h2>
        {!cases.data ? <ResourceState error={cases.error} retry={cases.retry} label="cases" /> : caseId ?
          <div className="form-stack phase-upload">
            <label>Choose a case<select value={caseId} onChange={(event) => setSelected(event.target.value)}>{owned.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
            <Link className="button button-outline w-fit" to={'/citizen/cases/' + caseId + '/interview'}>Open interview <ArrowRight size={16} aria-hidden="true" /></Link>
          </div> : <p className="muted">Start a case to access its interview.</p>}
      </section>
    </div>
  </>
}
