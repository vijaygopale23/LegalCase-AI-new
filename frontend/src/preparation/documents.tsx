import { Download, FileText, Upload } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { phase2 } from '../phase2/api'
import type { DecoderResult } from '../phase2/api'
import { useResource } from '../resources'
import { ActionDialog, Feedback, ResourceState } from '../ui'
import { ActionFeedback, SourceList, useAction } from '../workbench/common'
import { preparationApi } from './api'
import type { AnalyzedFile, Library } from './api'
import './styles.css'

const extractionLabel: Record<string, string> = {
  complete: 'Successfully extracted', partial: 'Extraction incomplete', unavailable: 'Extraction unavailable',
  empty: 'No readable text', unprocessed: 'Extraction pending',
}
const reviewLabel = { reviewed: 'Reviewed by you', unreviewed: 'Awaiting review', needs_review: 'Needs review', changed: 'Source changed since your review' }
const crossLabel = { consistent: 'Consistent information', potential_conflict: 'Potential conflict', uncertain: 'Needs clarification', context: 'Related records', missing: 'Missing information' }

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
  const [preview, setPreview] = useState(Boolean(passageId))
  const [gemini, setGemini] = useState<DecoderResult>()
  const previewRef = useRef<HTMLDivElement>(null)
  const reading = file.reading
  const selectedSource = source || passageId
  const passage = detail.data?.passages.find(item => item.id === selectedSource)

  useEffect(() => {
    if (selectedSource && passage && preview) previewRef.current?.scrollIntoView({ block: 'nearest' })
  }, [preview, passage, selectedSource])

  function inspect(passage: string) {
    setSource(passage)
    setPreview(true)
  }

  return <section className="panel detail-panel document-reading">
    <h2>{reading.category}</h2><p className="muted">{file.name} · {extractionLabel[file.extraction] ?? file.extraction} · Local analysis</p>
    <p>{reading.summary}</p>
    {file.warnings.length > 0 && <ul className="phase-warnings">{file.warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul>}
    {file.extraction !== 'complete' && <button className="button button-outline button-small w-fit" disabled={action.busy} onClick={() => void action.run(async () => {
      await preparationApi.retryExtraction(caseId, file.id)
      onChange()
    }, 'Extraction retried. Check the current extraction status.')}>{action.busy ? 'Retrying…' : 'Retry extraction'}</button>}
    <ActionFeedback action={action} />
    {reading.findings.length > 0 && <><h3>Extracted information</h3><dl className="document-facts">{reading.findings.map((field, index) =>
      <div key={field.key + index}><dt>{field.label}</dt><dd>{field.value}
        {field.source.passage_id && <button type="button" className="text-link document-source" onClick={() => inspect(field.source.passage_id!)}>
          View {field.source.locator?.toLowerCase() ?? 'source passage'}</button>}</dd></div>,
    )}</dl></>}
    <dl className="document-facts reading-context">
      <div><dt>What it supports</dt><dd>{reading.supports}</dd></div>
      <div><dt>What remains uncertain</dt><dd>{reading.limits}</dd></div>
      {reading.missing.length > 0 && <div><dt>Missing or unclear</dt><dd>{reading.missing.join(', ')}</dd></div>}
      <div><dt>Recommended follow-up</dt><dd>{reading.follow_up}</dd></div>
    </dl>
    {detail.data?.can_use_gemini && <details className="phase-details">
      <summary>Fictional demo assistance</summary>
      <button type="button" className="button button-outline button-small" disabled={action.busy}
        onClick={() => void action.run(async () => setGemini(await phase2.decode(caseId, file.id, true)))}>Explain bundled fictional file with Gemini</button>
      {gemini && <><p>{gemini.mode === 'gemini' ? 'Gemini explanation' : 'Local scan'}</p>
        {gemini.notice && <p className="muted">{gemini.notice}</p>}<p>{gemini.summary}</p>
        <ul className="phase-findings">{gemini.findings.map((item, index) => <li key={index}>{item.explanation}
          <blockquote>{item.quote}</blockquote><button type="button" className="text-link" onClick={() => inspect(item.reference_id)}>View source passage</button>
        </li>)}</ul></>}
    </details>}
    <details className="phase-details" open={preview} onToggle={event => setPreview(event.currentTarget.open)}>
      <summary>Document preview and original passages</summary>
      {!detail.data ? <ResourceState label="source passages" error={detail.error} retry={detail.retry} /> : <>
        {file.mime_type.startsWith('image/') && preview && <img className="document-image" alt="Uploaded document"
          src={phase2.downloadUrl(caseId, file.id)} />}
        {detail.data.passages.length > 0 ? <>
          <label>Source passage<select value={selectedSource || detail.data.passages[0].id} onChange={event => setSource(event.target.value)}>
            {detail.data.passages.map(item => <option key={item.id} value={item.id}>{item.kind} {item.position}{item.method === 'ocr' ? ' · OCR' : ''}</option>)}
          </select></label>
          {selectedSource && !passage && <p className="muted">This source link is out of date. Select a current passage.</p>}
          <div ref={previewRef} className="document-passage"><p className="description-text">{(passage ?? detail.data.passages[0]).text}</p></div>
        </> : <p className="muted">No readable text is available. Open the original or retry extraction.</p>}
      </>}
      <a className="text-link" href={phase2.downloadUrl(caseId, file.id)} download>Download original</a>
    </details>
    <ReviewPanel key={file.id + file.revision} caseId={caseId} file={file} onChange={onChange} />
  </section>
}

function Passport({ library }: { library: Library }) {
  return <section className="panel detail-panel"><h2>Evidence Readiness Passport</h2>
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
  </section>
}

export function CitizenDocuments({ caseId }: { caseId: string }) {
  const load = useCallback((signal: AbortSignal) => preparationApi.documents(caseId, signal), [caseId])
  const result = useResource(load)
  const [search, setSearch] = useSearchParams()
  const [queue, setQueue] = useState<File[]>([])
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState({ sent: 0, index: 0, name: '' })
  const [failure, setFailure] = useState<string[]>([])
  const [success, setSuccess] = useState('')
  const [removing, setRemoving] = useState<AnalyzedFile>()
  const uploadLock = useRef(false)
  const removeAction = useAction()
  const data = result.data
  const selection = data?.documents.find(item => item.id === search.get('document')) ?? data?.documents[0]
  const requirement = data?.checklist.find(item => item.key === search.get('requirement'))

  function queueFiles(items: File[]) {
    if (uploadLock.current) return
    setQueue(items)
    setFailure([])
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
      if (selection?.id === removing.id) setSearch({})
      result.retry()
      setSuccess('Document removed.')
    })
  }

  return <div className="phase-stack">
    <section className="panel detail-panel document-upload" id="document-upload">
      <h2>Upload supporting documents</h2>
      {requirement && <p><strong>{requirement.title}</strong> · {requirement.instruction}</p>}
      <form className="form-stack" onSubmit={upload}>
        <div className="document-drop" onDragOver={event => event.preventDefault()} onDrop={event => {
          event.preventDefault()
          queueFiles(Array.from(event.dataTransfer.files))
        }}>
          <label>Choose or drop files<input type="file" multiple accept=".pdf,.docx,.txt,.jpg,.jpeg,.png" disabled={busy}
            onChange={event => { queueFiles(Array.from(event.target.files ?? [])); event.target.value = '' }} /></label>
          <p className="muted">PDF, DOCX, UTF-8 TXT, JPG or PNG.</p>
        </div>
        {queue.length > 0 && <ul aria-label="Files selected for upload">{queue.map((file, index) => <li key={index}>{file.name}</li>)}</ul>}
        <button className="button button-primary w-fit" disabled={busy || !queue.length} type="submit"><Upload size={16} aria-hidden="true" />
          {busy ? 'Uploading…' : failure.length ? 'Retry failed uploads' : 'Upload files'}</button>
        {busy && <div role="status"><p>{progress.index + 1} of {queue.length} · {progress.name} · {progress.sent === 1 ? 'Extracting text' : 'Transferring'}</p>
          <progress aria-label="Current file transfer" value={progress.sent} max={1} /></div>}
        {failure.length > 0 && <Feedback error><ul>{failure.map((message, index) => <li key={index}>{message}</li>)}</ul></Feedback>}
        {success && <Feedback>{success}</Feedback>}
      </form>
    </section>
    {!data ? <ResourceState label="document library" error={result.error} retry={result.retry} /> : data.documents.length ? <>
      <div className="document-library">
        <section className="panel detail-panel"><h2>Document library</h2>
          <ul className="readiness-list">{data.documents.map(file => <li key={file.id}>
            <button type="button" className="phase-file-title" aria-pressed={selection?.id === file.id} onClick={() => setSearch({ document: file.id })}>
              <FileText size={17} aria-hidden="true" /><span><strong>{file.name}</strong><small>{file.reading.category}</small></span>
            </button>
            {selection?.id === file.id && <div className="phase-actions document-file-actions">
              <a className="button button-outline button-small" href={phase2.downloadUrl(caseId, file.id)} download><Download size={15} aria-hidden="true" />Download</a>
              <button className="button button-outline button-small" type="button" onClick={() => setRemoving(file)}>Remove</button>
            </div>}
          </li>)}</ul>
        </section>
        {selection && <ReadingPanel key={selection.id + selection.revision + search.get('passage')} caseId={caseId} file={selection}
          passageId={search.get('document') === selection.id ? search.get('passage') ?? '' : ''} onChange={result.retry} />}
      </div>
      {data.documents.length > 1 && <section className="panel detail-panel"><h2>Important Findings Across Documents</h2>
        {data.findings.length ? <ul className="readiness-list">{data.findings.map((finding, index) => <li key={index}>
          <strong>{finding.label}</strong><p className="muted">{crossLabel[finding.state]}</p><p>{finding.detail}</p>
          {finding.sources.length > 0 && <SourceList items={finding.sources} caseId={caseId} role="citizen" />}
        </li>)}</ul> : <p className="muted">No comparable cross-document findings are available from the extracted text.</p>}
      </section>}
      <Passport library={data} />
    </> : <section className="panel detail-panel"><h2>No case documents yet</h2><p className="muted">Upload a supporting record to view its extracted facts, source passages and readiness.</p></section>}
    <ActionDialog open={Boolean(removing)} title="Remove this document?" confirmLabel="Remove document" danger busy={removeAction.busy}
      error={removing ? removeAction.error : ''} onClose={() => setRemoving(undefined)} onConfirm={remove}>
      This permanently removes {removing?.name} and its extracted information from the case.
    </ActionDialog>
  </div>
}
