import { ArrowLeft, ArrowRight, MapPin, Search, Users } from 'lucide-react'
import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { readableError, request } from './api'
import { phase2 } from './phase2/api'
import { useResource } from './resources'
import { ResourceState } from './ui'
import './collaboration.css'

type Profile = { id: string; name: string; verification: string; location: string; jurisdiction: string; experience: number | null;
  practice_areas: string[]; expertise: string[]; languages: string[]; qualifications: string[]; introduction: string;
  available: boolean; reasons: string[]; relevant: boolean; connection?: { id: string; status: string } }
type Directory = { mode: 'academic' | 'private'; profiles: Profile[]; case_area?: string; has_relevant?: boolean;
  filters: { areas?: Record<string, string>; locations?: string[]; languages?: string[] } }
const filterDefaults = { q: '', area: '', location: '', language: '', availability: 'available' }

function initials(name: string) { return name.split(' ').slice(0, 2).map(piece => piece[0]).join('') }

export function AdvocateDiscovery({ caseId, onSent }: { caseId: string; onSent: () => void }) {
  const [options, setOptions] = useState(filterDefaults)
  const [query, setQuery] = useState(filterDefaults)
  const [view, setView] = useState<{ profile: Profile; connect: boolean }>()
  const [notice, setNotice] = useState('')
  const load = useCallback((signal: AbortSignal) => request<Directory>('/advocate-directory?' + new URLSearchParams({ ...query, ...(caseId ? { case_id: caseId } : {}) }),
    'GET', undefined, signal), [caseId, query])
  const directory = useResource(load)
  const data = directory.data
  if (!data) return <ResourceState label="advocate discovery" error={directory.error} retry={directory.retry} />
  if (data.mode === 'private') return <p className="muted">Use a private invitation for an advocate you already know. <Link className="text-link" to="/citizen/legal-aid">Explore legal aid</Link>.</p>
  const areas = data.filters.areas ?? {}
  if (view) {
    const { profile } = view
    return <section className="panel detail-panel collab-profile">
      <button type="button" className="text-link collab-inline" onClick={() => setView(undefined)}><ArrowLeft size={17} /> Back to results</button>
      <div className="collab-profile-heading"><span className="collab-avatar">{initials(profile.name)}</span><div><h2>{profile.name}</h2><p>{profile.verification}</p></div></div>
      {view.connect ? <Connect profile={profile} caseId={caseId} area={data.case_area} complete={() => { setView(undefined); setNotice('Request sent to ' + profile.name + '.'); directory.retry(); onSent() }} /> : <>
        <p>{profile.introduction}</p>
        <dl className="collab-details"><div><dt>Practice</dt><dd>{profile.practice_areas.map(area => areas[area]).join(', ')}</dd></div>
          <div><dt>Expertise</dt><dd>{profile.expertise.join(', ')}</dd></div><div><dt>Location and jurisdiction</dt><dd>{[profile.location, profile.jurisdiction].filter(Boolean).join(' · ')}</dd></div>
          <div><dt>Languages</dt><dd>{profile.languages.join(', ')}</dd></div><div><dt>Qualifications</dt><dd>{profile.qualifications.join(', ')}</dd></div>
          <div><dt>Declared experience</dt><dd>{profile.experience === null ? 'Unspecified' : `${profile.experience} years in the fictional profile`}</dd></div></dl>
        <p className="muted">The academic fixture uses local account review. The professional information is fictional.</p>
        {!!profile.reasons.length && <ul className="collab-reasons">{profile.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>}
        <button type="button" className="button button-primary w-fit" disabled={!profile.available || !caseId} onClick={() => setView({ profile, connect: true })}>Connect</button>
      </>}
    </section>
  }
  return <section className="collab-directory" aria-label="Academic advocate directory">
    <div className="collab-directory-title"><Users size={22} aria-hidden="true" /><div><h2>Academic advocate directory</h2><p>Fictional profiles. Suggestions reflect case relevance.</p></div></div>
    {notice && <p role="status" className="collab-notice">{notice}</p>}
    <form className="collab-filters" aria-label="Filter advocates" onSubmit={event => { event.preventDefault(); setQuery(options) }}>
      <label><span className="collab-inline"><Search size={16} /> Search by name or expertise</span><input type="search" value={options.q} onChange={event => setOptions({ ...options, q: event.target.value })} /></label>
      <label>Practice area<select value={options.area} onChange={event => setOptions({ ...options, area: event.target.value })}>
        <option value="">All practice areas</option>{Object.entries(areas).map(([id, name]) => <option value={id} key={id}>{name}</option>)}</select></label>
      {(['location', 'language'] as const).map(key => <label key={key}>{key === 'location' ? 'Location' : 'Language'}<select value={options[key]} onChange={event => setOptions({ ...options, [key]: event.target.value })}>
        <option value="">Any</option>{(key === 'location' ? data.filters.locations : data.filters.languages)?.map(value => <option key={value}>{value}</option>)}</select></label>)}
      <label>Availability<select value={options.availability} onChange={event => setOptions({ ...options, availability: event.target.value })}>
        <option value="available">Accepting requests</option><option value="all">All fictional profiles</option><option value="unavailable">Unavailable</option></select></label>
      <button type="submit" className="button button-primary">Apply filters</button>
    </form>
    {directory.error && <ResourceState label="advocate directory" error={directory.error} retry={directory.retry} />}
    {caseId && <p className="muted">{data.case_area ? `Selected practice context · ${data.case_area}` : 'The case practice area is unclear. You can choose an area above.'}</p>}
    {!data.has_relevant && caseId && <p className="collab-notice">No available profile in these results matches the selected case or practice area. Try other filters or <Link className="text-link" to="/citizen/legal-aid">open Legal Aid</Link>.</p>}
    {!data.profiles.length && <p className="muted">No fictional profiles match these filters.</p>}
    <div className="collab-card-grid">{data.profiles.map(profile => <article className="collab-card" key={profile.id}>
      <div className="collab-profile-heading"><span className="collab-avatar" aria-hidden="true">{initials(profile.name)}</span><div><h3>{profile.name}</h3><small>{profile.available ? 'Accepting requests' : 'Unavailable'} · Fictional profile</small></div></div>
      <p>{profile.practice_areas.map(area => areas[area]).join(' · ')}</p><p className="collab-inline"><MapPin size={16} /> {profile.location} · {profile.languages.join(', ')}</p>
      {!!profile.reasons.length && <ul className="collab-reasons">{profile.reasons.slice(0, 3).map(reason => <li key={reason}>{reason}</li>)}</ul>}
      <div className="phase-actions"><button type="button" className="button button-outline button-small" onClick={() => setView({ profile, connect: false })}>View profile</button>
        {profile.connection?.status === 'accepted' ? <Link className="button button-outline button-small" to={'/citizen/messages?' + new URLSearchParams({ case: caseId, thread: profile.connection.id })}>Open conversation</Link> :
          <button type="button" className="button button-primary button-small" disabled={!profile.available || !caseId || profile.connection?.status === 'pending'} onClick={() => setView({ profile, connect: true })}>
            {profile.connection?.status === 'pending' ? 'Request pending' : 'Connect'} <ArrowRight size={16} /></button>}</div>
    </article>)}</div>
  </section>
}

const permissions = { summary: 'Case summary from shared records', description: 'My reported account', interview: 'Clarification answers',
  evidence_analysis: 'Evidence findings from shared records', timeline: 'Timeline from shared records', resolution: 'Current resolution findings',
  messages: 'Messages and attachments', evidence_requests: 'Structured evidence requests', share_identity: 'My account name' }

function Connect({ profile, caseId, area, complete }: { profile: Profile; caseId: string; area?: string; complete: () => void }) {
  const documents = useResource(useCallback((signal: AbortSignal) => phase2.documents(caseId, signal), [caseId]))
  const choices = useResource(useCallback((signal: AbortSignal) => request<{ drafts: { id: string; title: string }[] }>(`/cases/${caseId}/sharing/choices`, 'GET', undefined, signal), [caseId]))
  const [status, setStatus] = useState({ busy: false, error: '' })
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (status.busy) return
    const values = new FormData(event.currentTarget)
    setStatus({ busy: true, error: '' })
    try {
      await request(`/advocate-directory/${profile.id}/requests/${caseId}`, 'POST', {
        ...Object.fromEntries(Object.keys(permissions).map(key => [key, values.has(key)])),
        purpose: values.get('purpose'), introduction: values.get('introduction'), document_ids: values.getAll('document'),
        artifact_ids: values.getAll('artifact'), consent: values.has('consent'),
      })
      complete()
    } catch (error) { setStatus({ busy: false, error: readableError(error) }) }
  }
  return <form className="form-stack" onSubmit={event => void submit(event)}>
    <h3>Review your connection request</h3><p>The advocate sees the selected case title and category, your purpose and any introduction you include before deciding.</p>
    <label>Consultation purpose<input name="purpose" required maxLength={120} defaultValue={area ? `Review my ${area.toLowerCase()} matter and discuss next steps.` : 'Review my case and discuss next steps.'} /></label>
    <label>Optional introduction<textarea name="introduction" rows={2} maxLength={1200} /></label>
    <fieldset className="workspace-options"><legend>Choose what to share after acceptance</legend>{Object.entries(permissions).map(([id, title]) =>
      <label key={id}><input name={id} type="checkbox" /> {title}</label>)}</fieldset>
    <details><summary>Choose individual documents and reviewed drafts</summary>
      {!documents.data ? <ResourceState label="case documents" error={documents.error} retry={documents.retry} /> : !documents.data.length && <p>No case documents available.</p>}
      {documents.data?.map(item => <label className="check-row" key={item.id}><input name="document" type="checkbox" value={item.id} />{item.original_name}</label>)}
      {choices.data?.drafts.map(item => <label className="check-row" key={item.id}><input name="artifact" type="checkbox" value={item.id} />{item.title}</label>)}
      <p className="muted">Resolution and reviewed document previews also require access to their underlying facts and records.</p></details>
    {status.error && <p role="alert">{status.error}</p>}
    <label className="check-row"><input name="consent" type="checkbox" required /> I agree to share the selected information with this fictional advocate.</label>
    <button type="submit" className="button button-primary w-fit" disabled={status.busy}>{status.busy ? 'Sending…' : 'Send request'}</button>
  </form>
}
