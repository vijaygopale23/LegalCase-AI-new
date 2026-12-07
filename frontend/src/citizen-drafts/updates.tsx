import { useCallback } from 'react'
import { Link } from 'react-router-dom'
import { request } from '../api'
import { useResource } from '../resources'
import { ResourceState, formatDate } from '../ui'
import { SourceList } from '../workbench/common'
import type { Source } from '../workbench/api'
import './styles.css'

type Change = { group: string; action: 'changed' | 'added' | 'removed'; title: string; before: string; after: string; sources: Source[] }
type Update = { id: string; reason: string; date: string; changes: Change[] }
type Updates = { updates: Update[]; affected: { id: string; title: string; sections: string[]; notes: string[] }[]
  next_action: { title: string; reason: string } }
const action = { changed: 'Updated', added: 'Added', removed: 'No longer in current findings' }

function Comparisons({ update, caseId }: { update: Update; caseId: string }) {
  return <ul className="draft-change-list">{update.changes.map((change, index) => <li key={change.group + '-' + index}>
    <p className="muted">{change.group} · {action[change.action]}</p><h4>{change.title}</h4>
    <div className="draft-compare">
      {change.before && <div><strong>Previous</strong><p>{change.before}</p></div>}
      {change.after && <div><strong>Current</strong><p>{change.after}</p></div>}
    </div>
    {change.sources.length > 0 && <details><summary>Related case sources</summary><SourceList items={change.sources} caseId={caseId} role="citizen" /></details>}
  </li>)}</ul>
}

export function CitizenUpdates({ caseId }: { caseId: string }) {
  const base = '/citizen/cases/' + caseId
  const load = useCallback((signal: AbortSignal) => request<Updates>('/cases/' + caseId + '/living-updates', 'GET', undefined, signal), [caseId])
  const resource = useResource(load)
  if (!resource.data) return <ResourceState error={resource.error} retry={resource.retry} label="meaningful case updates" />
  const { updates, affected, next_action } = resource.data
  const [latest, ...history] = updates
  return <div className="phase-stack citizen-updates">
    <section className="panel detail-panel"><h2>Current next action</h2>
      <h3>{next_action.title}</h3><p>{next_action.reason}</p>
      <Link className="text-link" to={base + '/resolution'}>Open Resolution</Link>
    </section>
    <section className="panel detail-panel"><h2>Latest case update</h2>
      {latest ? <><h3>{latest.reason}</h3><p className="muted">{formatDate(latest.date)}</p>
        <Comparisons update={latest} caseId={caseId} /></> :
        <p>No changes have been recorded yet. New evidence, corrections and roadmap actions appear here when they change case findings.</p>}
      {history.length > 0 && <div className="draft-recommendations"><h3>Earlier changes</h3>
        {history.map(update => <details key={update.id}><summary>{update.reason} · {formatDate(update.date)}</summary>
          <Comparisons update={update} caseId={caseId} /></details>)}</div>}
    </section>
    {affected.length > 0 && <section className="panel detail-panel"><h2>Documents to review</h2><ul className="draft-change-list">
      {affected.map(item => <li key={item.id}>
        <Link className="text-link" to={base + '/drafts-report?document=' + item.id}>{item.title}</Link>
        {item.sections.length > 0 && <p>Sections affected: {item.sections.join(', ')}.</p>}
        {item.notes.map(note => <p key={note}>{note}</p>)}
      </li>)}
    </ul></section>}
  </div>
}
