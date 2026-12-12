import { useCallback, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowUp, BookOpen, Copy, Plus } from 'lucide-react'
import { api, readableError } from '../api'
import { AnswerExplanation } from '../components/explainability'
import { copyAnswer, Coverage, HistoryToggle, jumpToQuestion, SourcePanel, submitOnEnter, useLatestTurn } from '../conversation-ui'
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
const startingQuestions = ['Which Consumer Commission can hear a complaint?', 'What does Section 39(1)(c) provide under the Consumer Protection Act, 2019?',
  'Explain the holding and limits of Maruti Udyog v. Gabgotra.', 'How should a disputed deposit deduction be assessed under a Maharashtra rental agreement?']
type Ask = { request_id: string; question: string; mode: Mode; case_id: string | null }

function Response({ turn }: { turn: Turn }) {
  const { response } = turn
  const sources = new Map(response.sources.map(item => [item.id, item]))
  return <article className="studio-answer chat-answer">
    <p className="chat-answer-meta"><BookOpen size={16} aria-hidden="true" />{response.method}</p>
    {response.sections.map(section => <section key={section.id}>
      <h3>{section.heading}</h3><TextBlocks text={section.text} />
      <SourcePanel sources={section.sources.flatMap(id => sources.get(id) ?? [])} caseId={turn.case_id ?? undefined} label="Supporting sources" />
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
      <SourcePanel sources={item.sources.flatMap(source => sources.get(source.id) ?? [])} label="Judgment sources" />
    </section>)}
    <Coverage items={response.components} />
    <p className="chat-privacy">{response.limitations}</p>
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
  const [visibleCount, setVisibleCount] = useState(10)
  const target = useRef(id)
  const running = useRef<AbortController | null>(null)
  const known = detail.data?.id === id ? detail.data : undefined
  const latest = known?.turns.at(-1)
  const transcript = useLatestTurn(latest?.id)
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

  return <section className="studio-chat chat-stage">
    <div className="chat-header">{known && <h2>{known.title}</h2>}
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
    {!id && !pending && <div className="chat-landing"><h2>Research a legal question</h2><p>Look up Indian statutes and judgments, or select an authorized case to examine its evidence.</p>
      <div className="chat-suggestions">{startingQuestions.map(text => <button type="button" key={text} onClick={() => jumpToQuestion('research-prompt', setQuestion, text)}>{text}</button>)}</div>
    </div>}
    <div className="studio-turns chat-transcript" ref={transcript}>
      {known && known.turns.length > visibleCount && <button className="chat-tool" type="button" onClick={() => setVisibleCount(count => count + 15)}>Show earlier messages</button>}
      {known?.turns.slice(-visibleCount).map(turn => <section key={turn.id} className="studio-turn chat-turn">
        <p className="studio-question chat-question">{turn.question}</p>
        <Response turn={turn} />
        <div className="chat-actions">
          <AnswerExplanation question={turn.question} method={turn.response.method} sources={turn.response.sources}
            caseId={turn.case_id ?? undefined} limitations={turn.response.limitations}
            context={turn.case_id ? 'This response was prepared in an authorized case context. Recorded case passages appear with the other sources.' : undefined} />
          <button className="chat-tool" onClick={() => void action.run(async () => {
            const answer = turn.response.sections.map(item => item.heading + '\n' + item.text)
              .concat(turn.response.judgments.map(item => item.title + '\n' + item.reasoning + '\n' + item.decision))
              .concat(turn.response.sources.map(item => item.title + ' ' + item.link), turn.response.limitations)
            await copyAnswer(answer.join('\n\n'))
          }, 'Response copied.')}><Copy size={16} aria-hidden="true" /> Copy response</button>
          {turn.response.sections.length > 0 && (cases.data?.length ?? 0) > 0 &&
            <button className={small} onClick={() => setSelection(turn.id)}>Save finding to case</button>}
          <button className={small} disabled={action.busy} onClick={() => void action.run(async () => {
            const memo = await research.memo({ request_id: requestId(), turn_id: turn.id })
            navigate('/advocate/drafting?' + new URLSearchParams({ draft: memo.id }))
          })}>Export research report</button>
          {turn.response.handoff && <Link className="chat-tool" state={{ researchTurn: turn.id, instruction: turn.question }} to={'/advocate/drafting?' + new URLSearchParams({ kind: turn.response.handoff,
            ...(turn.case_id ? { case: turn.case_id } : {}) })}>Open drafting handoff</Link>}
          <button className={small} disabled={Boolean(pending && !failure)} onClick={() => void ask({
            question: turn.question, mode: turn.mode, case_id: turn.case_id, request_id: requestId(),
          })}>Research again</button>
        </div>
        {selection === turn.id && <SavePanel turn={turn} cases={cases.data ?? []} close={() => setSelection('')} />}
      </section>)}
    </div>
    {pending && <section className="studio-turn chat-turn"><p className="studio-question chat-question">{pending.question}</p>
      {failure ? <><p role="alert">{failure}</p><button className={small} onClick={() => void ask(pending)}>Retry response</button></> :
        <><p role="status">Checking case scope and registered sources…</p><button className={small} onClick={() => {
          running.current?.abort(); running.current = null; setFailure('Stopped waiting. Retry to retrieve the response if the server completed it.')
        }}>Stop waiting</button></>}</section>}
    <form className="form-stack studio-composer chat-composer" onSubmit={send}>
      <div className="form-columns">
        <label>Research mode<select value={mode} onChange={event => setMode(event.target.value as Mode)}>
          <option value="general">General research</option><option value="case">Case-specific research</option><option value="judgment">Judgment research</option>
        </select></label>
        {mode !== 'general' && <label>Case<select value={caseId} required={mode === 'case'} onChange={event => setCaseId(event.target.value)}>
          <option value="">{mode === 'case' ? 'Choose an authorized case' : 'Search public judgments'}</option>
          {cases.data?.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>}
      </div>
      <label className="sr-only" htmlFor="research-prompt">Your question</label><textarea id="research-prompt" rows={3} required minLength={4} maxLength={3500} value={question}
        placeholder="Ask about a provision, judgment, or legal issue." onKeyDown={submitOnEnter} onChange={event => setQuestion(event.target.value)} />
      <div className="chat-composer-footer"><span className="chat-privacy">Private research</span><button className="button button-primary w-fit" disabled={Boolean(pending && !failure)}><ArrowUp size={16} aria-hidden="true" /> Send</button></div>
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
  const [historyOpen, setHistoryOpen] = useState(false)
  const load = useCallback((signal: AbortSignal) => research.list(query, signal), [query])
  const history = useResource(load)
  const caseId = params.get('case') ?? ''
  const selected = params.get('conversation') ?? ''
  function select(id: string) {
    setParams(id ? { conversation: id, ...(caseId ? { case: caseId } : {}) } : caseId ? { case: caseId } : {})
  }
  return <>
    <PageHeading title="Legal Research" />
    <div className="studio-chat-layout chat-shell chat-professional">
      <HistoryToggle open={historyOpen} controls="research-history" onClick={() => setHistoryOpen(open => !open)} />
      <aside id="research-history" className={'studio-history chat-sidebar' + (historyOpen ? ' chat-sidebar-open' : '')} aria-label="Research history">
        <button className="chat-tool" onClick={() => { setHistoryOpen(false); select(''); if (!selected) setParams(caseId ? { case: caseId, new: requestId() } : { new: requestId() }) }}><Plus size={17} aria-hidden="true" /> New Research</button>
        <label>Search history<input type="search" value={query} onChange={event => setQuery(event.target.value)} /></label>
        {!history.data && <ResourceState label="research history" error={history.error} retry={history.retry} />}
        {history.data?.length === 0 && <p className="muted">{query ? 'No matching conversations.' : 'No saved research yet.'}</p>}
        {history.data?.map(item => <button type="button" key={item.id} className="chat-history-entry"
          aria-current={item.id === selected ? 'page' : undefined} onClick={() => { select(item.id); setHistoryOpen(false) }}>{item.title}</button>)}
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
