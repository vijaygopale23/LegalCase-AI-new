import { useCallback, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, readableError } from '../api'
import { useResource } from '../resources'
import { ActionDialog, PageHeading, ResourceState, formatDate } from '../ui'
import { ActionFeedback, useAction } from '../workbench/common'
import { inquiry } from './inquiry-api'
import { research } from './studio-api'
import type { Conversation, Mode, SavedFinding, Turn } from './studio-api'
import { ResearchSources, TextBlocks } from './studio-content'
import './studio.css'

const small = 'button button-outline button-small'
const requestId = () => crypto.randomUUID()
type Ask = { request_id: string; question: string; mode: Mode; case_id: string | null }

function Response({ turn }: { turn: Turn }) {
  const { response } = turn
  const sources = new Map(response.sources.map(item => [item.id, item]))
  return <article className="studio-answer">
    <p className="muted">{response.method}</p>
    {response.sections.map(section => <section key={section.id}>
      <h3>{section.heading}</h3><TextBlocks text={section.text} />
      <ResearchSources sources={section.sources.flatMap(id => sources.get(id) ?? [])} caseId={turn.case_id ?? undefined} />
    </section>)}
    {response.judgments.map(item => <section key={item.citation}>
      <h3>{item.title}</h3><p className="muted">{item.court} · {item.citation} · {item.date}</p>
      <dl className="studio-judgment">{([
        ['Material facts', item.facts], ['Question', item.legal_issue], ['Legal principle for review', item.principle],
        ['Reasoning', item.reasoning], ['Final outcome', item.decision], ['Similarity', item.similarity],
        ['Material distinction', item.difference], ['Potential relevance', item.relevance],
      ]).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      <p className="muted">{item.limitations}</p>
      {item.details?.length ? <details className="professional-source"><summary>Bench, submissions and legislation in the original judgment</summary>
        {item.details.map(part => <div key={part.source_id}><p><strong>{part.group} · {part.label}</strong></p><p>{part.text}</p>
          <ResearchSources sources={[part.source_id].flatMap(id => sources.get(id) ?? [])} /></div>)}
      </details> : null}
      <ResearchSources sources={item.sources.flatMap(source => sources.get(source.id) ?? [])} />
    </section>)}
    <p className="muted">{response.limitations}</p>
  </article>
}

function SavePanel({ turn, cases, close }: { turn: Turn; cases: { id: string; title: string }[]; close: () => void }) {
  const [caseId, setCaseId] = useState(turn.case_id ?? cases[0]?.id ?? '')
  const [choice, setChoice] = useState(turn.response.sections[0]?.id ?? '')
  const [saved, setSaved] = useState(false)
  const load = useCallback((signal: AbortSignal) => caseId ? inquiry.read(caseId, signal) : Promise.resolve(undefined), [caseId])
  const { data } = useResource(load)
  const action = useAction()
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    void action.run(async () => {
      await research.save(caseId, { turn_id: turn.id, selection: choice, issue: form.get('issue') ?? '', comments: form.get('comments') })
      setSaved(true)
    }, 'Finding saved for professional review.')
  }
  return <section className="studio-save"><h3>Save finding to a case</h3><ActionFeedback action={action} />
    {saved ? <Link className="text-link" to={'/advocate/cases/' + caseId + '/investigation#saved-research'}>Open saved research</Link> :
      <form className="form-stack" onSubmit={submit}>
        <label>Case<select value={caseId} required disabled={Boolean(turn.case_id)} onChange={event => setCaseId(event.target.value)}>
          <option value="">Choose a case</option>{cases.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
        <label>Finding<select required value={choice} onChange={event => setChoice(event.target.value)}>
          {turn.response.sections.map(item => <option key={item.id} value={item.id}>{item.heading}</option>)}</select></label>
        <p>{turn.response.sections.find(item => item.id === choice)?.text}</p>
        <label>Related issue<select key={caseId} name="issue"><option value="">No issue selected</option>
          {data?.issues.map(item => <option key={item.id} value={item.id}>{item.question.slice(0, 120)}</option>)}</select></label>
        <label>Advocate comments<textarea name="comments" maxLength={3000} rows={2} /></label>
        <button className={small} disabled={!caseId || !choice || action.busy}>Save selected finding</button>
      </form>}
    <button className="text-link" onClick={close}>Close selection</button>
  </section>
}

function Chat({ initialCase, id, onSelect, onChange }: {
  initialCase: string; id: string; onSelect: (id: string) => void; onChange: (conversation?: Conversation) => void
}) {
  const navigate = useNavigate()
  const cases = useResource(api.cases)
  const load = useCallback((signal: AbortSignal) => id ? research.detail(id, signal) : Promise.resolve(undefined), [id])
  const detail = useResource(load)
  const action = useAction()
  const [chosenMode, setMode] = useState<Mode>()
  const [chosenCase, setCaseId] = useState<string>()
  const [question, setQuestion] = useState('')
  const [pending, setPending] = useState<Ask>()
  const [failure, setFailure] = useState('')
  const [selection, setSelection] = useState('')
  const [rename, setRename] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const target = useRef(id)
  const running = useRef<AbortController | null>(null)
  const known = detail.data?.id === id ? detail.data : undefined
  const latest = known?.turns.at(-1)
  const mode = chosenMode ?? latest?.mode ?? (initialCase ? 'case' : 'general')
  const caseId = chosenCase ?? latest?.case_id ?? initialCase

  async function ask(payload: Ask) {
    setFailure('')
    setPending(payload)
    const controller = new AbortController()
    running.current = controller
    try {
      if (!target.current) {
        const item = await research.create()
        target.current = item.id
        onChange(item)
      }
      const conversationId = target.current
      await research.send(conversationId, payload, controller.signal)
      const updated = await research.detail(conversationId, controller.signal)
      detail.setData(updated)
      setQuestion('')
      if (!id) onSelect(conversationId)
      onChange(updated)
      setPending(undefined)
    } catch (error) {
      if (!controller.signal.aborted) setFailure(readableError(error))
    } finally {
      if (running.current === controller) running.current = null
    }
  }

  function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const normalized = question.trim()
    if (normalized.length < 4 || running.current) return
    void ask({ request_id: requestId(), question: normalized, mode, case_id: mode === 'general' ? null : caseId || null })
  }

  return <section className="studio-chat panel detail-panel">
    <div className="workspace-title"><h2>{known?.title ?? 'New research'}</h2>
      {known && <div className="phase-actions"><button className={small} onClick={() => setRename(!rename)}>Rename</button>
        <button className={small} onClick={() => setDeleting(true)}>Delete</button></div>}</div>
    <ActionFeedback action={action} />
    {known && rename && <form className="form-stack" onSubmit={event => {
      event.preventDefault()
      const value = String(new FormData(event.currentTarget).get('title'))
      void action.run(async () => {
        const next = await research.rename(id, value); detail.setData({ ...known, ...next }); onChange(next); setRename(false)
      }, 'Conversation renamed.')
    }}>
      <label>Conversation title<input name="title" maxLength={120} defaultValue={known.title} required /></label><button className={small}>Save title</button>
    </form>}
    {id && !known && <ResourceState label="research conversation" error={detail.error} retry={detail.retry} />}
    {!id && !pending && <p className="muted">Ask about Indian law, begin with an authorized case, or search for a judgment.</p>}
    <div className="studio-turns">
      {known?.turns.map(turn => <section key={turn.id} className="studio-turn">
        <p className="studio-question">{turn.question}</p>
        <Response turn={turn} />
        <div className="phase-actions">
          <button className={small} onClick={() => void action.run(async () => {
            const answer = turn.response.sections.map(item => item.heading + '\n' + item.text)
              .concat(turn.response.judgments.map(item => item.title + '\n' + item.reasoning + '\n' + item.decision))
              .concat(turn.response.sources.map(item => item.title + ' ' + item.link), turn.response.limitations)
            await navigator.clipboard.writeText(answer.join('\n\n'))
          }, 'Response copied.')}>Copy response</button>
          {turn.response.sections.length > 0 && (cases.data?.length ?? 0) > 0 &&
            <button className={small} onClick={() => setSelection(turn.id)}>Save finding to case</button>}
          <button className={small} disabled={action.busy} onClick={() => void action.run(async () => {
            const memo = await research.memo({ request_id: requestId(), turn_id: turn.id })
            navigate('/advocate/drafting?' + new URLSearchParams({ draft: memo.id }))
          })}>Export research report</button>
          <button className={small} disabled={Boolean(pending && !failure)} onClick={() => void ask({
            question: turn.question, mode: turn.mode, case_id: turn.case_id, request_id: requestId(),
          })}>Research again</button>
        </div>
        {selection === turn.id && <SavePanel turn={turn} cases={cases.data ?? []} close={() => setSelection('')} />}
      </section>)}
    </div>
    {pending && <section className="studio-turn" aria-live="polite"><p className="studio-question">{pending.question}</p>
      {failure ? <><p role="alert">{failure}</p><button className={small} onClick={() => void ask(pending)}>Retry response</button></> :
        <><p>Searching registered sources…</p><button className={small} onClick={() => {
          running.current?.abort(); running.current = null; setFailure('Stopped waiting. Retry to retrieve the response if the server completed it.')
        }}>Stop waiting</button></>}</section>}
    <form className="form-stack studio-composer" onSubmit={send}>
      <div className="form-columns">
        <label>Research mode<select value={mode} onChange={event => setMode(event.target.value as Mode)}>
          <option value="general">General research</option><option value="case">Case-specific research</option><option value="judgment">Judgment research</option>
        </select></label>
        {mode !== 'general' && <label>Case<select value={caseId} required={mode === 'case'} onChange={event => setCaseId(event.target.value)}>
          <option value="">{mode === 'case' ? 'Choose an authorized case' : 'Search public judgments'}</option>
          {cases.data?.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>}
      </div>
      <label>Your question<textarea rows={3} required minLength={4} maxLength={3500} value={question}
        placeholder="Ask about a provision, judgment, or legal issue." onChange={event => setQuestion(event.target.value)} /></label>
      <button className="button button-primary w-fit" disabled={Boolean(pending && !failure)}>Send</button>
    </form>
    <ActionDialog title="Delete this research conversation?" open={deleting} danger confirmLabel="Delete conversation"
      busy={action.busy} error={action.error} onClose={() => setDeleting(false)} onConfirm={() => void action.run(async () => {
        await research.remove(id); onSelect(''); onChange()
      })}>Case findings and memoranda that you saved separately remain available under their case and draft permissions.</ActionDialog>
  </section>
}

export function AdvocateResearch() {
  const [params, setParams] = useSearchParams()
  const [query, setQuery] = useState('')
  const load = useCallback((signal: AbortSignal) => research.list(query, signal), [query])
  const history = useResource(load)
  const caseId = params.get('case') ?? ''
  const selected = params.get('conversation') ?? ''
  function select(id: string) {
    setParams(id ? { conversation: id, ...(caseId ? { case: caseId } : {}) } : caseId ? { case: caseId } : {})
  }
  return <>
    <PageHeading title="Legal Research" />
    <div className="studio-chat-layout">
      <aside className="panel detail-panel studio-history" aria-label="Research history">
        <button className={small} onClick={() => { select(''); if (!selected) setParams(caseId ? { case: caseId, new: requestId() } : { new: requestId() }) }}>New Research</button>
        <label>Search history<input type="search" value={query} onChange={event => setQuery(event.target.value)} /></label>
        {!history.data && <ResourceState label="research history" error={history.error} retry={history.retry} />}
        {history.data?.length === 0 && <p className="muted">{query ? 'No matching conversations.' : 'No saved research yet.'}</p>}
        {history.data?.map(item => <button type="button" key={item.id} className="text-link studio-history-entry"
          aria-current={item.id === selected ? 'page' : undefined} onClick={() => select(item.id)}>{item.title}</button>)}
      </aside>
      <Chat key={selected || params.get('new') || 'new'} id={selected} initialCase={caseId} onSelect={select}
        onChange={item => {
          if (item && !query) history.setData(old => [item, ...(old ?? []).filter(row => row.id !== item.id)])
          else history.retry()
        }} />
    </div>
  </>
}

function FindingReview({ item, caseId, onUpdate }: { item: SavedFinding; caseId: string; onUpdate: (finding: SavedFinding) => void }) {
  const action = useAction()
  const review = item.reviews[0]
  return <li>
    <strong>{item.heading}</strong><p>{item.question} · {formatDate(item.research_date)}</p>
    {item.issue && <Link className="text-link" to={'#issue-' + item.issue_id}>{item.issue}</Link>}
    <TextBlocks text={item.text} /><ResearchSources sources={item.sources} caseId={caseId} />
    {item.comments && <p>{item.comments}</p>}
    {review && <p>{review.reviewer} · {review.state} · {review.reasoning}</p>}
    <p className="muted">{item.reconsider ? 'The case has changed since this finding was saved. Reconsider the recorded assessment.' :
      review ? 'Professional assessment recorded.' : 'Professional review pending.'}</p>
    {item.case_changed && !item.reconsider && <p className="muted">The assessment was recorded against the current investigation. The original research remains available above.</p>}
    <ActionFeedback action={action} />
    <details><summary>Record professional assessment</summary><form className="form-stack" onSubmit={event => {
      event.preventDefault()
      const data = new FormData(event.currentTarget)
      void action.run(async () => onUpdate(await research.review(caseId, item.id, {
        state: data.get('state'), reasoning: data.get('reasoning'),
      })), 'Professional assessment saved.')
    }}>
      <label>Disposition<select name="state" defaultValue={review?.state ?? 'unresolved'}>
        <option value="unresolved">Unresolved</option><option value="accepted">Accept for professional use</option><option value="challenged">Challenge</option>
      </select></label>
      <label>Reasoning<textarea name="reasoning" required maxLength={2000} rows={2} defaultValue={review?.reasoning} /></label>
      <button className={small} disabled={action.busy}>Save assessment</button>
    </form></details>
  </li>
}

export function SavedResearch({ caseId }: { caseId: string }) {
  const load = useCallback((signal: AbortSignal) => research.findings(caseId, signal), [caseId])
  const { data, error, retry, setData } = useResource(load)
  return <section id="saved-research" className="panel detail-panel inquiry-section"><h2>Saved research</h2>
    <Link className={small} to={'/advocate/research?' + new URLSearchParams({ case: caseId })}>Research this case</Link>
    {!data ? <ResourceState label="saved research" error={error} retry={retry} /> : data.length ?
      <ul className="professional-list">{data.map(item => <FindingReview key={item.id} item={item} caseId={caseId}
        onUpdate={next => setData(current => current?.map(value => value.id === next.id ? next : value))} />)}</ul> :
      <p className="muted">No research findings have been saved to this case.</p>}
  </section>
}
