import { lazy, Suspense, useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { useResource } from '../resources'
import { ResourceState } from '../ui'
import { work } from './api'
import type { Statement } from './api'
import { ActionFeedback, Badge, OfficialPassages, SourceList, useAction } from './common'

const MindMap = lazy(() => import('./mind-map').then((module) => ({ default: module.MindMap })))
const ClaimStates = ['unreviewed', 'reviewed', 'disputed']
const ConflictStates = ['unresolved', 'confirmed', 'dismissed']
type Area = 'overview' | 'mind-map' | 'timeline' | 'contradictions' | 'matrix'

function ReviewForm({ id, status, note, correction, isClaim, busy, submit }: {
  id: string; status: string; note: string; correction?: string; isClaim?: boolean; busy: boolean
  submit: (id: string, state: string, note: string, correction: string) => void
}) {
  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    submit(id, String(form.get('status')), String(form.get('note')), String(form.get('correction') ?? ''))
  }
  return <form className="form-stack workspace-editor" onSubmit={apply}>
    <div className="form-columns">
      <label>Review status<select name="status" defaultValue={status === 'alleged' ? 'unreviewed' : status}>
        {(isClaim ? ClaimStates : ConflictStates).map((value) => <option key={value} value={value}>{value}</option>)}
      </select></label>
      <label>Review note<input name="note" maxLength={3000} defaultValue={note} /></label>
    </div>
    {isClaim && <label>Corrected value<input name="correction" maxLength={300} defaultValue={correction} placeholder="Optional. Select reviewed when correcting." /></label>}
    <button className="button button-outline button-small w-fit" type="submit" disabled={busy}>Save review</button>
  </form>
}

function ClaimText({ item }: { item: Statement }) {
  return <><strong>{item.party}</strong> <span className="muted">· {item.event} · {item.attribute}</span><p>{item.value}</p></>
}

export function AdvocateAnalysis({ caseId, section }: { caseId: string; section: Area }) {
  const load = useCallback((signal: AbortSignal) => work.analysis(caseId, signal), [caseId])
  const { data, setData, error, retry } = useResource(load)
  const action = useAction()
  const [limit, setLimit] = useState(20)

  if (!data) return <ResourceState error={error} retry={retry} label="case intelligence" />

  function update(id: string, state: string, note: string, correction: string) {
    void action.run(async () => setData(await work.review(caseId, id, state, note, correction)), 'Review saved.')
  }
  function reload() {
    void action.run(async () => setData(await work.analysis(caseId)), 'Analysis updated.')
  }

  if (section === 'mind-map') return <Suspense fallback={<p role="status">Loading the evidence map…</p>}><MindMap value={data} caseId={caseId} /></Suspense>
  if (section === 'timeline') return <section className="panel detail-panel">
    <h2>Case timeline</h2><p className="muted">Dates are shown as reported. Conflicting and uncertain dates remain visible.</p>
    {data.events.length ? <ol className="phase-findings">{data.events.map((item) => <li key={item.id}>
      <div className="workspace-title"><strong>{item.date}</strong><Badge status={item.status} /></div>
      <p>{item.description}</p><p className="muted">{item.party}{item.precision !== 'day' ? ' · ' + (item.precision === 'month' ? 'Month only' : 'Uncertain date') : ''}</p><SourceList items={[item.source]} caseId={caseId} />
    </li>)}</ol> : <p className="muted workspace-empty">No event dates have been identified yet.</p>}
  </section>

  if (section === 'matrix') return <section className="panel detail-panel">
    <h2>Argument-evidence matrix</h2>
    {data.matrix.length ? <div className="workspace-table"><table>
      <thead><tr><th>Claim and party</th><th>Supporting sources</th><th>Conflicting sources</th><th>Missing evidence</th><th>Review</th></tr></thead>
      <tbody>{data.matrix.slice(0, limit).map((row) => <tr key={row.claim.id}><td><ClaimText item={row.claim} /></td>
        <td><SourceList items={row.supporting} caseId={caseId} /></td><td><SourceList items={row.conflicting} caseId={caseId} /></td>
        <td>{row.missing.join(', ') || 'None identified'}</td><td><Badge status={row.status} /></td></tr>)}</tbody>
    </table></div> : <p className="muted workspace-empty">Add a case account or documents to populate the matrix.</p>}
    {data.matrix.length > limit && <button className="button button-outline button-small" onClick={() => setLimit(limit + 20)}>Show more claims</button>}
  </section>

  if (section === 'contradictions') return <div className="phase-stack">
    <ActionFeedback action={action} />
    <section className="panel detail-panel"><h2>Potential contradictions</h2>
      {data.conflicts.length ? <ul className="phase-findings">{data.conflicts.map((item) => <li key={item.id}>
        <div className="workspace-title"><strong>{item.first.event} · {item.first.attribute}</strong><Badge status={item.status} /></div>
        <p>{item.explanation}</p><p className="muted">{item.method === 'rules' ? 'Deterministic comparison' : 'Gemini semantic suggestion'}</p>
        <div className="form-columns"><div><ClaimText item={item.first} /><SourceList items={[item.first.source]} caseId={caseId} /></div>
          <div><ClaimText item={item.second} /><SourceList items={[item.second.source]} caseId={caseId} /></div></div>
        <details><summary>Review finding</summary><ReviewForm id={item.id} key={item.status + item.note} status={item.status} note={item.note} busy={action.busy} submit={update} /></details>
      </li>)}</ul> : <p className="muted workspace-empty">No comparable conflicts have been identified.</p>}
    </section>
    <section className="panel detail-panel"><h2>Evidence gaps</h2>
      <ul className="phase-findings">{data.gaps.slice(0, limit).map((gap) => <li key={gap.key}>
        <div className="workspace-title"><strong>{gap.title}</strong><Badge status={gap.status} /></div><p>{gap.suggestion}</p>
        {gap.sources.length > 0 && <SourceList items={gap.sources} caseId={caseId} />}
      </li>)}</ul>
      {data.gaps.length > limit && <button className="button button-outline button-small" onClick={() => setLimit(limit + 20)}>Show more gaps</button>}
    </section>
    {data.questions.length > 0 && <section className="panel detail-panel"><h2>Ranked follow-up questions</h2>
      <ol className="phase-findings phase-ordered">{data.questions.map((item) => <li key={item.key}>{item.text}</li>)}</ol>
    </section>}
  </div>

  return <div className="phase-stack">
    <section className="panel detail-panel"><div className="workspace-title"><h2>Structured case summary</h2>
      <span className="status-badge status-muted">{data.mode === 'local' ? 'Local analysis' : 'Local analysis with Gemini suggestions'}</span></div>
      <ActionFeedback action={action} /><p>{data.summary}</p><p className="muted">{data.notice}</p>
      {data.parties.length > 0 && <p><strong>Reported parties</strong> {data.parties.join(', ')}</p>}
      {(data.events.length > 0 || data.gaps.length > 0) && <div className="form-columns workspace-editor">
        {data.events.length > 0 && <div><h3>Key reported dates</h3><ul className="phase-findings">{data.events.slice(0, 3).map((event) =>
          <li key={event.id}>{event.date} · {event.description} <Badge status={event.status} /></li>,
        )}</ul></div>}
        <div><h3>Unresolved information</h3><ul className="phase-findings">{data.gaps.filter((gap) =>
          ['missing', 'incomplete', 'unresolved'].includes(gap.status)).slice(0, 3).map((gap) =>
          <li key={gap.key}>{gap.title} <Badge status={gap.status} /></li>,
        )}</ul>{data.conflicts.some((finding) => finding.status !== 'dismissed') &&
          <p className="muted">Disputed accounts are listed in Contradictions &amp; Evidence Gaps.</p>}</div>
      </div>}
      {data.documents.length > 0 && <details className="phase-details"><summary>Source documents</summary><SourceList items={data.documents} caseId={caseId} /></details>}
      {data.legal.length > 0 && <details className="phase-details"><summary>Relevant official provisions</summary><OfficialPassages items={data.legal} /></details>}
      <div className="phase-actions"><button className="button button-outline button-small" disabled={action.busy} onClick={reload}>Refresh analysis</button>
        <button className="button button-outline button-small" disabled={action.busy} onClick={() => void action.run(async () => {
          setData(await work.assist(caseId))
        })}>Gemini suggestions for bundled demo files</button>{action.busy && <span role="status" className="muted">Working…</span>}</div>
    </section>
    <section className="panel detail-panel"><h2>Extracted claims</h2>
      {data.claims.length ? <ul className="phase-findings">{[...data.claims].sort((first, second) =>
        Number(first.attribute === 'account') - Number(second.attribute === 'account')).slice(0, limit).map((item) => <li key={item.id}>
        <div className="workspace-title"><ClaimText item={item} /><Badge status={item.status} /></div>
        <details><summary>Inspect source and review claim</summary><SourceList items={[item.source]} caseId={caseId} />
          <ReviewForm key={item.status + item.note + item.correction} id={item.id} status={item.status} note={item.note} correction={item.correction} isClaim busy={action.busy} submit={update} />
        </details>
      </li>)}</ul> : <p className="muted workspace-empty">Add material to extract reviewable claims.</p>}
      {data.claims.length > limit && <button className="button button-outline button-small" onClick={() => setLimit(limit + 20)}>Show more claims</button>}
    </section>
  </div>
}
