import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useResource } from '../resources'
import { Feedback, ResourceState } from '../ui'
import { ActionFeedback, useAction } from '../workbench/common'
import { preparationApi } from './api'
import type { ChecklistItem } from './api'
import './styles.css'

export const checklistLabels = { available: 'Available', missing: 'Missing', partial: 'Partial', needs_review: 'Needs Review' }

function Checklist({ caseId, items, complete, total }: { caseId: string; items: ChecklistItem[]; complete: number; total: number }) {
  const [filter, setFilter] = useState('all')
  const visible = items.filter(item => filter === 'all' || (filter === 'available' ? item.status === 'available' : item.status === 'missing'))
  return <section className="panel detail-panel">
    <div className="readiness-heading"><h2>Personalized document checklist</h2>
      <label>Show<select value={filter} onChange={event => setFilter(event.target.value)}>
        <option value="all">All</option><option value="available">Available</option><option value="missing">Missing</option>
      </select></label></div>
    <label className="readiness-progress">Preparation completeness <strong>{complete} of {total} relevant records available</strong>
      <progress value={complete} max={total || 1} /></label>
    <p className="muted">Availability reflects the extracted record and your review. Check originals for completeness and authenticity.</p>
    {visible.length ? <ul className="readiness-list">{visible.map(item => <li key={item.key}>
      <div className="readiness-heading"><strong>{item.title}</strong><span className="muted">{item.priority[0].toUpperCase() + item.priority.slice(1)} · {checklistLabels[item.status]}</span></div>
      <p>{item.reason}</p>
      <p className="muted">{item.instruction}</p>
      {item.sources.length > 0 && <ul className="readiness-source-links">{item.sources.map(source =>
        <li key={source.document_id}><Link className="text-link" to={'/citizen/cases/' + caseId + '/documents?' + new URLSearchParams({
          document: source.document_id ?? '', passage: source.passage_id ?? '',
        })}>{source.title}</Link></li>)}</ul>}
      {item.status !== 'available' && <Link className="button button-outline button-small" to={'/citizen/cases/' + caseId + '/documents?requirement=' + encodeURIComponent(item.key) + '#document-upload'}>Upload evidence</Link>}
    </li>)}</ul> : <p className="muted">No documents match this filter.</p>}
  </section>
}

export function CitizenPreparation({ caseId }: { caseId: string }) {
  const load = useCallback((signal: AbortSignal) => preparationApi.load(caseId, signal), [caseId])
  const result = useResource(load)
  const action = useAction()
  const heading = useRef<HTMLHeadingElement>(null)
  const moveFocus = useRef(false)
  const [editing, setEditing] = useState('')
  const data = result.data
  const question = data?.question

  useEffect(() => {
    if (moveFocus.current) {
      heading.current?.focus()
      moveFocus.current = false
    }
  }, [question])

  if (!data) return <ResourceState label="case preparation" error={result.error} retry={result.retry} />

  function save(event: FormEvent<HTMLFormElement>, key: string, previous?: string) {
    event.preventDefault()
    const value = String(new FormData(event.currentTarget).get('answer') ?? '').trim()
    void action.run(async () => {
      result.setData(await preparationApi.answer(caseId, key, previous === undefined ? 'answer' : 'correct', value, previous))
      setEditing('')
      moveFocus.current = previous === undefined
    }, previous === undefined ? 'Answer saved.' : 'Answer corrected.')
  }

  return <div className="phase-stack">
    <section className="panel detail-panel">
      <h2 ref={heading} tabIndex={-1}>Adaptive clarification questions</h2>
      <ActionFeedback action={action} />
      {action.error && <button className="button button-outline button-small" onClick={result.retry}>Reload questions</button>}
      {data.urgent ? <Feedback>This case may require prompt help. <Link className="text-link" to="/citizen/legal-aid">Open Legal Aid</Link></Feedback> :
        question ? <form onSubmit={event => save(event, question.key)} key={question.key} className="form-stack workspace-editor">
          <fieldset disabled={action.busy} className="clarification">
            <legend>{question.text}</legend><p className="muted">{question.why}</p>
            {question.control === 'choice' ? <div className="clarification-options">{question.options.map(option =>
              <label key={option} className="check-row"><input type="radio" name="answer" value={option} required />{option}</label>,
            )}</div> : <label>Your answer{question.control === 'text' ?
              <textarea name="answer" rows={3} required maxLength={2200} /> :
              <input type={question.control === 'date' ? 'date' : 'text'} name="answer" required inputMode={question.control === 'amount' ? 'decimal' : undefined}
                placeholder={question.control === 'amount' ? 'Amount in rupees' : undefined} />}</label>}
          </fieldset>
          <div className="phase-actions"><button type="submit" className="button button-primary" disabled={action.busy}>
            {action.busy ? 'Saving…' : 'Continue'}</button>
            <button type="button" className="button button-outline" disabled={action.busy} onClick={() => void action.run(async () => {
              result.setData(await preparationApi.answer(caseId, question.key, 'skip'))
              moveFocus.current = true
            }, 'Question skipped.')}>Skip</button></div>
        </form> : <p className="workspace-empty">The available information is enough for initial preparation. Use the checklist to gather or verify remaining records.</p>}
      <details className="phase-details" id="intake"><summary>Review previous answers ({data.answers.length})</summary>
        {data.answers.length ? <ul className="readiness-list">{data.answers.map(turn => <li key={turn.answer_id} id={turn.answer_id}>
          <strong>{turn.text}</strong>
          {editing === turn.key ? <form className="form-stack" onSubmit={event => save(event, turn.key, turn.answer)}>
            <label>Corrected answer<textarea name="answer" required rows={2} maxLength={2200} defaultValue={turn.answer} /></label>
            <div className="phase-actions"><button type="submit" className="button button-primary button-small" disabled={action.busy}>Save correction</button>
              <button type="button" className="button button-outline button-small" onClick={() => setEditing('')}>Cancel</button></div>
          </form> : <><p>{turn.answer}</p><button className="text-link" type="button" onClick={() => setEditing(turn.key)}>Correct answer</button></>}
        </li>)}</ul> : <p className="muted">Your saved answers will appear here.</p>}
      </details>
      {data.skipped.length > 0 && <button className="text-link workspace-editor" disabled={action.busy} type="button"
        onClick={() => void action.run(async () => result.setData(await preparationApi.restore(caseId)), 'Skipped questions restored.')}>Revisit skipped questions ({data.skipped.length})</button>}
    </section>
    <Checklist caseId={caseId} items={data.checklist} complete={data.complete} total={data.total} />
  </div>
}
