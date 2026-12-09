import { useCallback } from 'react'
import { Link } from 'react-router-dom'
import { request } from '../api'
import { CitizenNext, CitizenSources, CitizenStatus, CitizenSurface } from '../citizen-ui'
import { useResource } from '../resources'
import { ResourceState } from '../ui'
import type { Source } from '../workbench/api'
import './styles.css'

type Change = { group: string; action: 'changed' | 'added' | 'removed'; title: string; before: string; after: string; sources: Source[] }
type Update = { id: string; reason: string; date: string; changes: Change[] }
type Updates = { updates: Update[]; affected: { id: string; title: string; sections: string[]; notes: string[] }[]
  next_action: { title: string; reason: string } }
const action = { changed: 'Updated', added: 'Added', removed: 'No longer in current findings' }
const timestamp = (value: string) => new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' }).format(new Date(value))

function Comparisons({ update, caseId }: { update: Update; caseId: string }) {
  return <ul className="draft-change-list">{update.changes.filter(change => change.before !== change.after).map((change, index) => <li key={change.group + '-' + index}>
    <p className="muted">{change.group} · {action[change.action]}</p><h4>{change.title}</h4>
    <div className="draft-compare">
      {change.before && <div><strong>Previous</strong><p>{change.before}</p></div>}
      {change.after && <div><strong>Current</strong><p>{change.after}</p></div>}
    </div>
    <CitizenSources items={change.sources} caseId={caseId} label="Related case sources" />
  </li>)}</ul>
}

export function CitizenUpdates({ caseId }: { caseId: string }) {
  const base = '/citizen/cases/' + caseId
  const load = useCallback((signal: AbortSignal) => request<Updates>('/cases/' + caseId + '/living-updates', 'GET', undefined, signal), [caseId])
  const resource = useResource(load)
  if (!resource.data) return <ResourceState error={resource.error} retry={resource.retry} label="meaningful case updates" />
  const { updates, affected, next_action } = resource.data
  return <div className="phase-stack citizen-updates">
    <CitizenNext title={next_action.title} detail={next_action.reason} to={base + '/resolution'} label="Open Resolution" />
    {affected.length > 0 && <CitizenSurface title="Drafts and reports that need review"><ul className="draft-change-list">
      {affected.map(item => <li key={item.id}>
        <Link className="text-link" to={base + '/drafts-report?document=' + item.id}>{item.title}</Link>
        {item.sections.length > 0 && <p>Sections affected: {item.sections.join(', ')}.</p>}
        {item.notes.map(note => <p key={note}>{note}</p>)}
      </li>)}
    </ul></CitizenSurface>}
    <CitizenSurface title="Case activity">
      {updates.length ? <ol className="cit-timeline cit-update-feed">{updates.map(update => <li key={update.id}>
        <div className="cit-update-time"><CalendarDays size={16} aria-hidden="true" /><time dateTime={update.date}>{timestamp(update.date)}</time></div>
        <h3>{update.reason}</h3>
        <ul className="cit-update-list">{update.changes.slice(0, 3).map((change, index) => <li key={change.group + index}>
          <CitizenStatus tone={change.action === 'added' ? 'good' : 'neutral'}>{action[change.action]}</CitizenStatus> <span>{change.title}</span>
          {change.sources[0] && <span className="muted"> · {change.sources[0].title}</span>}
        </li>)}</ul>
        {update.changes.some(change => change.before !== change.after) && <details className="cit-source"><summary>Review changes ({update.changes.length})</summary>
          <Comparisons update={update} caseId={caseId} />
        </details>}
      </li>)}</ol> : <p>No changes have been recorded yet. This feed shows how new records, corrections, and completed actions change your case.</p>}
    </CitizenSurface>
  </div>
}
import { CalendarDays } from 'lucide-react'
