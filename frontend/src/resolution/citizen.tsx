import { ArrowRight } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { request } from '../api'
import { CitizenStatus, CitizenSurface, ViewSwitch, useCitizenView } from '../citizen-ui'
import { useResource } from '../resources'
import { ResourceState } from '../ui'
import { ActionFeedback, SourceList, useAction } from '../workbench/common'
import type { Source } from '../workbench/api'
import './styles.css'

type Citation = {
  id: string; title: string; section: string; publisher: string; jurisdiction: string; version: string
  effective_on: string | null; retrieved_on: string | null; link: string; page: number | null
  kind: 'legislation' | 'rules' | 'guidance'; excerpt: string
}
type Action = { target: 'documents' | 'preparation' | 'evidence' | 'drafts-report' | 'legal-aid' | 'authority' | 'step' | 'resolution-record' | 'emergency'; label: string; key: string }
type State = 'pending' | 'in_progress' | 'completed' | 'not_applicable'
type Task = { key: string; title: string; status: State; automatic: boolean; sources: Source[]; action: Action | null }
type Step = {
  key: string; title: string; purpose: string; instructions: string[]; documents: string[]; output: string
  prerequisite: string; suggested_period: string; deadline: string; status: State; automatic: boolean
  tasks: Task[]; evidence: Source[]; sources: Citation[]; message: string; action: Action | null; related_action: Action | null
}
type Option = {
  key: string; label: string; rationale: string; conditions: string; evidence: string[]
  limitations: string; review: string; monetary: boolean; sources: Citation[]
}
type Authority = {
  key: string; title: string; handles: string; relevance: string; jurisdiction: string; website: string
  contact: string; instructions_link: string; instructions: string[]; documents: string[]
  fee: string; deadline: string; limitations: string; sources: Citation[]
}
type Preference = { remedy: string; alternatives: string[]; amount: string; justification: string; outcome: string; outcome_note: string; archived: boolean }
type Workspace = {
  rights: { heading: string; meaning: string; relevance: string; conditions: string; applicability: 'potential' | 'unconfirmed'; sources: Citation[] }[]
  coverage: string; options: Option[]; preference: Preference
  pathway: { title: string; purpose: string; before: string; authority: string; requirement: string; escalation: string; limitations: string; sources: Citation[] }[]
  steps: Step[]; authorities: Authority[]; immediate: { title: string; reason: string; action: Action; priority: 'urgent' | 'ordinary' }
  completed: number; total: number
}
const stateLabels: Record<State, string> = { pending: 'Pending', in_progress: 'In progress', completed: 'Completed', not_applicable: 'Not applicable' }
const outcomes = [
  ['unresolved', 'Unresolved'], ['partial', 'Partly resolved'], ['settlement', 'Settlement reached'],
  ['repair', 'Repair completed'], ['replacement', 'Replacement received'], ['refund', 'Refund received'], ['other', 'Other completed outcome'],
]
const categories = { legislation: 'Act', rules: 'Rule', guidance: 'Official guidance' }

function OfficialSources({ items }: { items: Citation[] }) {
  if (!items.length) return null
  const unique = Array.from(new Map(items.map(item => [item.id, item])).values())
  return <details className="resolution-sources"><summary>Official sources</summary>
    <ul>{unique.map(item => <li key={item.id}>
      <a className="text-link" href={item.link} target="_blank" rel="noreferrer">
        {item.title} · {item.kind === 'legislation' ? 'Section ' : item.kind === 'rules' ? 'Rule ' : ''}{item.section}
        {item.page ? ' · PDF page ' + item.page : ''}
      </a>
      <p className="muted">{categories[item.kind]} · {item.publisher} · {item.jurisdiction} · {item.version}
        {item.effective_on ? ' · Effective ' + item.effective_on : ''}{item.retrieved_on ? ' · Retrieved ' + item.retrieved_on : ''}</p>
      <blockquote>{item.excerpt}</blockquote>
    </li>)}</ul>
  </details>
}

function ActionLink({ action, caseId }: { action: Action; caseId: string }) {
  const base = '/citizen/cases/' + caseId
  const cls = 'button button-outline'
  if (action.target === 'step') {
    return <button className={cls} type="button" onClick={() => {
      const target = document.getElementById('resolution-step-' + action.key)
      const details = target?.querySelector('details')
      if (details) details.open = true
      target?.scrollIntoView({ block: 'start' })
      target?.querySelector<HTMLElement>('h3')?.focus({ preventScroll: true })
    }}>{action.label}</button>
  }
  if (action.target === 'authority') return <a className={cls} href={'#authority-' + action.key}>{action.label}</a>
  if (action.target === 'resolution-record') return <a className={cls} href="#resolution-record">{action.label}</a>
  if (action.target === 'emergency') return <a className={cls} href="tel:112">{action.label}</a>
  if (action.target === 'legal-aid') return <Link className={cls} to="/citizen/legal-aid">{action.label}</Link>
  const suffix = action.target === 'documents' ? '#document-upload' :
    action.target === 'drafts-report' && action.key ? '?kind=' + encodeURIComponent(action.key) : ''
  return <Link className={cls} to={base + '/' + action.target + suffix}>{action.label}</Link>
}

function CopyText({ initial }: { initial: string }) {
  const field = useRef<HTMLTextAreaElement>(null)
  const [copied, setCopied] = useState('')
  async function copy() {
    if (!field.current) return
    try {
      await navigator.clipboard.writeText(field.current.value)
      setCopied('Text copied.')
    } catch {
      field.current.focus()
      field.current.select()
      setCopied('Text selected. Use your device’s copy command.')
    }
  }
  return <div className="resolution-copy">
    <label>Message for you to review and edit<textarea ref={field} rows={6} defaultValue={initial} /></label>
    <button type="button" className="button button-outline button-small" onClick={() => void copy()}>Copy text</button>
    <span role="status" className="muted">{copied}</span>
  </div>
}

function RemedyForm({ options, preference, busy, detailed, onSave }: { options: Option[]; preference: Preference; busy: boolean; detailed: boolean
  onSave: (input: { remedy: string; alternatives: string[]; amount: string | null; justification: string }) => void }) {
  const [selection, setSelection] = useState(preference.remedy)
  const [alternatives, setAlternatives] = useState(preference.alternatives)
  const option = options.find(item => item.key === selection)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const amount = String(form.get('amount') ?? '').trim()
    onSave({ remedy: selection, alternatives, amount: amount || null, justification: amount ? String(form.get('justification') ?? '') : '' })
  }
  return <form className="form-stack resolution-form" onSubmit={submit}>
    <fieldset className="cit-remedy-fieldset" disabled={busy}>
      <legend>Choose a primary outcome</legend>
      <div className="cit-remedy-grid">{options.map(item => <div key={item.key} className={'cit-remedy' + (item.key === selection ? ' is-selected' : '')}>
        <label><input type="radio" name="remedy" checked={item.key === selection} onChange={() => {
          setSelection(item.key)
          setAlternatives(alternatives.filter(key => key !== item.key))
        }} /><strong>{item.label}</strong></label>
        <p>{item.rationale}</p><p className="muted">{item.conditions}</p>
        <details className="cit-source" open={detailed || undefined}><summary>Evidence and limits</summary>
          {item.evidence.length > 0 && <p><strong>Records to prepare</strong> {item.evidence.join(', ')}</p>}
          <p>{item.limitations}</p><p className="muted">{item.review}</p><OfficialSources items={item.sources} />
        </details>
      </div>)}</div>
    </fieldset>
    {options.length > 1 && <fieldset className="cit-remedy-fieldset" disabled={busy}>
      <legend>Alternatives if the primary outcome is unavailable</legend>
      <div className="cit-answer-choices">{options.filter(item => item.key !== selection).map(item => <label key={item.key}>
        <input type="checkbox" checked={alternatives.includes(item.key)} onChange={event => setAlternatives(event.target.checked
          ? [...alternatives, item.key] : alternatives.filter(key => key !== item.key))} />{item.label}
      </label>)}</div>
    </fieldset>}
    {option?.monetary && <div className="form-columns" key={selection}>
      <label>Claimed amount in rupees <span className="optional-label">Optional</span>
        <input name="amount" type="number" min="0.01" max="10000000000" step="0.01" defaultValue={selection === preference.remedy ? preference.amount : ''} /></label>
      <label>Basis for the claimed amount<textarea name="justification" rows={2} maxLength={1600}
        defaultValue={selection === preference.remedy ? preference.justification : ''} /></label>
    </div>}
    {option?.monetary && <p className="muted">Use one amount for the remedy selected. Explain how you calculated it and keep supporting records.</p>}
    <button className="button button-primary w-fit" disabled={busy} type="submit">Save preferred outcome</button>
  </form>
}

function Instructions({ items }: { items: string[] }) {
  return <ol className="resolution-instructions">{items.map(item => <li key={item}>{item}</li>)}</ol>
}

function RoadmapStep({ step, index, caseId, busy, update }: { step: Step; index: number; caseId: string; busy: boolean; update: (key: string, state: State) => void }) {
  const [open, setOpen] = useState(false)
  return <li className="cit-milestone" id={'resolution-step-' + step.key}>
    <span className="cit-step-number" aria-label={'Step ' + (index + 1)}>{index + 1}</span>
    <div className="cit-step-summary">
      <div className="evidence-heading"><h3 tabIndex={-1}>{step.title}</h3>
        <CitizenStatus tone={step.status === 'completed' ? 'good' : step.status === 'in_progress' ? 'info' : 'neutral'}>{stateLabels[step.status]}</CitizenStatus></div>
      <p>{step.purpose}</p>
      {step.deadline && <p><strong>Filing time limit</strong> {step.deadline}</p>}
      {step.output && <p className="muted"><strong>Expected result</strong> {step.output}</p>}
      <div className="phase-actions">
        {step.action && step.status !== 'not_applicable' && <ActionLink action={step.action} caseId={caseId} />}
        {step.key !== 'record' && <label className="resolution-state">Action status <select value={step.status} disabled={busy}
          onChange={event => update(step.key, event.target.value as State)}>
          {Object.entries(stateLabels).map(([state, label]) => <option key={state} value={state}>{label}</option>)}
        </select></label>}
      </div>
      <details className="cit-source" open={open} onToggle={event => setOpen(event.currentTarget.open)}>
      <summary>Instructions and records</summary>
      <div className="resolution-step-body">
        <Instructions items={step.instructions} />
        {step.documents.length > 0 && <p><strong>Documents</strong> {step.documents.join(', ')}</p>}
        {step.prerequisite && <p><strong>Before proceeding</strong> {step.prerequisite}</p>}
        {step.suggested_period && <p><strong>Suggested timing</strong> {step.suggested_period}</p>}
        {step.tasks.length > 0 && <ul className="resolution-tasks">{step.tasks.map(task => <li key={task.key}>
          <label className="check-row"><input type="checkbox" checked={task.status === 'completed'} disabled={busy}
            onChange={event => update(task.key, event.target.checked ? 'completed' : 'pending')} />{task.title}</label>
          {task.automatic && <span className="muted">Record available</span>}
          {task.sources.length > 0 && <details><summary>Supporting records</summary><SourceList items={task.sources} caseId={caseId} role="citizen" /></details>}
          {task.action && <ActionLink action={task.action} caseId={caseId} />}
        </li>)}</ul>}
        {step.evidence.length > 0 && <details><summary>Case references</summary><SourceList items={step.evidence} caseId={caseId} role="citizen" /></details>}
        <OfficialSources items={step.sources} />
        {step.message && <CopyText key={step.message} initial={step.message} />}
        {step.related_action && <ActionLink action={step.related_action} caseId={caseId} />}
      </div>
    </details>
    </div>
  </li>
}

function OutcomeForm({ preference, busy, save }: { preference: Preference; busy: boolean
  save: (payload: { outcome: string; note: string; archive: boolean }) => void }) {
  const [value, setValue] = useState(preference.outcome)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const body = new FormData(event.currentTarget)
    save({ outcome: value, note: String(body.get('note') ?? ''), archive: body.has('archive') })
  }
  return <form className="form-stack resolution-form" onSubmit={submit} id="resolution-record">
    <h3>Record the actual outcome</h3>
    {preference.archived && <p className="muted">This case is archived.</p>}
    <label>Resolution outcome<select value={value} onChange={event => setValue(event.target.value)}>
      {outcomes.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
    </select></label>
    <label>What happened?<textarea name="note" rows={3} maxLength={2500} required={value !== 'unresolved'}
      defaultValue={preference.outcome_note} placeholder="Record the result, date and any remaining terms." /></label>
    {!preference.archived && value !== 'unresolved' && value !== 'partial' &&
      <label className="check-row"><input name="archive" type="checkbox" />Archive this resolved case</label>}
    <button className="button button-primary w-fit" type="submit" disabled={busy}>Save actual outcome</button>
  </form>
}

export function CitizenResolution({ caseId }: { caseId: string }) {
  const path = '/cases/' + caseId + '/resolution'
  const load = useCallback((signal: AbortSignal) => request<Workspace>(path, 'GET', undefined, signal), [path])
  const resource = useResource(load)
  const action = useAction()
  const view = useCitizenView()
  const { hash } = useLocation()
  const result = resource.data
  const loaded = Boolean(result)
  useEffect(() => {
    if (!loaded || !hash) return
    const frame = requestAnimationFrame(() => {
      const target = document.getElementById(hash.slice(1))
      const details = hash.startsWith('#resolution-step-') && target?.querySelector('details')
      if (details) details.open = true
      target?.scrollIntoView({ block: 'start' })
    })
    return () => cancelAnimationFrame(frame)
  }, [loaded, hash])
  if (!result) return <ResourceState label="resolution guidance" error={resource.error} retry={resource.retry} />
  function save(suffix: string, payload: object, message: string) {
    void action.run(async () => resource.setData(await request<Workspace>(path + suffix, 'PUT', payload)), message)
  }
  return <div className="phase-stack citizen-resolution">
    <ActionFeedback action={action} />
    <section className={'cit-next' + (result.immediate.priority === 'urgent' ? ' is-urgent' : '')}>
      <div><div className="cit-next-label">Recommended next action</div><h2>{result.immediate.title}</h2>
        <p>{result.immediate.reason}</p></div><ActionLink action={result.immediate.action} caseId={caseId} />
    </section>
    <CitizenSurface title="Your available options" aside={<ViewSwitch {...view} />}>
      <RemedyForm key={JSON.stringify(result.preference)}
        options={result.options} preference={result.preference} busy={action.busy} detailed={view.detailed}
        onSave={value => save('/remedy', value, 'Preferred outcome saved.')} />
    </CitizenSurface>
    <CitizenSurface title="Your relevant legal rights"><p>{result.coverage}</p>
      {result.rights.length > 0 && <ul className="resolution-list">{result.rights.map(right => <li key={right.heading}>
        <h3>{right.heading}</h3><p>{right.meaning}</p><p className="muted">{right.conditions}</p>
        <details className="cit-source" open={view.detailed || undefined}><summary>{right.sources.length ? 'Why this law? · Applicability and sources' : 'How this may apply'}</summary>
          <p>{right.relevance}</p><CitizenStatus tone="attention">{right.applicability === 'potential' ? 'Potentially applicable' : 'Applicability to confirm'}</CitizenStatus>
          <OfficialSources items={right.sources} />
        </details>
      </li>)}</ul>}
    </CitizenSurface>
    <CitizenSurface title="Recommended resolution pathway">
      <ol className="resolution-list">{result.pathway.map(route => <li key={route.title}><h3>{route.title}</h3><p>{route.purpose}</p>
        <p>{route.requirement} {route.escalation}</p>
        <details className="cit-source" open={view.detailed || undefined}><summary>Preparation and filing details</summary>
        <p><strong>Who can help</strong> {route.authority}</p><p><strong>Prepare first</strong> {route.before}</p>
        <p className="muted">{route.limitations}</p><OfficialSources items={route.sources} />
      </details></li>)}</ol>
    </CitizenSurface>
    <CitizenSurface title="Your action roadmap">
      <label className="resolution-progress">Action progress <strong>{result.completed} of {result.total} relevant actions completed</strong>
        <progress value={result.completed} max={result.total || 1} />
      </label>
      <ol className="cit-roadmap">{result.steps.map((step, index) => <RoadmapStep key={step.key} step={step} index={index} caseId={caseId} busy={action.busy}
        update={(key, state) => save('/steps/' + encodeURIComponent(key), { status: state }, 'Action progress saved.')} />)}</ol>
      <OutcomeForm key={result.preference.outcome + result.preference.outcome_note + result.preference.archived}
        preference={result.preference} busy={action.busy} save={payload => save('/outcome', payload, 'Actual outcome saved.')} />
    </CitizenSurface>
    <CitizenSurface title="Where to go and filing time limits">
      {result.authorities.length ? <ul className="resolution-list">{result.authorities.map(authority => <li id={'authority-' + authority.key} key={authority.key}>
        <h3>{authority.title}</h3><p>{authority.handles}</p><p>{authority.relevance}</p>
        <p className="muted">{authority.jurisdiction}</p>
        {authority.deadline && <p><strong>Time limit</strong> {authority.deadline}</p>}
        <div className="phase-actions">
          <a className="text-link" href={authority.website} target="_blank" rel="noreferrer">Official website <ArrowRight size={15} aria-hidden="true" /></a>
          {authority.contact && <a className="text-link" href={'tel:' + authority.contact}>Call {authority.contact}</a>}
          {authority.instructions_link && authority.instructions_link !== authority.website &&
            <a className="text-link" href={authority.instructions_link} target="_blank" rel="noreferrer">Official filing instructions</a>}
        </div>
        <details><summary>Submission steps and documents</summary><Instructions items={authority.instructions} />
          <p><strong>Records to prepare</strong> {authority.documents.join(', ')}</p>
          {authority.fee && <p><strong>Filing fee</strong> {authority.fee}</p>}
          <p className="muted">{authority.limitations}</p>
        </details>
        <OfficialSources items={authority.sources} />
      </li>)}</ul> : <p className="muted">A filing authority could not be verified for this case. <Link className="text-link" to="/citizen/legal-aid">Open Legal Aid</Link></p>}
      <Link className="text-link" to={'/citizen/cases/' + caseId + '/case-updates?view=share'}>Connect with an advocate</Link>
    </CitizenSurface>
    <div className="sr-only" aria-live="polite">{resource.error || action.message}</div>
  </div>
}
