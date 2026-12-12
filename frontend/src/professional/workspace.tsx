import { FileImage, FileText } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { CitizenStatus, CitizenSurface } from '../citizen-ui'
import { ClassificationExplanation } from '../components/explainability'
import { phase2 } from '../phase2/api'
import type { DocumentDetail } from '../phase2/api'
import { acceptedDocuments, preparationApi, validDocument } from '../preparation/api'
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
  const financial = findingsFor(value, ['Financial relief', 'Amounts and purpose', 'Reported outstanding amounts', 'Payments and financial duties'])
  const keyFacts = [...findingsFor(value, ['Material indicators']), ...financial].filter((item, position, items) =>
    items.findIndex(other => other.label === item.label && other.value === item.value) === position).slice(0, 8)
  const disposition = findingsFor(value, ['Operative result'])
  const final = disposition.find(item => item.label === 'Final disposition')
  const material = findingsFor(value, ['Material background', 'Material facts'])
  const parties = findingsFor(value, ['Parties and roles', 'Party submissions', 'Parties and procedural roles'])
  return <div className="phase-stack professional">
    <ActionFeedback action={action} />
    <div className="pro-overview-grid">
    <CitizenSurface title={court ? 'Judicial case overview' : 'Executive assessment'}>
      <p className="muted">{value.subtype} · {value.procedural_position}</p>
      {value.summary && <p>{value.summary}</p>}
      {final && <div className="pro-case-update"><strong>Final disposition</strong><p>{final.value}</p><Passage source={final.source} caseId={caseId} /></div>}
      {value.reported_account && <details className="professional-source"><summary>Original case account</summary><p className="description-text">{value.reported_account}</p></details>}
      {value.reported_account && value.subtype && <ClassificationExplanation caseId={caseId} displayed={value.subtype} />}
      {!court && value.objective && <p><strong>Requested outcome</strong> {value.objective}</p>}
    </CitizenSurface>
    <CitizenSurface title="Investigation priorities">
      {value.priorities.length ? <ol className="professional-ordered">{value.priorities.slice(0, 3).map(item => <li key={item}>{item}</li>)}</ol> :
        <p className="muted">No additional priorities were identified in the available material.</p>}
      <Link className={link} to={root(caseId) + '/investigation'}>Open Investigation</Link>
      {value.files.length > 0 && <details className="professional-source"><summary>Primary documents</summary><ul>
        {value.files.slice(0, 5).map(file => <li key={file.id}><Link className="text-link" to={root(caseId) + '/documents?document=' + file.id}>{file.name}</Link></li>)}</ul></details>}
    </CitizenSurface></div>
    <CitizenSurface title="Case identification">
      <dl className="professional-meta">
        {value.client && <div><dt>Client</dt><dd>{value.client}</dd></div>}
        {value.location && <div><dt>Jurisdiction or location</dt><dd>{value.location}</dd></div>}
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
    </CitizenSurface>
    {!!keyFacts.length && <CitizenSurface title={court ? 'Financial outcomes in the record' : 'Material facts and amounts'}><dl className="pro-facts">
      {keyFacts.map(item => <div key={item.key}><dt>{item.label}</dt><dd>{item.value}</dd>
        <Passage source={item.source} caseId={caseId} /></div>)}
    </dl></CitizenSurface>}
    {!!parties.length && <details className="panel detail-panel"><summary>Parties and opposing positions</summary>
      <FindingList values={parties} {...common} /></details>}
    {!!material.length && <details className="panel detail-panel"><summary>Material facts and background</summary>
      <FindingList values={material.slice(0, 12)} {...common} /></details>}
    <Section title={court ? 'Legal issues addressed' : 'Questions requiring investigation'} values={findingsFor(value, ['Questions addressed', 'Legal issues'])} {...common} />
    <Section title="Procedural history" values={findingsFor(value, ['Procedural history'])} {...common} />
    {court && <CitizenSurface title="Court reasoning and precedential relevance">
      <p>Read the reasoning with the operative order, factual distinctions, and any subsequent treatment.</p>
      <Link className={link} to={root(caseId) + '/investigation#judgment'}>Inspect the judicial findings</Link></CitizenSurface>}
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
  const [filter, setFilter] = useState('')
  const [category, setCategory] = useState('')
  const [progress, setProgress] = useState<{ name: string; value: number }>()
  const [original, setOriginal] = useState<{ id: string; url: string }>()
  const [uploadError, setUploadError] = useState('')
  const value = resource.data
  const requestedDocument = params.get('document')
  const requestedPassage = params.get('passage')
  const selected = value?.files.find(item => item.id === requestedDocument) ?? value?.files[0]
  const sourceDocument = selected?.id
  const fileUrl = sourceDocument ? phase2.downloadUrl(caseId, sourceDocument) : ''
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
    if (!sourceDocument || !fileUrl || !/\.pdf$/i.test(selected?.name ?? '')) return
    const controller = new AbortController()
    let url = ''
    void fetch(fileUrl, { signal: controller.signal, cache: 'no-store' }).then(async response => {
      if (!response.ok || !response.headers.get('content-type')?.includes('application/pdf')) return
      const blob = await response.blob()
      if (controller.signal.aborted) return
      url = URL.createObjectURL(blob)
      setOriginal({ id: sourceDocument, url })
    }).catch(() => { /* The download link remains available. */ })
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url) }
  }, [sourceDocument, fileUrl, selected?.name])
  useEffect(() => {
    if (!requestedPassage || raw?.id !== sourceDocument) return
    document.getElementById('professional-passage-' + requestedPassage)?.scrollIntoView({ block: 'nearest' })
  }, [raw, requestedPassage, sourceDocument])
  if (!value) return <ResourceState label="professional document library" error={resource.error} retry={resource.retry} />
  const files = value.files
  const categories = [...new Set(files.map(item => item.category))]
  const filtered = files.filter(item => (!category || item.category === category) &&
    item.name.toLocaleLowerCase().includes(filter.trim().toLocaleLowerCase()))
  const currentRaw = raw?.id === sourceDocument ? raw : undefined
  const passage = currentRaw?.passages.find(item => item.id === requestedPassage) ?? currentRaw?.passages[0]
  const selectedFindings = selected ? value.findings.filter(item => item.source.document_id === selected.id && !['Material facts', 'Material indicators'].includes(item.group)) : []
  const related = value.comparisons.filter(item => item.sources.some(source => source.document_id === sourceDocument))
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
      try {
        for (const file of queue) {
          setProgress({ name: file.name, value: 0 })
          await preparationApi.upload(caseId, file, value => setProgress({ name: file.name, value }))
          setQueue(items => items.filter(item => item !== file))
        }
      } finally {
        setProgress(undefined)
        resource.retry()
      }
    }, 'Documents uploaded and analyzed.')
  }
  function selectFiles(items: File[]) {
    if (action.busy) return
    const invalid = items.filter(item => !validDocument(item))
    setUploadError(invalid.length ? 'Unsupported or empty files: ' + invalid.map(item => item.name).join(', ') : '')
    setQueue(items.filter(validDocument))
  }
  return <div className="phase-stack professional">
    {!removal && <ActionFeedback action={action} />}
    {canEdit && <section className="panel detail-panel"><h2>Upload legal records</h2>
      <form className="form-stack" onSubmit={upload}>
        <div className="cit-drop-zone" onDragOver={event => event.preventDefault()} onDrop={event => { event.preventDefault(); selectFiles(Array.from(event.dataTransfer.files)) }}>
          <label>Choose or drop documents<input type="file" multiple accept={acceptedDocuments} disabled={action.busy}
            onChange={event => { selectFiles(Array.from(event.target.files ?? [])); event.target.value = '' }} /></label></div>
        {uploadError && <p role="alert">{uploadError}</p>}
        {progress && <div className="cit-upload-progress" role="status"><p>{progress.value === 1 ? 'Reading ' : 'Uploading '}{progress.name}</p>
          <progress value={progress.value} max={1} aria-label="Current file transfer" /></div>}
        {queue.length > 0 && <p>{queue.map(item => item.name).join(', ')}</p>}
        <button className="button button-primary w-fit" type="submit" disabled={!queue.length || action.busy}>Upload and analyze</button>
      </form></section>}
    <div className="pro-inspection">
    <aside className="panel detail-panel"><h2>Document library</h2>
      {!files.length && <p className="muted">{canEdit ? 'Upload a document to begin analysis.' : 'No case documents have been shared with you.'}</p>}
      {!!files.length && <div className="form-stack"><label>Search files<input type="search" value={filter} onChange={event => setFilter(event.target.value)} /></label>
        <label>Document type<select value={category} onChange={event => setCategory(event.target.value)}><option value="">All types</option>
          {categories.map(name => <option key={name}>{name}</option>)}</select></label></div>}
      {!!files.length && !filtered.length && <p className="muted">No files match these filters.</p>}
      <ul className="professional-list">{filtered.map(item => <li key={item.id}>
          <div><button className="text-link phase-file-title" aria-pressed={selected?.id === item.id} type="button" onClick={() => inspect(item.id)}>
            {/\.(png|jpe?g)$/i.test(item.name) ? <FileImage size={17} /> : <FileText size={17} />}{item.name}</button>
            <p className="muted">{item.origin} · {item.extraction}</p>
            {value.findings.some(finding => finding.source.document_id === item.id && finding.review) && <CitizenStatus tone="info">Professional review recorded</CitizenStatus>}</div>
          <label className="check-row"><input type="checkbox" checked={selection.includes(item.id)} onChange={event => {
            const checked = event.target.checked
            setSelection(list => checked ? [...list, item.id] : list.filter(id => id !== item.id))
          }} /> Select to compare <span className="sr-only">{item.name}</span></label>
        </li>)}
      </ul>
      {files.length > 1 && <button className={link} type="button" disabled={selection.filter(id => files.some(file => file.id === id)).length < 2}
        onClick={() => {
          setCompared(selection.filter(id => files.some(file => file.id === id)))
          requestAnimationFrame(() => document.getElementById('pro-document-comparison')?.scrollIntoView({ block: 'start' }))
        }}>Compare Documents</button>}
    </aside>
    {selected && <section className="panel detail-panel pro-file-preview"><h2>Original record</h2><p className="muted">{selected.name}</p>
      {sourceError && <p role="alert">{sourceError}</p>}
      {currentRaw?.mime_type.startsWith('image/') && <img src={fileUrl} alt={selected.name} />}
      {original && original.id === selected.id && <iframe title={'Original PDF: ' + selected.name}
        src={original.url + '#page=' + (passage?.kind === 'page' ? passage.position : 1)} />}
      {currentRaw && currentRaw.passages.length > 0 && <label>Extracted passage<select value={passage?.id ?? ''}
        onChange={event => changeParams({ document: selected.id, passage: event.target.value }, { preventScrollReset: true })}>
        {currentRaw.passages.map(item => <option key={item.id} value={item.id}>{item.kind} {item.position}</option>)}</select></label>}
      {requestedPassage && currentRaw && !currentRaw.passages.some(part => part.id === requestedPassage) &&
        <p className="muted">This passage is unavailable in the current extraction.</p>}
      {passage && <blockquote tabIndex={0} className="pro-passage-text" id={'professional-passage-' + passage.id}>{passage.text}</blockquote>}
      {currentRaw?.passages.length === 0 && <p className="muted">This document has no readable passages.</p>}
      <a className={link} href={fileUrl} download>Download original</a>
    </section>}
    {selected && <section className="panel detail-panel pro-file-analysis"><h2>{selected.category}</h2>
      <p className="muted">{selected.origin} · {selected.extraction}</p><p>{selected.summary}</p><p>{selected.limitation}</p>
      {selected.warnings.map(item => <p key={item}>{item}</p>)}
      {selected.missing.length > 0 && <p><strong>Details to confirm</strong> {selected.missing.join(', ')}</p>}
      {groups(selectedFindings).map(([group, items]) =>
        <details className="professional-group" key={group}><summary>{group} ({items.length})</summary>
          <FindingList values={items} caseId={caseId} save={save} busy={action.busy} /></details>)}
      {related.length > 0 && <details className="professional-source"><summary>Related records and clauses</summary>
        <ul className="professional-list">{related.slice(0, 5).map((item, i) => <li key={item.title + i}>
          <strong>{item.title}</strong><p>{item.explanation}</p>{item.sources.map(source =>
            <Passage key={source.id + source.quote} source={source} caseId={caseId} />)}</li>)}</ul></details>}
      {canEdit && <details><summary>Manage document</summary><div className="professional-options">
        <button className="text-link" type="button" disabled={action.busy} onClick={() => void action.run(async () => {
          await phase2.retryExtraction(caseId, selected.id)
          setRaw(await phase2.document(caseId, selected.id))
          resource.retry()
        }, 'Extraction retried.')}>Retry extraction</button>
        <button className="text-link" type="button" onClick={() => setRemoval(selected.id)}>Remove document</button></div></details>}
    </section>}
    </div>
    {compared.length > 0 && <section className="panel detail-panel" id="pro-document-comparison"><h2>Document comparison</h2><p>{compared.map(id => files.find(file => file.id === id)?.name).filter(Boolean).join(' · ')}</p>
      {!comparisons.length && <p>No comparable fact was established for these records. Check whether they refer to the same parties, event and obligation.</p>}
      <ul className="professional-list">{comparisons.map((item, index) => <li key={index}><strong>{item.title} · {item.status}</strong>
        <p>{item.explanation}</p><div className="pro-pair">{item.sources.map(source => <div key={source.id + source.quote}>
          <strong>{source.title}</strong><blockquote>{source.quote}</blockquote><Passage source={source} caseId={caseId} /></div>)}</div>
      </li>)}</ul>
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
