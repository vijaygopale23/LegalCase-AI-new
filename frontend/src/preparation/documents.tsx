import { Download, FileImage, FileText, Upload, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { CitizenStatus, CitizenSurface, ViewSwitch, useCitizenView } from '../citizen-ui'
import { phase2 } from '../phase2/api'
import type { DecoderResult } from '../phase2/api'
import { useResource } from '../resources'
import { ActionDialog, Feedback, ResourceState } from '../ui'
import { ActionFeedback, useAction } from '../workbench/common'
import { acceptedDocuments, preparationApi, validDocument } from './api'
import type { AnalyzedFile, Library } from './api'
import './styles.css'

const extractionLabel: Record<string, string> = {
  complete: 'Successfully extracted', partial: 'Extraction incomplete', unavailable: 'Extraction unavailable',
  empty: 'No readable text', unprocessed: 'Extraction pending',
}
const reviewLabel = { reviewed: 'Reviewed by you', unreviewed: 'Awaiting review', needs_review: 'Needs review', changed: 'Source changed since your review' }

function ReviewPanel({ caseId, file, onChange }: { caseId: string; file: AnalyzedFile; onChange: () => void }) {
  const action = useAction()

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const state = form.get('state') === 'needs_review' ? 'needs_review' : 'reviewed'
    void action.run(async () => {
      await preparationApi.review(caseId, file, state, String(form.get('note') ?? ''))
      onChange()
    }, 'Document review saved.')
  }

  return <details className="phase-details">
    <summary>Review extracted information</summary>
    <p className="muted">Your review records whether you checked the extraction against the original.</p>
    <ActionFeedback action={action} />
    <form key={file.revision} className="form-stack workspace-editor" onSubmit={submit}>
      <label>Review status<select name="state" defaultValue={file.review === 'reviewed' ? 'reviewed' : 'needs_review'}>
        <option value="reviewed">Checked against original</option><option value="needs_review">Needs review</option>
      </select></label>
      <label>Review note <span className="optional-label">Optional</span><textarea name="note" rows={2} maxLength={2200} defaultValue={file.review_note} /></label>
      <button className="button button-outline button-small w-fit" type="submit" disabled={action.busy}>Save document review</button>
    </form>
  </details>
}

function ReadingPanel({ caseId, file, passageId, onChange }: {
  caseId: string; file: AnalyzedFile; passageId: string; onChange: () => void
}) {
  const load = useCallback((signal: AbortSignal) => phase2.document(caseId, file.id, signal), [caseId, file.id])
  const detail = useResource(load)
  const action = useAction()
  const [source, setSource] = useState(passageId)
  const view = useCitizenView()
  const [preview, setPreview] = useState(true)
  const [original, setOriginal] = useState('')
  const [originalError, setOriginalError] = useState(false)
  const [gemini, setGemini] = useState<DecoderResult>()
  const previewRef = useRef<HTMLDivElement>(null)
  const reading = file.reading
  const selectedSource = source || passageId
  const passage = detail.data?.passages.find(item => item.id === selectedSource)
  const pdf = file.mime_type === 'application/pdf'

  useEffect(() => {
    if (!pdf || !preview) return
    const controller = new AbortController()
    let url = ''
    void fetch(phase2.downloadUrl(caseId, file.id), { signal: controller.signal, cache: 'no-store' }).then(async response => {
      if (!response.ok) throw new Error('Could not open document')
      const bytes = await response.arrayBuffer()
      if (controller.signal.aborted) return
      url = URL.createObjectURL(new Blob([bytes], { type: 'application/pdf' }))
      setOriginal(url)
      setOriginalError(false)
    }).catch(() => { if (!controller.signal.aborted) setOriginalError(true) })
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url) }
  }, [caseId, file.id, pdf, preview])

  useEffect(() => {
    if (selectedSource && passage && preview) previewRef.current?.scrollIntoView({ block: 'nearest' })
  }, [preview, passage, selectedSource])

  function inspect(passage: string) {
    setSource(passage)
    setPreview(true)
  }

  return <CitizenSurface className="document-reading" title={reading.category} aside={<ViewSwitch {...view} />}>
    <p className="muted">{file.name} · {extractionLabel[file.extraction] ?? file.extraction}</p>
    <div className="cit-document-detail">
    <div className="cit-document-analysis">
    <h3>Document summary</h3>
    <p>{reading.summary}</p>
    {file.warnings.length > 0 && <ul className="phase-warnings">{file.warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul>}
    {file.extraction !== 'complete' && <button className="button button-outline button-small w-fit" disabled={action.busy} onClick={() => void action.run(async () => {
      await preparationApi.retryExtraction(caseId, file.id)
      onChange()
    }, 'Extraction retried. Check the current extraction status.')}>{action.busy ? 'Retrying…' : 'Retry extraction'}</button>}
    <ActionFeedback action={action} />
    {reading.findings.length > 0 && <><h3>Important extracted information</h3><dl className="document-facts">{(view.detailed ? reading.findings : reading.findings.slice(0, 5)).map((field, index) =>
      <div key={field.key + index}><dt>{field.label}</dt><dd>{field.value}
        {field.source.passage_id && <button type="button" className="text-link document-source" onClick={() => inspect(field.source.passage_id!)}>
          View {field.source.locator?.toLowerCase() ?? 'source passage'}</button>}</dd></div>,
    )}</dl>{!view.detailed && reading.findings.length > 5 && <button type="button" className="text-link" onClick={() => view.change(true)}>Show all extracted information</button>}</>}
    <dl className="document-facts reading-context">
      <div><dt>What it supports</dt><dd>{reading.supports}</dd></div>
      <div><dt>What this document does not establish</dt><dd>{reading.limits}</dd></div>
      {reading.missing.length > 0 && <div><dt>Missing or unclear</dt><dd>{reading.missing.join(', ')}</dd></div>}
      <div><dt>Recommended follow-up</dt><dd>{reading.follow_up}</dd></div>
    </dl>
    {view.detailed && detail.data?.can_use_gemini && <details className="phase-details">
      <summary>Fictional demo assistance</summary>
      <button type="button" className="button button-outline button-small" disabled={action.busy}
        onClick={() => void action.run(async () => setGemini(await phase2.decode(caseId, file.id, true)))}>Explain bundled fictional file with Gemini</button>
      {gemini && <><p>{gemini.mode === 'gemini' ? 'Gemini explanation' : 'Local scan'}</p>
        {gemini.notice && <p className="muted">{gemini.notice}</p>}<p>{gemini.summary}</p>
        <ul className="phase-findings">{gemini.findings.map((item, index) => <li key={index}>{item.explanation}
          <blockquote>{item.quote}</blockquote><button type="button" className="text-link" onClick={() => inspect(item.reference_id)}>View source passage</button>
        </li>)}</ul></>}
    </details>}
    <ReviewPanel key={file.id + file.revision} caseId={caseId} file={file} onChange={onChange} />
    </div>
    <details className="phase-details cit-document-preview" open={preview} onToggle={event => setPreview(event.currentTarget.open)}>
      <summary>Document preview and source passages</summary>
      {!detail.data ? <ResourceState label="source passages" error={detail.error} retry={detail.retry} /> : <>
        {file.mime_type.startsWith('image/') && preview && <img className="document-image" alt="Uploaded document"
          src={phase2.downloadUrl(caseId, file.id)} />}
        {pdf && preview && original && <iframe className="cit-pdf" title={'Original PDF: ' + file.name}
          src={original + '#page=' + (passage?.kind.toLowerCase() === 'page' ? passage.position : 1)} />}
        {pdf && preview && originalError && <p className="muted">Original preview unavailable. You can try downloading the file.</p>}
        {detail.data.passages.length > 0 ? <>
          <label>Source passage<select value={selectedSource || detail.data.passages[0].id} onChange={event => setSource(event.target.value)}>
            {detail.data.passages.map(item => <option key={item.id} value={item.id}>{item.kind} {item.position}{item.method === 'ocr' ? ' · OCR' : ''}</option>)}
          </select></label>
          {selectedSource && !passage && <p className="muted">This source link is out of date. Select a current passage.</p>}
          <div ref={previewRef} className="document-passage" tabIndex={0} aria-label="Extracted passage"><p className="description-text">{(passage ?? detail.data.passages[0]).text}</p></div>
        </> : <p className="muted">No readable text is available. Open the original or retry extraction.</p>}
      </>}
      <a className="text-link" href={phase2.downloadUrl(caseId, file.id)} download>Download original</a>
    </details>
    </div>
  </CitizenSurface>
}

function Passport({ library }: { library: Library }) {
  return <CitizenSurface title="Document readiness review">
    <p className="muted">Readiness reflects extraction, case relevance and review. Check the original before relying on any reading.</p>
    <div className="passport-table"><table><thead><tr>{['Document', 'Extraction and relevance', 'Information to check', 'Review'].map(label =>
      <th key={label} scope="col">{label}</th>)}</tr></thead>
      <tbody>{library.documents.map(file => {
        const linked = library.checklist.filter(item => item.sources.some(source => source.document_id === file.id))
        return <tr key={file.id}><th scope="row">{file.name}</th>
          <td>{extractionLabel[file.extraction] ?? file.extraction}<br />
            {linked.length ? <>Relevant · {linked.map(item => item.title).join(', ')}</> : 'Relevance uncertain'}</td>
          <td>{file.reading.findings.length > 0 && <>{Array.from(new Set(file.reading.findings.map(item => item.label))).slice(0, 3).join(', ')}<br /></>}
            {file.reading.missing.length ? file.reading.missing.join(', ') : file.reading.findings.length ? 'Review the original for completeness' : 'Readable case details needed'}</td>
          <td>{reviewLabel[file.review]}{file.review_note && <><br />{file.review_note}</>}</td></tr>
      })}</tbody></table></div>
  </CitizenSurface>
}

export function CitizenDocuments({ caseId }: { caseId: string }) {
  const load = useCallback((signal: AbortSignal) => preparationApi.documents(caseId, signal), [caseId])
  const result = useResource(load)
  const [search, setSearch] = useSearchParams()
  const view = useCitizenView()
  const [name, setName] = useState('')
  const [category, setCategory] = useState('')
  const [queue, setQueue] = useState<File[]>([])
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState({ sent: 0, index: 0, name: '' })
  const [failure, setFailure] = useState<string[]>([])
  const [success, setSuccess] = useState('')
  const [removing, setRemoving] = useState<AnalyzedFile>()
  const uploadLock = useRef(false)
  const removeAction = useAction()
  const data = result.data
  const visible = data?.documents.filter(file => (!category || file.reading.category === category) && file.name.toLocaleLowerCase().includes(name.trim().toLocaleLowerCase())) ?? []
  const categories = [...new Set(data?.documents.map(file => file.reading.category))].sort()
  const selection = visible.find(item => item.id === search.get('document')) ?? visible[0]
  const requirement = data?.checklist.find(item => item.key === search.get('requirement'))

  function queueFiles(items: File[]) {
    if (uploadLock.current) return
    setQueue(current => [...new Map([...current, ...items.filter(validDocument)].map(file => [
      file.name + ':' + file.size + ':' + file.lastModified, file,
    ])).values()])
    setFailure(items.filter(file => !validDocument(file)).map(file => file.name + ' — Choose a nonempty supported file within the upload limit.'))
    setSuccess('')
  }

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (uploadLock.current || !queue.length) return
    uploadLock.current = true
    setBusy(true)
    setFailure([])
    setSuccess('')
    const remaining: File[] = []
    const errors: string[] = []
    for (const [index, file] of queue.entries()) {
      setProgress({ name: file.name, sent: 0, index })
      try {
        await preparationApi.upload(caseId, file, sent => setProgress({ name: file.name, sent, index }))
      } catch (error) {
        remaining.push(file)
        errors.push(file.name + ' — ' + (error instanceof Error ? error.message : 'Upload failed.'))
      }
    }
    const count = queue.length - remaining.length
    if (count) {
      setSuccess(count === 1 ? 'Document uploaded.' : count + ' documents uploaded.')
      result.retry()
    }
    setFailure(errors)
    setQueue(remaining)
    setBusy(false)
    uploadLock.current = false
  }

  function remove() {
    if (!removing) return
    void removeAction.run(async () => {
      await phase2.deleteDocument(caseId, removing.id)
      setRemoving(undefined)
      if (selection?.id === removing.id) setSearch(current => {
        const next = new URLSearchParams(current)
        next.delete('document')
        next.delete('passage')
        return next
      })
      result.retry()
      setSuccess('Document removed.')
    })
  }

  return <div className="phase-stack">
    <section className="cit-surface document-upload" id="document-upload">
      <h2>Upload supporting documents</h2>
      {requirement && <p><strong>{requirement.title}</strong> · {requirement.instruction}</p>}
      <form className="form-stack" onSubmit={upload}>
        <div className="cit-drop-zone" onDragOver={event => event.preventDefault()} onDrop={event => {
          event.preventDefault()
          queueFiles(Array.from(event.dataTransfer.files))
        }}>
          <label>Choose or drop files<input type="file" multiple accept={acceptedDocuments} disabled={busy}
            onChange={event => { queueFiles(Array.from(event.target.files ?? [])); event.target.value = '' }} /></label>
          <p className="muted">PDF, DOCX, UTF-8 TXT, JPG or PNG.</p>
        </div>
        {queue.length > 0 && <ul className="cit-file-list" aria-label="Files selected for upload">{queue.map((file, index) => <li key={file.name + file.lastModified}>
          <FileText size={17} aria-hidden="true" /><span>{file.name}</span><button className="icon-button" type="button" disabled={busy}
            aria-label={'Remove ' + file.name + ' from upload'} onClick={() => setQueue(current => current.filter((_, i) => i !== index))}><X size={17} /></button>
        </li>)}</ul>}
        <button className="button button-primary w-fit" disabled={busy || !queue.length} type="submit"><Upload size={16} aria-hidden="true" />
          {busy ? 'Uploading…' : 'Upload files'}</button>
        {busy && <div role="status" className="cit-upload-progress"><p>{progress.index + 1} of {queue.length} · {progress.name} · {progress.sent === 1 ? 'Extracting text' : 'Transferring'}</p>
          <progress aria-label="Current file transfer" value={progress.sent} max={1} /></div>}
        {failure.length > 0 && <Feedback error><ul>{failure.map((message, index) => <li key={index}>{message}</li>)}</ul></Feedback>}
        {success && <Feedback>{success}</Feedback>}
      </form>
    </section>
    {!data ? <ResourceState label="document library" error={result.error} retry={result.retry} /> : data.documents.length ? <>
      <div className="cit-document-library">
        <CitizenSurface title="Document library">
          <div className="form-stack cit-document-filters"><label>Search files<input type="search" value={name} onChange={event => setName(event.target.value)} /></label>
            <label>Document type<select value={category} onChange={event => setCategory(event.target.value)}><option value="">All types</option>
              {categories.map(item => <option key={item}>{item}</option>)}</select></label></div>
          {visible.length === 0 && <p className="muted">No documents match these filters.</p>}
          <ul className="readiness-list">{visible.map(file => <li key={file.id}>
            <button type="button" className="phase-file-title" aria-pressed={selection?.id === file.id} onClick={() => setSearch(current => {
              const next = new URLSearchParams(current)
              next.set('document', file.id)
              next.delete('passage')
              return next
            }, { preventScrollReset: true })}>
              {file.mime_type.startsWith('image/') ? <FileImage size={17} aria-hidden="true" /> : <FileText size={17} aria-hidden="true" />}
              <span><strong>{file.name}</strong><small>{file.reading.category}</small>
                <CitizenStatus tone={file.extraction === 'complete' ? 'good' : 'attention'}>{extractionLabel[file.extraction] ?? file.extraction}</CitizenStatus></span>
            </button>
            {selection?.id === file.id && <div className="phase-actions document-file-actions">
              <a className="button button-outline button-small" href={phase2.downloadUrl(caseId, file.id)} download><Download size={15} aria-hidden="true" />Download</a>
              <button className="button button-outline button-small" type="button" onClick={() => setRemoving(file)}>Remove</button>
            </div>}
          </li>)}</ul>
        </CitizenSurface>
        {selection && <ReadingPanel key={selection.id + selection.revision + search.get('passage')} caseId={caseId} file={selection}
          passageId={search.get('document') === selection.id ? search.get('passage') ?? '' : ''} onChange={result.retry} />}
      </div>
      {view.detailed && <Passport library={data} />}
    </> : <section className="panel detail-panel"><h2>No case documents yet</h2><p className="muted">Upload a supporting record to view its extracted facts, source passages and readiness.</p></section>}
    <ActionDialog open={Boolean(removing)} title="Remove this document?" confirmLabel="Remove document" danger busy={removeAction.busy}
      error={removing ? removeAction.error : ''} onClose={() => setRemoving(undefined)} onConfirm={remove}>
      This permanently removes {removing?.name} and its extracted information from the case.
    </ActionDialog>
  </div>
}
