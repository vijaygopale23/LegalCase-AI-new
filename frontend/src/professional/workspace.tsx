import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { phase2 } from '../phase2/api'
import type { DocumentDetail } from '../phase2/api'
import { useResource } from '../resources'
import { ActionDialog, ResourceState, formatDate } from '../ui'
import { ActionFeedback, useAction } from '../workbench/common'
import type { Source } from '../workbench/api'
import { professional } from './api'
import type { Finding, Review, Workspace } from './api'
import './style.css'

const link = 'button button-outline button-small'
const root = (id: string) => '/advocate/cases/' + id

export function Passage({ source, caseId }: { source: Source; caseId: string }) {
  return <details className="professional-source"><summary>{source.title}{source.locator && ' · ' + source.locator}</summary>
    <blockquote>{source.quote}</blockquote>
    {source.document_id && <Link className="text-link" to={root(caseId) + '/documents?' + new URLSearchParams({
      document: source.document_id, ...(source.passage_id ? { passage: source.passage_id } : {}),
    })}>Open original document</Link>}
    {source.url && <a className="text-link" href={source.url} target="_blank" rel="noopener noreferrer">Official copy</a>}
  </details>
}

export function RecordedReview({ review, caseId }: { review: Review; caseId: string }) {
  return <div className="professional-review">
    <strong>{review.reconsider ? 'Reconsideration requested' : 'Professional review · ' + review.state}</strong>
    <p>{review.reviewer} · {formatDate(review.reviewed_at)}</p>
    <p>{review.rationale}</p>{review.correction && <p>Recorded correction · {review.correction}</p>}
    {review.reconsider && <><p>Original finding at time of review · {review.original}</p><Passage source={review.source} caseId={caseId} /></>}
  </div>
}

function ReviewForm({ finding, onSave, busy }: { finding: Finding; onSave: (input: object) => void; busy: boolean }) {
  const [status, setStatus] = useState(finding.review?.state ?? 'confirmed')
  return <details><summary>Review finding</summary>
    <form className="form-stack" onSubmit={event => {
      event.preventDefault()
      const data = new FormData(event.currentTarget)
      onSave({ basis: finding.basis, state: status, rationale: data.get('rationale'), correction: data.get('correction') ?? '' })
    }}>
      <label>Review decision<select value={status} onChange={event => setStatus(event.target.value)}>
        <option value="confirmed">Confirm extraction</option><option value="corrected">Record a correction</option>
        <option value="challenged">Challenge finding</option><option value="unresolved">Mark unresolved</option>
      </select></label>
      {status === 'corrected' && <label>Corrected information<textarea name="correction" required rows={2} maxLength={1000} defaultValue={finding.review?.correction} /></label>}
      <label>Professional explanation<textarea required name="rationale" rows={2} maxLength={2000} defaultValue={finding.review?.rationale} /></label>
      <button type="submit" className={link} disabled={busy}>Save professional review</button>
    </form>
  </details>
}

type Save = (item: Finding, review: object) => void

function FindingList({ values, caseId, save, busy }: { values: Finding[]; caseId: string; save: Save; busy: boolean }) {
  return <ul className="professional-list">{values.map(item => <li key={item.key}><strong>{item.label}</strong>
    <p className="muted">{item.status}</p><p>{item.value}</p>
    <Passage source={item.source} caseId={caseId} />
    {item.review && <RecordedReview review={item.review} caseId={caseId} />}
    <ReviewForm key={item.key + (item.review?.reviewed_at ?? '')} finding={item} onSave={payload => save(item, payload)} busy={busy} />
  </li>)}</ul>
}

function groups(values: Finding[]) {
  return Array.from(values.reduce((list, item) => {
    list.set(item.group, [...(list.get(item.group) ?? []), item]); return list
  }, new Map<string, Finding[]>()))
}

function findingsFor(value: Workspace, names: string[]) {
  return value.findings.filter(item => names.includes(item.group))
}

function Section({ title, values, caseId, save, busy }: { title: string; values: Finding[]; caseId: string; save: Save; busy: boolean }) {
  if (!values.length) return null
  return <section className="panel detail-panel"><h2>{title}</h2><FindingList values={values} caseId={caseId} save={save} busy={busy} /></section>
}

function useWorkspace(caseId: string) {
  const load = useCallback((signal: AbortSignal) => professional.read(caseId, signal), [caseId])
  const resource = useResource(load)
  const action = useAction()
  function save(item: Finding, payload: object) {
    void action.run(async () => resource.setData(await professional.review(caseId, item.key, payload)), 'Professional review saved.')
  }
  return { resource, action, save }
}

export function ProfessionalOverview({ caseId }: { caseId: string }) {
  const { resource, action, save } = useWorkspace(caseId)
  const value = resource.data
  if (!value) return <ResourceState label="professional case analysis" error={resource.error} retry={resource.retry} />
  const common = { caseId, save, busy: action.busy }
  const court = value.files.some(file => ['judgment', 'order'].includes(file.kind))
  const identity = findingsFor(value, ['Identification'])
  const financial = findingsFor(value, ['Financial relief', 'Amounts and purpose', 'Reported outstanding amounts'])
  const keyFacts = financial.filter((item, position) => financial.findIndex(other => other.label === item.label && other.value === item.value) === position).slice(0, 6)
  return <div className="phase-stack professional">
    <ActionFeedback action={action} />
    <section className="panel detail-panel"><h2>Case identification</h2>
      <p>{value.subtype} · {value.procedural_position}</p>
      <dl className="professional-meta">
        {value.client && <div><dt>Client</dt><dd>{value.client}</dd></div>}
        {value.location && <div><dt>Jurisdiction or location</dt><dd>{value.location}</dd></div>}
        {value.objective && <div><dt>Client objective</dt><dd>{value.objective}</dd></div>}
        {identity.map(item => <div key={item.key}><dt>{item.label}</dt><dd>{item.value}<Passage source={item.source} caseId={caseId} /></dd></div>)}
      </dl>
      {!value.shared && <details><summary>Update client and jurisdiction details</summary><form className="form-stack" onSubmit={event => {
        event.preventDefault()
        const data = Object.fromEntries(new FormData(event.currentTarget))
        void action.run(async () => resource.setData(await professional.details(caseId, data)), 'Case details updated.')
      }}>
        <label>Client name<input name="client" maxLength={180} defaultValue={value.client} /></label>
        <label>Location or jurisdiction<input name="location" maxLength={180} defaultValue={value.location} /></label>
        <label>Client objective<textarea name="objective" rows={2} maxLength={1500} defaultValue={value.objective} /></label>
        <button className={link} type="submit" disabled={action.busy}>Save case details</button>
      </form></details>}
    </section>
    {!!keyFacts.length && <section className="panel detail-panel"><h2>Case at a glance</h2><dl className="professional-meta">
      {keyFacts.map(item => <div key={item.key}><dt>{item.label}</dt><dd>{item.value}</dd></div>)}
    </dl></section>}
    {value.summary && <section className="panel detail-panel"><h2>Executive case summary</h2><p>{value.summary}</p></section>}
    <Section title="Parties and opposing positions" values={findingsFor(value, ['Parties and roles', 'Party submissions', 'Parties and procedural roles'])} {...common} />
    <Section title="Material facts and background" values={findingsFor(value, ['Material background', 'Material facts', 'Reported account']).slice(0, 14)} {...common} />
    <Section title={court ? 'Legal issues addressed' : 'Questions requiring investigation'} values={findingsFor(value, ['Questions addressed', 'Legal issues'])} {...common} />
    <Section title="Procedural history" values={findingsFor(value, ['Procedural history'])} {...common} />
    <Section title="Court reasoning and possible ratio" values={findingsFor(value, ['Court reasoning'])} {...common} />
    <Section title="Judicial observations" values={findingsFor(value, ['Judicial observations'])} {...common} />
    <Section title="Final decision and directions" values={findingsFor(value, ['Operative result'])} {...common} />
    {!!financial.length && <section className="panel detail-panel"><h2>Financial analysis</h2><div className="professional-table"><table>
      <thead><tr><th scope="col">Financial detail</th><th scope="col">Recorded value</th><th scope="col">Source</th></tr></thead>
      <tbody>{financial.slice(0, 16).map(item => <tr key={item.key}><td>{item.label} · {item.status}</td><td>{item.value}</td>
        <td><Passage source={item.source} caseId={caseId} /></td></tr>)}</tbody>
    </table></div></section>}
    <section className="panel detail-panel"><h2>Investigation priorities</h2>
      {value.priorities.length ? <ol className="professional-ordered">{value.priorities.map(item => <li key={item}>{item}</li>)}</ol> :
        <p className="muted">{value.shared ? 'No priorities are available in the current sharing scope.' : 'No additional priorities were identified in the available records.'}</p>}
      {value.legal.length > 0 && <details><summary>Verified provisions for research</summary><ul className="phase-findings">{value.legal.map(cite => <li key={cite.id}>
        <a className="text-link" href={cite.link} target="_blank" rel="noopener noreferrer">{cite.title} · {cite.section}</a><p>{cite.excerpt}</p>
      </li>)}</ul></details>}
      {court && <p className="muted">Check the exact wording, subsequent treatment and factual distinctions before relying on this decision.</p>}
    </section>
    {value.previous_reviews.length > 0 && <section className="panel detail-panel"><h2>Earlier reviews requiring reconsideration</h2>
      {value.previous_reviews.map((item, index) => <RecordedReview key={index} review={item} caseId={caseId} />)}</section>}
  </div>
}

export function ProfessionalDocuments({ caseId, canEdit }: { caseId: string; canEdit: boolean }) {
  const { resource, action, save } = useWorkspace(caseId)
  const [params, changeParams] = useSearchParams()
  const [selection, setSelection] = useState<string[]>([])
  const [compared, setCompared] = useState<string[]>([])
  const [raw, setRaw] = useState<DocumentDetail>()
  const [sourceError, setSourceError] = useState('')
  const [removal, setRemoval] = useState('')
  const [queue, setQueue] = useState<File[]>([])
  const value = resource.data
  const requestedDocument = params.get('document')
  const requestedPassage = params.get('passage')
  const sourceDocument = requestedPassage && value?.files.some(file => file.id === requestedDocument) ? requestedDocument : null
  useEffect(() => {
    if (!sourceDocument) return
    const controller = new AbortController()
    void phase2.document(caseId, sourceDocument, controller.signal).then(result => {
      if (!controller.signal.aborted) {
        setRaw(result)
        setSourceError('')
      }
    }).catch(() => {
      if (!controller.signal.aborted) setSourceError('The requested passage could not be loaded. Try inspecting the extracted passages.')
    })
    return () => controller.abort()
  }, [caseId, sourceDocument])
  useEffect(() => {
    if (!requestedPassage || raw?.id !== sourceDocument) return
    document.getElementById('professional-passage-' + requestedPassage)?.scrollIntoView({ block: 'nearest' })
  }, [raw, requestedPassage, sourceDocument])
  if (!value) return <ResourceState label="professional document library" error={resource.error} retry={resource.retry} />
  const files = value.files
  const selected = files.find(item => item.id === params.get('document')) ?? files[0]
  const categories = [...new Set(files.map(item => item.category))]
  const comparisons = value.comparisons.filter(item => item.sources.every(source => source.document_id && compared.includes(source.document_id)))
  function inspect(id: string) {
    const next = new URLSearchParams({ document: id })
    changeParams(next)
    setRaw(undefined)
    setSourceError('')
  }
  function upload(event: FormEvent) {
    event.preventDefault()
    void action.run(async () => {
      for (const file of queue) {
        const created = await phase2.upload(caseId, file, 'other')
        setQueue(items => items.filter(item => item !== file))
        inspect(created.id)
      }
      resource.retry()
    }, 'Documents uploaded and analyzed.')
  }
  return <div className="phase-stack professional">
    {!removal && <ActionFeedback action={action} />}
    {canEdit && <section className="panel detail-panel"><h2>Upload legal records</h2>
      <form className="form-stack" onSubmit={upload}>
        <label>Choose documents<input type="file" multiple accept=".pdf,.docx,.txt,.png,.jpg,.jpeg" disabled={action.busy}
          onChange={event => setQueue(Array.from(event.target.files ?? []))} /></label>
        {queue.length > 0 && <p>{queue.map(item => item.name).join(', ')}</p>}
        <button className="button button-primary w-fit" type="submit" disabled={!queue.length || action.busy}>Upload and analyze</button>
      </form></section>}
    <section className="panel detail-panel"><h2>Document library</h2>
      {!files.length && <p className="muted">{canEdit ? 'Upload a document to begin analysis.' : 'No case documents have been shared with you.'}</p>}
      {categories.map(category => <div key={category}><h3>{category}</h3><ul className="professional-list">
        {files.filter(item => item.category === category).map(item => <li className="professional-row" key={item.id}>
          <div><button className="text-link" type="button" onClick={() => inspect(item.id)}>{item.name}</button>
            <p className="muted">{item.origin} · {item.extraction}</p></div>
          <label className="check-row"><input type="checkbox" checked={selection.includes(item.id)} onChange={event => {
            const checked = event.target.checked
            setSelection(list => checked ? [...list, item.id] : list.filter(id => id !== item.id))
          }} /> Select to compare <span className="sr-only">{item.name}</span></label>
        </li>)}
      </ul></div>)}
      {files.length > 1 && <button className={link} type="button" disabled={selection.filter(id => files.some(file => file.id === id)).length < 2}
        onClick={() => setCompared(selection.filter(id => files.some(file => file.id === id)))}>Compare Documents</button>}
    </section>
    {compared.length > 0 && <section className="panel detail-panel"><h2>Document comparison</h2><p>{compared.map(id => files.find(file => file.id === id)?.name).filter(Boolean).join(' · ')}</p>
      {!comparisons.length && <p>No comparable fact was established for these records. Check whether they refer to the same parties, event and obligation.</p>}
      <ul className="professional-list">{comparisons.map((item, index) => <li key={index}><strong>{item.title} · {item.status}</strong>
        <p>{item.explanation}</p><div className="professional-compare">{item.sources.map(source => <Passage key={source.id + source.quote} source={source} caseId={caseId} />)}</div>
      </li>)}</ul>
    </section>}
    {selected && <section className="panel detail-panel"><h2>{selected.name}</h2>
      <p>{selected.category} · {selected.origin} · {selected.extraction}</p><p>{selected.summary}</p><p className="muted">{selected.limitation}</p>
      {selected.warnings.map(item => <p key={item}>{item}</p>)}
      <div className="phase-actions">
        <a className={link} href={'/api/cases/' + caseId + '/documents/' + selected.id + '/download'}>Download original</a>
        <button className={link} type="button" onClick={() => void action.run(async () => {
          setRaw(await phase2.document(caseId, selected.id))
          setSourceError('')
        })}>Inspect extracted passages</button>
        {canEdit && <details><summary>Manage document</summary><div className="professional-options">
          <button className="text-link" type="button" disabled={action.busy} onClick={() => void action.run(async () => {
            await phase2.retryExtraction(caseId, selected.id); setRaw(undefined); resource.retry()
          }, 'Extraction retried.')}>Retry extraction</button>
          <button className="text-link" type="button" onClick={() => setRemoval(selected.id)}>Remove document</button></div></details>}
      </div>
      {sourceDocument && sourceError && <p role="alert">{sourceError}</p>}
      {sourceDocument && raw?.id === sourceDocument && !raw.passages.some(part => part.id === requestedPassage) &&
        <p className="muted">This passage is unavailable in the current extraction.</p>}
      {raw?.id === selected.id && <details open><summary>Extracted text</summary>
        {raw.passages.length ? <ul className="professional-list">{raw.passages.map(part => <li key={part.id} id={'professional-passage-' + part.id}
          className={requestedPassage === part.id ? 'professional-highlight' : undefined}>
          <strong>{part.kind} {part.position} · {part.method}</strong><blockquote>{part.text}</blockquote>
        </li>)}</ul> : <p>No text was extracted from this record.</p>}</details>}
      {selected.missing.length > 0 && <p>Review or supply · {selected.missing.join(', ')}</p>}
      {groups(value.findings.filter(item => item.source.document_id === selected.id && item.group !== 'Material facts')).map(([group, items]) =>
        <details className="professional-group" key={group}><summary>{group}</summary><FindingList values={items} caseId={caseId} save={save} busy={action.busy} /></details>)}
    </section>}
    <ActionDialog title="Remove this document?" open={!!removal} danger confirmLabel="Remove document" busy={action.busy} error={action.error}
      onClose={() => setRemoval('')} onConfirm={() => void action.run(async () => {
        await phase2.deleteDocument(caseId, removal); setRemoval(''); setRaw(undefined); resource.retry()
      }, 'Document removed.')}>Dependent findings will be checked again.</ActionDialog>
  </div>
}

export function ProfessionalChanges({ caseId }: { caseId: string }) {
  const { resource } = useWorkspace(caseId)
  const value = resource.data
  if (!value || value.shared) return null
  return <section className="panel detail-panel professional"><h2>Overview and document updates</h2>
    {value.changes.length === 0 && <p>No changes to the recorded analysis have been detected.</p>}
    {value.changes.map(update => <details key={update.at}><summary>{formatDate(update.at)} · {update.changes.length} changes</summary>
      <ul className="professional-list">{update.changes.map((item, i) => <li key={i}>
        <strong>{item.title}</strong><p>{item.group} · {item.action}</p>
        {item.before && <p>Previous · {item.before}</p>}{item.after && <p>Current · {item.after}</p>}
        {item.sources.map(source => <Passage key={source.id} source={source} caseId={caseId} />)}
      </li>)}</ul></details>)}
    {value.stale_drafts.length > 0 && <p>Review drafts created before the latest analysis change · {value.stale_drafts.map(item => item.title).join(', ')}. <Link className="text-link" to={root(caseId) + '/reports-drafts'}>Open drafts</Link></p>}
  </section>
}
