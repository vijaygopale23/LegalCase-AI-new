import { Download, FileText, Trash2, Upload } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, readableError } from '../api'
import type { PortalRole } from '../api'
import { CitizenDocuments } from '../preparation/documents'
import { useResource } from '../resources'
import { ActionDialog, EmptyState, Feedback, PageHeading, ResourceState } from '../ui'
import { evidenceKinds, phase2 } from './api'
import type { DecoderResult, DocumentSummary, EvidenceKind } from './api'

const statusLabel: Record<string, string> = {
  complete: 'Text extracted', partial: 'Partial extraction', unavailable: 'Extraction unavailable',
  empty: 'No text found', unprocessed: 'Extraction pending',
}

function DocumentPreview({ caseId, id, role, passageId }: { caseId: string; id: string; role: PortalRole; passageId?: string }) {
  const load = useCallback((signal: AbortSignal) => phase2.document(caseId, id, signal), [caseId, id])
  const { data, error, retry } = useResource(load)
  const [result, setResult] = useState<DecoderResult>()
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState('')
  useEffect(() => {
    if (data && passageId) document.getElementById('passage-' + passageId)?.scrollIntoView({ block: 'nearest' })
  }, [data, passageId])
  if (!data) return <ResourceState error={error} retry={retry} label="document text" />
  const references = new Map(data.passages.map((item) => [item.id, item]))

  async function explain(useGemini: boolean) {
    setBusy(true)
    setFailure('')
    try {
      setResult(await phase2.decode(caseId, id, useGemini))
    } catch (problem) {
      setFailure(readableError(problem))
    } finally {
      setBusy(false)
    }
  }

  return <section className="panel detail-panel phase-panel">
    <h2>{data.original_name}</h2>
    <p className="muted">{statusLabel[data.status] ?? data.status} · {data.passages.length} text passages</p>
    {data.warnings.length > 0 && <ul className="phase-warnings">{data.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>}
    {role === 'citizen' && data.passages.length > 0 && <div className="phase-actions">
      <button className="button button-outline" type="button" disabled={busy} onClick={() => explain(false)}>Explain locally</button>
      {data.can_use_gemini && <button className="button button-primary" type="button" disabled={busy} onClick={() => explain(true)}>Explain fictional demo with Gemini</button>}
      {busy && <span className="muted" role="status">Reading document…</span>}
    </div>}
    {failure && <Feedback error>{failure}</Feedback>}
    {result && <div className="phase-result">
      <h3>{result.mode === 'gemini' ? 'Gemini explanation' : 'Local document scan'}</h3>
      {result.notice && <Feedback>{result.notice}</Feedback>}
      <p>{result.summary}</p>
      {result.findings.length > 0 && <ul className="phase-findings">{result.findings.map((finding, index) => {
        const reference = references.get(finding.reference_id)
        return <li key={finding.reference_id + '-' + index}>
          <strong className="capitalize">{finding.kind}</strong>
          <p>{finding.explanation}</p>
          <blockquote>{finding.quote}</blockquote>
          {reference && <small className="muted">{reference.kind} {reference.position}{reference.method === 'ocr' ? ' · OCR' : ''}</small>}
        </li>
      })}</ul>}
    </div>}
    {data.passages.length > 0 && <details className="phase-details" open={passageId ? true : undefined}>
      <summary>Extracted text and source locations</summary>
      <ul className="phase-findings">{data.passages.map((item) => <li id={'passage-' + item.id} key={item.id}>
        <strong className="capitalize">{item.kind} {item.position}{item.method === 'ocr' ? ' · OCR' : ''}</strong>
        <p className="description-text">{item.text}</p>
      </li>)}</ul>
    </details>}
    <p className="muted">Check the original before relying on extracted text or explanations.</p>
  </section>
}

export function DocumentWorkspace({ caseId, role, canEdit }: { caseId: string; role: PortalRole; canEdit: boolean }) {
  const [search] = useSearchParams()
  const load = useCallback((signal: AbortSignal) => phase2.documents(caseId, signal), [caseId])
  const { data, error, retry, setData } = useResource(load)
  const [selected, setSelected] = useState(search.get('document') ?? '')
  const [removing, setRemoving] = useState<DocumentSummary>()
  const [dialogError, setDialogError] = useState('')
  const [errorMessage, setErrorMessage] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const target = event.currentTarget
    const fields = new FormData(target)
    const file = fields.get('document')
    if (!(file instanceof File) || file.size === 0) return
    setBusy(true)
    setNotice('')
    setErrorMessage('')
    try {
      const item = await phase2.upload(caseId, file, fields.get('kind') as EvidenceKind)
      setData((documents) => [item, ...(documents ?? [])])
      setSelected(item.id)
      setNotice('Document uploaded.')
      target.reset()
    } catch (problem) {
      setErrorMessage(readableError(problem))
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    if (!removing) return
    setBusy(true)
    setDialogError('')
    try {
      await phase2.deleteDocument(caseId, removing.id)
      setData((rows) => rows?.filter((item) => item.id !== removing.id))
      if (selected === removing.id) setSelected('')
      setRemoving(undefined)
      setNotice('Document deleted.')
    } catch (problem) {
      setDialogError(readableError(problem))
    } finally {
      setBusy(false)
    }
  }

  return <div className="phase-stack">
    {notice && <Feedback>{notice}</Feedback>}
    {errorMessage && <Feedback error>{errorMessage}</Feedback>}
    {canEdit && <section className="panel detail-panel">
      <h2>Upload a document</h2>
      <p className="muted">PDF, DOCX, UTF-8 TXT, JPG or PNG. Use fictional sample documents for this prototype.</p>
      <form className="form-stack phase-upload" onSubmit={upload}>
        <div className="form-columns">
          <label>Document file<input type="file" name="document" accept=".pdf,.docx,.txt,.jpg,.jpeg,.png" required /></label>
          <label>Evidence type<select name="kind" defaultValue="other">{Object.entries(evidenceKinds).map(([kind, label]) => <option key={kind} value={kind}>{label}</option>)}</select></label>
        </div>
        <button className="button button-primary w-fit" type="submit" disabled={busy || !data}><Upload size={16} aria-hidden="true" />{busy ? 'Please wait…' : 'Upload document'}</button>
      </form>
    </section>}
    <section className="panel list-panel">
      <div className="list-heading"><h2>Case documents</h2></div>
      {!data ? <ResourceState error={error} retry={retry} label="documents" /> : data.length ?
        <ul className="phase-documents">{data.map((item) => <li key={item.id}>
          <button className="phase-file-title" aria-pressed={selected === item.id} onClick={() => setSelected(item.id)}>
            <FileText size={18} aria-hidden="true" /><span><strong>{item.original_name}</strong>
              <small>{evidenceKinds[item.evidence_kind] ?? item.evidence_kind} · {statusLabel[item.status] ?? item.status}</small></span>
          </button>
          <div className="phase-actions">
            <a className="button button-outline button-small" href={phase2.downloadUrl(caseId, item.id)} download><Download size={15} aria-hidden="true" />Download</a>
            {canEdit && <button className="button button-outline button-small button-danger-text" disabled={busy} aria-label={'Delete ' + item.original_name} type="button" onClick={() => { setRemoving(item); setDialogError('') }}><Trash2 size={15} aria-hidden="true" /> Delete</button>}
          </div>
        </li>)}</ul> : <EmptyState icon={FileText} title="No documents yet" description={canEdit ? 'Upload a file to read its extracted text.' : 'Uploaded files you can view will appear here.'} />}
    </section>
    {selected && <DocumentPreview key={selected} caseId={caseId} id={selected} role={role} passageId={selected === search.get('document') ? search.get('passage') ?? undefined : undefined} />}
    <ActionDialog open={Boolean(removing)} title="Delete this document?" confirmLabel="Delete document" danger busy={busy} error={dialogError} onClose={() => setRemoving(undefined)} onConfirm={remove}>
      This permanently removes “{removing?.original_name}” from the case.
    </ActionDialog>
  </div>
}

export function DocumentDecoder() {
  const { data, error, retry } = useResource(api.cases)
  const [selected, setSelected] = useState('')
  const owned = data?.filter((item) => item.can_edit) ?? []
  const active = owned.find((item) => item.id === selected) ?? owned[0]

  return <>
    <PageHeading title="Document Decoder" description="Read document text in its original order and review explanations with source locations." />
    {!data ? <ResourceState error={error} retry={retry} label="cases" /> : active ? <>
      <div className="panel detail-panel form-stack phase-panel">
        <label>Choose a case<select value={active.id} onChange={(event) => setSelected(event.target.value)}>{owned.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
      </div>
      <CitizenDocuments key={active.id} caseId={active.id} />
    </> : <div className="panel"><EmptyState icon={FileText} title="Create a case first" description="Add documents inside a case to use the decoder." /></div>}
  </>
}
