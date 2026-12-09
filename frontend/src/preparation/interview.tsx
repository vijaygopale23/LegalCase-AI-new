import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { CitizenStatus, CitizenSurface, RecordsReady } from '../citizen-ui'
import { useResource } from '../resources'
import { Feedback, ResourceState } from '../ui'
import { ActionFeedback, useAction } from '../workbench/common'
import { preparationApi } from './api'
import type { ChecklistItem, Clarification } from './api'
import './styles.css'

export const checklistLabels = { available: 'Available', missing: 'Missing', partial: 'Partial', needs_review: 'Needs Review' }

function Checklist({ caseId, items, complete, total }: { caseId: string; items: ChecklistItem[]; complete: number; total: number }) {
  const groups = [
    { title: 'Needs review', items: items.filter(item => item.status === 'partial' || item.status === 'needs_review') },
    { title: 'Missing', items: items.filter(item => item.status === 'missing') },
    { title: 'Available', items: items.filter(item => item.status === 'available') },
  ]
  const documentPath = '/citizen/cases/' + caseId + '/documents'
  return <CitizenSurface title="Your document checklist">
    <RecordsReady count={complete} total={total} />
    {groups.filter(group => group.items.length > 0).map(group => <section key={group.title} className="cit-check-group">
      <h3>{group.title} <span>({group.items.length})</span></h3>
      <ul className="readiness-list">{group.items.map(item => <li key={item.key}>
      <div className="readiness-heading"><strong>{item.title}</strong><CitizenStatus tone={item.status === 'available' ? 'good' : 'attention'}>{checklistLabels[item.status]}</CitizenStatus></div>
      <p>{item.reason}</p>
      {item.status !== 'available' && <p className="muted">{item.instruction}</p>}
      {item.sources.length > 0 && <ul className="readiness-source-links">{item.sources.map(source =>
        <li key={source.document_id + ':' + source.passage_id}><Link className="text-link" to={documentPath + '?' + new URLSearchParams({
          document: source.document_id ?? '', passage: source.passage_id ?? '',
        })}>{source.title}</Link></li>)}</ul>}
      {item.status === 'missing' && <Link className="button button-outline button-small" to={documentPath + '?requirement=' + encodeURIComponent(item.key) + '#document-upload'}>Add record</Link>}
    </li>)}</ul></section>)}
  </CitizenSurface>
}

function Choices({ question, previous = '' }: { question: Clarification; previous?: string }) {
  const multiple = question.key === 'prep_diagnosis' && question.options.includes('Both')
  const [answers, setAnswers] = useState(previous === 'Both' ? ['Diagnostic report', 'Photographs'] : previous ? [previous] : [])
  return <div className="cit-answer-choices">
    {question.options.filter(option => !multiple || option !== 'Both').map(option => {
      if (!multiple) return <label key={option}><input type="radio" name="answer" value={option} defaultChecked={option === previous} required />{option}</label>
      const exclusive = option === 'Neither' || option === 'Not sure'
      return <label key={option}><input type="checkbox" checked={answers.includes(option)} onChange={event => {
        if (!event.target.checked) setAnswers(answers.filter(answer => answer !== option))
        else setAnswers(exclusive ? [option] : [...answers.filter(answer => answer !== 'Neither' && answer !== 'Not sure'), option])
      }} />{option}</label>
    })}
    {multiple && <input type="hidden" name="answer" value={answers.length > 1 ? 'Both' : answers[0] ?? ''} />}
  </div>
}

export function CitizenPreparation({ caseId }: { caseId: string }) {
  const load = useCallback((signal: AbortSignal) => preparationApi.load(caseId, signal), [caseId])
  const result = useResource(load)
  const action = useAction()
  const heading = useRef<HTMLHeadingElement>(null)
  const moveFocus = useRef(false)
  const [editing, setEditing] = useState('')
  const [validation, setValidation] = useState('')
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
    if (!value) { setValidation('Choose an answer or skip the question.'); return }
    setValidation('')
    void action.run(async () => {
      result.setData(await preparationApi.answer(caseId, key, previous === undefined ? 'answer' : 'correct', value, previous))
      setEditing('')
      moveFocus.current = previous === undefined
    }, previous === undefined ? 'Answer saved.' : 'Answer corrected.')
  }

  return <div className="phase-stack">
    <CitizenSurface className="cit-question">
      <div className="cit-section-title"><h2 ref={heading} tabIndex={-1}>Clarify your case</h2>
        <span className="muted">{data.answers.length} answered{data.skipped.length > 0 && ' · ' + data.skipped.length + ' skipped'}</span></div>
      <ActionFeedback action={action} />
      {validation && <Feedback error>{validation}</Feedback>}
      {action.error && <button className="button button-outline button-small" onClick={result.retry}>Reload questions</button>}
      {data.urgent ? <Feedback>This case may require prompt help. <Link className="text-link" to="/citizen/legal-aid">Open Legal Aid</Link></Feedback> :
        question ? <form onSubmit={event => save(event, question.key)} key={question.key} className="form-stack workspace-editor">
          <fieldset disabled={action.busy} className="clarification">
            <legend>{question.text}</legend><p className="muted">{question.why}</p>
            {question.control === 'choice' ? <Choices question={question} /> : <label>Your answer{question.control === 'text' ?
              <textarea name="answer" rows={3} required maxLength={2200} /> :
              <input type={question.control === 'date' ? 'date' : 'text'} name="answer" required inputMode={question.control === 'amount' ? 'decimal' : undefined}
                placeholder={question.control === 'amount' ? 'Amount in rupees' : undefined} />}</label>}
          </fieldset>
          <div className="phase-actions"><button type="submit" className="button button-primary" disabled={action.busy}>
            {action.busy ? 'Saving…' : 'Continue'}</button>
            <button type="button" className="button button-outline" disabled={action.busy} onClick={() => void action.run(async () => {
              setValidation('')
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
    </CitizenSurface>
    <Checklist caseId={caseId} items={data.checklist} complete={data.complete} total={data.total} />
  </div>
}
