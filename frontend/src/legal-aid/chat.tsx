import { TextBlocks } from '../professional/studio-content'
import { useCallback, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowUp, Copy, MessageSquare, Plus, Trash2 } from 'lucide-react'
import { request } from '../api'
import { AnswerExplanation } from '../components/explainability'
import { copyAnswer, Coverage, HistoryToggle, jumpToQuestion, SourcePanel, submitOnEnter, useLatestTurn } from '../conversation-ui'
import type { AnswerComponent } from '../conversation-ui'
import type { Reference } from '../professional/studio-api'
import { useResource } from '../resources'
import { ActionDialog, PageHeading, ResourceState } from '../ui'
import { ActionFeedback, useAction } from '../workbench/common'
import './style.css'

const root = '/legal-aid/conversations'
type Language = 'auto' | 'en' | 'hi' | 'mr' | 'hinglish'
const languages = { auto: 'Detect automatically', en: 'English', hi: 'Hindi', mr: 'Marathi', hinglish: 'Hinglish' }
type Conversation = { id: string; title: string; language: Language; case_id: string | null }
type Turn = { id: string; question: string; request_id: string; status: string; fictional?: boolean; response: {
  text?: string; language?: Exclude<Language, 'auto'>; mode?: string; sources?: Reference[]; priority?: string; components?: AnswerComponent[]
  context?: { facts?: { account: string; state: string }[] }; topic?: string; fallback_reason?: string
} }
type Detail = Conversation & { turns: Turn[] }
type Prompt = { request_id: string; question: string; fictional: boolean }
type Review = { request_id: string; title: string; category: string; description: string; location: string; outcome: string; missing: string[]
  summary: string; amounts: string[]; reported_dates: string[]; parties: string[]; facts: { label: string; value: string; state: string }[];
  candidates: { id: string; text: string; topic: string }[]; selected_ids: string[] }
const questions = [
  'My landlord is not returning my security deposit. What can I do?',
  'A company is refusing to honor my product warranty. What are my options?',
  'How can I prepare a consumer complaint?',
  'What documents should I preserve for a legal dispute?',
  'How can I access free legal assistance?',
]
const small = 'button button-outline button-small'

function Answer({ turn, retry, stop, busy }: { turn: Turn; retry: () => void; stop: () => void; busy: boolean }) {
  const [copy, setCopy] = useState('')
  if (turn.status === 'pending') return <div className="aid-reply"><p>Preparing a reply…</p><button className={small} onClick={stop}>Stop</button></div>
  if (turn.status !== 'complete') return <div className="aid-reply"><p>{turn.status === 'stopped' ? 'Reply stopped.' : 'The reply could not be prepared.'}</p>
    <button className={small} disabled={busy} onClick={retry}>Retry response</button></div>
  const result = turn.response
  return <article className={'aid-reply chat-answer ' + (result.priority === 'urgent' ? 'aid-urgent' : '')}>
    <p className="chat-answer-meta"><MessageSquare size={16} aria-hidden="true" />{result.mode === 'gemini-assisted' ? 'Gemini-assisted organization of verified guidance'
      : result.mode === 'local-fallback' ? 'Local guidance · Gemini unavailable' : 'Local legal guidance'}</p>
    <div lang={result.language === 'hinglish' ? 'hi-Latn' : result.language}><TextBlocks text={result.text ?? ''} /></div>
    <Coverage items={result.components} />
    <div className="chat-actions"><SourcePanel sources={result.sources ?? []} />
      <AnswerExplanation question={turn.question} sources={result.sources ?? []}
        method={result.mode === 'gemini-assisted' ? 'Gemini helped organize locally verified guidance for this fictional message.'
          : result.mode === 'local-fallback' ? 'Local guidance was used after Gemini assistance was unavailable.'
            : result.mode === 'local' ? 'This answer was prepared using local guidance.' : undefined}
        context={result.context?.facts?.length ? 'Reported statements from the conversation informed the reply. These statements still require verification.' : undefined}
        facts={result.context?.facts?.flatMap(item => typeof item?.account === 'string' && item.account !== turn.question ? [item.account] : [])}
        limitations={result.mode === 'local-fallback' ? result.fallback_reason : undefined}
        missingSources={result.topic === 'rental'
          ? 'No legal passage was recorded for this rental answer. A deposit dispute depends on the applicable jurisdiction and the terms of the agreement.'
          : undefined} />
      <button className="chat-tool" type="button" onClick={async () => {
      try { await copyAnswer(result.text ?? ''); setCopy('Copied.') }
      catch { setCopy('Select and copy the response text.') }
    }}><Copy size={16} aria-hidden="true" /> Copy response</button><small role="status">{copy}</small></div>
  </article>
}

function Chat({ selected, onChanged }: { selected: string; onChanged: () => void }) {
  const endpoint = root + '/' + selected
  const load = useCallback((signal: AbortSignal) => request<Detail>(endpoint, 'GET', undefined, signal), [endpoint])
  const resource = useResource(load)
  const action = useAction()
  const navigation = useNavigate()
  const [question, setQuestion] = useState('')
  const [fictional, setFictional] = useState(false)
  const [progress, setProgress] = useState<Prompt>()
  const [failed, setFailed] = useState<Prompt>()
  const [review, setReview] = useState<Review>()
  const [reviewSelection, setReviewSelection] = useState<string[]>()
  const [visibleCount, setVisibleCount] = useState(10)
  const [renaming, setRenaming] = useState(false)
  const inFlight = useRef<AbortController | undefined>(undefined)
  const data = resource.data
  const lastTurn = data?.turns.at(-1)
  const transcript = useLatestTurn(progress?.request_id ?? (lastTurn ? lastTurn.id + lastTurn.status : undefined))
  if (!data) return <ResourceState error={resource.error} retry={resource.retry} label="conversation" />
  const busy = !!progress || action.busy
  const send = async (prompt: Prompt) => {
    if (inFlight.current) return
    const controller = new AbortController()
    inFlight.current = controller
    setProgress(prompt); setFailed(undefined)
    try {
      const result = await request<Turn>(endpoint + '/turns', 'POST', prompt, controller.signal)
      resource.setData(current => current && { ...current, turns: current.turns.some(item => item.id === result.id)
        ? current.turns.map(item => item.id === result.id ? result : item) : [...current.turns, result] })
      resource.retry()
      onChanged()
    } catch {
      if (!controller.signal.aborted) setFailed(prompt)
    } finally {
      if (inFlight.current === controller) { inFlight.current = undefined; setProgress(undefined) }
    }
  }
  function submit(event: FormEvent) {
    event.preventDefault()
    if (!question.trim()) return
    const prompt = { request_id: crypto.randomUUID(), question: question.trim(), fictional }
    setQuestion(''); setFictional(false)
    void send(prompt)
  }
  function stop(id: string) {
    void action.run(async () => {
      await request(endpoint + '/turns/' + id + '/stop', 'PUT')
      inFlight.current?.abort()
      inFlight.current = undefined
      setProgress(undefined)
      resource.retry()
    }, 'Reply stopped.')
  }
  function modify(payload: object) {
    void action.run(async () => {
      const updated = await request<Conversation>(endpoint, 'PATCH', payload)
      resource.setData({ ...data!, ...updated })
      setRenaming(false)
      onChanged()
    })
  }
  return <div className="aid-chat">
    <header className="aid-chat-header chat-header"><div><h2>{data.title}</h2><div className="chat-actions">
      <button className="text-link" type="button" onClick={() => setRenaming(!renaming)}>Rename</button>
      {data.case_id ? <Link className="text-link" to={'/citizen/cases/' + data.case_id}>Open linked case</Link> :
        <button className="text-link" type="button" disabled={!data.turns.length || busy} onClick={() =>
          void action.run(async () => {
            const next = await request<Review>(endpoint + '/case-review')
            setReview(next); setReviewSelection(next.selected_ids)
          })}>Create case from conversation</button>}</div></div>
      <label className="aid-language">Reply language<select value={data.language} disabled={busy} onChange={e => modify({ language: e.target.value })}>
        {Object.entries(languages).map(([key, title]) => <option key={key} value={key}>{title}</option>)}</select></label></header>
    <ActionFeedback action={action} />
    {renaming && <form className="form-stack" onSubmit={event => {
      event.preventDefault(); modify({ title: String(new FormData(event.currentTarget).get('title')) })
    }}><label>Conversation name<input name="title" required maxLength={120} defaultValue={data.title} /></label>
      <button className={small} type="submit" disabled={busy}>Save name</button></form>}
    {review && <section className="aid-review"><h3>Review what will go into the case</h3>
      {review.candidates.length > 0 && <fieldset><legend>Select reported facts from one topic</legend>
        {review.candidates.map(item => <label className="check-row" key={item.id}>
          <input type="checkbox" checked={reviewSelection?.includes(item.id) ?? false} onChange={event => {
            setReviewSelection(current => event.target.checked ? [...(current ?? []), item.id] : (current ?? []).filter(id => id !== item.id))
          }} />{item.text}</label>)}
        <button className="chat-tool" type="button" disabled={busy || !reviewSelection?.length} onClick={() => {
          const query = new URLSearchParams((reviewSelection ?? []).map(id => ['include', id]))
          void action.run(async () => setReview(await request<Review>(endpoint + '/case-review?' + query)))
        }}>Use selected facts</button>
      </fieldset>}
      <p>{review.title} · {review.category}</p><p>{review.summary}</p>
      {review.parties.length > 0 && <p>Parties to confirm · {review.parties.join(', ')}</p>}
      {review.amounts.length > 0 && <p>Reported amounts · {review.amounts.join(', ')}</p>}
      {review.reported_dates.length > 0 && <p>Reported dates · {review.reported_dates.join(', ')}</p>}
      {review.facts.length > 0 && <details><summary>Extracted facts to check</summary><ul className="aid-list">
        {review.facts.map((item, i) => <li key={i}>{item.label} · {item.value} ({item.state.replace('_', ' ')})</li>)}
      </ul></details>}
      <p className="muted">Edit the relevant facts below. The case will be built from the information you confirm.</p>
      <form className="form-stack" key={review.selected_ids.join(',')} onSubmit={event => {
        event.preventDefault()
        const form = new FormData(event.currentTarget)
        const value = { request_id: review.request_id, description: form.get('description'), location: form.get('location'),
          outcome: form.get('outcome'), confirmed: form.has('confirmed') }
        void action.run(async () => {
          const result = await request<{ id: string }>(endpoint + '/case-review', 'POST', value)
          navigation('/citizen/cases/' + result.id)
        })
      }}><label>Relevant facts<textarea name="description" required minLength={12} maxLength={10000} defaultValue={review.description} rows={6} /></label>
        <div className="form-columns"><label>Location<input name="location" maxLength={180} defaultValue={review.location} /></label>
          <label>Desired outcome<input name="outcome" maxLength={500} defaultValue={review.outcome} /></label></div>
        <ul className="aid-list">{review.missing.map(item => <li key={item}>{item}</li>)}</ul>
        <label className="check-row"><input type="checkbox" name="confirmed" required /> I reviewed the information going into the case.</label>
        <div className="phase-actions"><button className="button button-primary" type="submit" disabled={busy}>Create case</button>
          <button className={small} type="button" onClick={() => setReview(undefined)}>Cancel</button></div>
      </form></section>}
    <div className="aid-transcript chat-transcript" ref={transcript}>
      {!data.turns.length && !progress && <div className="chat-landing"><h2>What do you need help with?</h2><div className="chat-suggestions">
        {questions.slice(0, 4).map(item => <button type="button" key={item} onClick={() => jumpToQuestion('aid-prompt', setQuestion, item)}>{item}</button>)}</div></div>}
      {data.turns.length > visibleCount && <button className="chat-tool" type="button" onClick={() => setVisibleCount(count => count + 15)}>Show earlier messages</button>}
      {data.turns.slice(-visibleCount).map(turn => <div className="chat-turn" key={turn.id}>
        <p className="aid-question chat-question">{turn.question}</p><Answer turn={turn}
          retry={() => void send({ request_id: turn.request_id, question: turn.question, fictional: !!turn.fictional })}
          stop={() => stop(turn.request_id)} busy={busy} />
      </div>)}
      {progress && !data.turns.some(turn => turn.request_id === progress.request_id) && <div className="chat-turn">
        <p className="aid-question chat-question">{progress.question}</p><p role="status">Checking your question and relevant sources…</p>
      </div>}
      {failed && <div role="alert"><p>Could not complete the request.</p><button className={small} onClick={() => void send(failed)}>Retry response</button></div>}
    </div>
    {data.turns.at(-1)?.status === 'complete' && !progress && <div className="chat-actions">
      {['Make it shorter', 'Explain this in simple Marathi'].map(text => <button key={text} className="chat-tool" type="button"
        onClick={() => jumpToQuestion('aid-prompt', setQuestion, text)}>{text}</button>)}
    </div>}
    <form className="aid-composer chat-composer" onSubmit={submit}>
      <label className="sr-only" htmlFor="aid-prompt">Ask a question</label>
      <textarea id="aid-prompt" rows={3} maxLength={3500} placeholder="Ask about your rights, evidence, or where to turn" value={question}
        onKeyDown={submitOnEnter} onChange={event => setQuestion(event.target.value)} />
      <div className="chat-composer-footer"><span className="chat-privacy">Private conversation</span><button className="button button-primary" type="submit" disabled={busy || !question.trim()}><ArrowUp size={16} aria-hidden="true" /> Send</button>
        {progress && <button className={small} type="button" onClick={() => stop(progress.request_id)}>Stop generating</button>}</div>
      <label className="check-row"><input type="checkbox" checked={fictional} onChange={e => setFictional(e.target.checked)} disabled={busy} />
        Confirm this message is fictional. Gemini is available only for approved demo questions.</label>
    </form>
  </div>
}

export function LegalAidChat() {
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState('')
  const [removing, setRemoving] = useState<Conversation>()
  const [historyOpen, setHistoryOpen] = useState(false)
  const [landingQuestion, setLandingQuestion] = useState('')
  const load = useCallback((signal: AbortSignal) => request<Conversation[]>(root + '?q=' + encodeURIComponent(query), 'GET', undefined, signal), [query])
  const list = useResource(load)
  const action = useAction()
  const active = selected || list.data?.[0]?.id
  function create(question = '') {
    void action.run(async () => {
      const row = await request<Conversation>(root, 'POST', {})
      if (question.trim()) {
        await request<Turn>(root + '/' + row.id + '/turns', 'POST', { request_id: crypto.randomUUID(), question: question.trim(), fictional: false })
        setLandingQuestion('')
      }
      setQuery('')
      list.setData(items => [row, ...(items ?? [])])
      setSelected(row.id)
    })
  }
  return <><PageHeading title="Legal Aid" description="Ask a question about Indian legal procedures or how to prepare." />
    <div className="aid-layout chat-shell"><HistoryToggle open={historyOpen} controls="aid-history" onClick={() => setHistoryOpen(value => !value)} />
    <aside id="aid-history" className={'aid-history chat-sidebar' + (historyOpen ? ' chat-sidebar-open' : '')} aria-label="Conversation history">
      <button className="chat-tool" type="button" onClick={() => create()} disabled={action.busy}><Plus size={17} aria-hidden="true" /> New Chat</button>
      <label>Search conversations<input type="search" value={query} onChange={event => setQuery(event.target.value)} /></label>
      {!list.data ? <ResourceState error={list.error} retry={list.retry} label="history" /> :
        list.data.length ? <ul>{list.data.map(item => <li key={item.id}>
          <button className="chat-history-entry" type="button" aria-current={active === item.id ? 'true' : undefined} onClick={() => { setSelected(item.id); setHistoryOpen(false) }}>{item.title}</button>
          <button className="chat-tool" type="button" onClick={() => setRemoving(item)} aria-label={'Delete ' + item.title}><Trash2 size={15} aria-hidden="true" /></button>
        </li>)}</ul> : <p className="muted">{query ? 'No matching conversations.' : 'No saved conversations.'}</p>}
    </aside>
    <section className="aid-main chat-stage" aria-label="Legal Aid conversation"><ActionFeedback action={action} />
      {active ? <Chat key={active} selected={active} onChanged={list.retry} /> : <div className="chat-landing">
        <h2>Start a private conversation</h2><p>Ask what a legal term means, how to prepare a complaint, or what records to keep.</p>
        <div className="chat-suggestions">{questions.slice(0, 4).map(text => <button key={text} type="button" onClick={() => jumpToQuestion('aid-landing-prompt', setLandingQuestion, text)}>{text}</button>)}</div>
        <form className="chat-composer" onSubmit={event => { event.preventDefault(); if (!action.busy && landingQuestion.trim()) create(landingQuestion) }}>
          <label className="sr-only" htmlFor="aid-landing-prompt">Ask a question</label>
          <textarea id="aid-landing-prompt" rows={2} maxLength={3500} placeholder="Ask a question" value={landingQuestion} onKeyDown={submitOnEnter} onChange={event => setLandingQuestion(event.target.value)} />
          <div className="chat-composer-footer"><span className="chat-privacy" role="status">{action.busy ? 'Checking relevant sources…' : 'Private conversation'}</span><button className="button button-primary" disabled={action.busy || !landingQuestion.trim()}><ArrowUp size={16} aria-hidden="true" /> Send</button></div>
        </form>
      </div>}
    </section></div>
    <ActionDialog open={!!removing} title="Delete this conversation?" confirmLabel="Delete conversation" danger busy={action.busy}
      error={action.error} onClose={() => setRemoving(undefined)} onConfirm={() => {
        if (!removing) return
        void action.run(async () => {
          await request(root + '/' + removing.id, 'DELETE')
          list.setData(items => items?.filter(item => item.id !== removing.id))
          if (active === removing.id) setSelected('')
          setRemoving(undefined)
        })
      }}>The chat will be removed. A case created from it stays in My Cases.</ActionDialog>
  </>
}
