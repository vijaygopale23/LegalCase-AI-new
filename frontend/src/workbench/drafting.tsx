import { ArrowRight, Download, FileText } from 'lucide-react'
import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import type { CaseRecord, PortalRole } from '../api'
import { useResource } from '../resources'
import { PageHeading, ResourceState, formatDate } from '../ui'
import { work } from './api'
import type { DraftDetail } from './api'
import { ActionFeedback, Badge, useAction } from './common'

const citizenTypes = [
  ['complaint', 'Formal complaint letter'], ['refund_request', 'Security deposit refund request'],
  ['grievance', 'Grievance letter'], ['preliminary_report', 'Preliminary case report'],
]
const advocateTypes = [
  ['notice', 'Legal notice'], ['reply', 'Reply to a legal notice'], ['case_brief', 'Case brief'],
  ['client_report', 'Client report'], ['analysis_report', 'Case analysis report'],
]

function Editor({ draft, update, close, legacyOnly }: { draft: DraftDetail; update: (draft: DraftDetail) => void; close: () => void; legacyOnly: boolean }) {
  const [title, setTitle] = useState(draft.title)
  const [body, setBody] = useState(draft.body)
  const [reviewed, setReviewed] = useState(false)
  const action = useAction()
  const changed = title !== draft.title || body !== draft.body

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void action.run(async () => update(await work.saveDraft(draft.id, draft.revision, title, body)), 'Revision saved.')
  }

  return <section className="panel detail-panel"><div className="workspace-title"><h2>Edit draft</h2><Badge status={draft.approved ? 'approved' : 'draft'} /></div>
    <ActionFeedback action={action} />
    {draft.investigation_changed && <p className="muted">The investigation has changed since this report was generated. Review the current findings before using this revision.</p>}
    <form onSubmit={save} className="form-stack workspace-editor">
      <label>Document title<input value={title} onChange={(event) => setTitle(event.target.value)} maxLength={140} required /></label>
      <label>Draft text<textarea value={body} onChange={(event) => setBody(event.target.value)} rows={16} maxLength={30000} required /></label>
      <div className="phase-actions"><button className="button button-primary" disabled={action.busy || !changed} type="submit">Save revision</button>
        <button className="button button-outline" type="button" onClick={close}>Close editor</button></div>
    </form>
    <details className="phase-details"><summary>Print preview</summary><article className="document-preview">
      <h3>{title}</h3><p>{body}</p>
    </article></details>
    {!legacyOnly && <details className="phase-details"><summary>Revision history</summary>
      {draft.history.length ? <ol className="phase-findings">{draft.history.map((revision) => <li key={revision.number}>
        <details><summary>Revision {revision.number} · {formatDate(revision.created_at)}{revision.approved ? ' · Approved' : ''}</summary>
          <h3>{revision.title}</h3><p className="description-text">{revision.body}</p>
          {revision.number !== draft.revision && <button className="button button-outline button-small" type="button" onClick={() => {
            setTitle(revision.title); setBody(revision.body); setReviewed(false)
          }}>Load into editor</button>}
        </details>
      </li>)}</ol> : <p className="muted">Save the draft to start revision history.</p>}
    </details>}
    {draft.approved && !changed ? <div className="phase-actions" aria-label="Document downloads">
      <a className="button button-outline" href={work.exportUrl(draft.id, 'pdf')} download><Download size={16} aria-hidden="true" />Export PDF</a>
      <a className="button button-outline" href={work.exportUrl(draft.id, 'docx')} download><Download size={16} aria-hidden="true" />Export DOCX</a>
    </div> : <div className="workspace-editor"><p className="muted">Review all facts, placeholders, source citations and applicability before approval. The app saves and exports documents for you to use.</p>
      <label className="phase-check workspace-review"><input type="checkbox" checked={reviewed && !changed} disabled={changed || action.busy || !draft.revision}
        onChange={(event) => setReviewed(event.target.checked)} />I reviewed this saved revision.</label>
      <button className="button button-outline" type="button" disabled={!reviewed || changed || action.busy}
        onClick={() => void action.run(async () => update(await work.approve(draft.id, draft.revision)), 'Draft approved.')}>Approve for export</button>
    </div>}
  </section>
}

export function DraftStudio({ role, caseId, legacyOnly = false }: { role: PortalRole; caseId?: string; legacyOnly?: boolean }) {
  const [params] = useSearchParams()
  const cases = useResource(api.cases)
  const load = useCallback((signal: AbortSignal) => work.drafts(signal, caseId), [caseId])
  const { data, setData, error, retry } = useResource(load)
  const [selected, setSelected] = useState(caseId ?? '')
  const [opened, setOpened] = useState<DraftDetail>()
  const action = useAction()
  const types = role === 'citizen' ? citizenTypes : advocateTypes
  const requestedType = role === 'citizen' && types.some(([key]) => key === params.get('kind')) ? params.get('kind') ?? undefined : undefined
  const eligible = role === 'citizen' ? cases.data?.filter((item) => item.can_edit) : cases.data
  const active = eligible?.find((item) => item.id === selected) ?? eligible?.[0]
  const heading = role === 'citizen' ? 'Complaint generator' : 'Drafting Studio'
  const savedRows = legacyOnly ? data?.filter(item => !item.studio) : data

  function remember(result: DraftDetail) {
    setOpened(result)
    setData((rows) => [result, ...(rows ?? []).filter((item) => item.id !== result.id)])
  }

  function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const id = caseId || active?.id
    const kind = String(new FormData(event.currentTarget).get('kind'))
    if (!id) return
    void action.run(async () => remember(await work.generate(id, kind)), 'Draft created. Review and edit before export.')
  }

  return <div className="phase-stack">
    {!legacyOnly && (caseId ? <div className="page-heading"><div><h2>{heading}</h2></div></div> :
      <PageHeading title={heading} description="Generate, review, and export documents from case material." />)}
    <ActionFeedback action={action} />
    {!legacyOnly && <section className="panel detail-panel"><h2>Generate a document</h2>
      <p className="muted">Templates use source-linked case information and leave placeholders for incomplete details.</p>
      {!caseId && !cases.data ? <ResourceState error={cases.error} retry={cases.retry} label="cases" /> :
        (caseId || active) ? <form className="form-stack workspace-editor" onSubmit={create}>
          <div className="form-columns">{!caseId && <label>Case<select aria-label="Case" value={active?.id ?? ''} onChange={(event) => setSelected(event.target.value)}>
            {eligible?.map((item: CaseRecord) => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>}
            <label>Document type<select name="kind" defaultValue={requestedType}>{types.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
          </div><button className="button button-primary w-fit" type="submit" disabled={action.busy}>Generate draft <ArrowRight size={16} aria-hidden="true" /></button>
        </form> : <p className="muted workspace-empty">Create a case to start drafting.</p>}
    </section>}
    <section className="panel detail-panel"><h2>Saved drafts</h2>
      {!savedRows ? <ResourceState error={error} retry={retry} label="drafts" /> : savedRows.length ?
        <ul className="phase-findings">{savedRows.map((item) => <li className="workspace-title" key={item.id}>
          <button className="text-link" onClick={() => void action.run(async () => setOpened(await work.draft(item.id)))} disabled={action.busy}>
            <FileText size={17} aria-hidden="true" />{item.title}
          </button><div className="phase-actions"><Badge status={item.approved ? 'approved' : 'draft'} />
            {item.investigation_changed && <Badge status="Investigation changed" />}
            {!legacyOnly && <span className="muted">Revision {item.revision}</span>}</div>
        </li>)}</ul> : <p className="muted workspace-empty">No saved drafts yet.</p>}
    </section>
    {opened && <Editor key={opened.id + '-' + opened.revision} draft={opened} update={remember} close={() => setOpened(undefined)} legacyOnly={legacyOnly} />}
  </div>
}

export function DashboardActivity({ role }: { role: PortalRole }) {
  const invitations = useResource(work.inbox)
  const drafts = useResource(work.drafts)
  return <section className="panel planned-links" aria-label="Collaboration and drafting">
    <Link to="/advocate/client-requests"><ArrowRight size={18} aria-hidden="true" /><span><strong>Pending invitations</strong>
      <small>{invitations.data ? invitations.data.filter((item) => item.status === 'pending').length + ' awaiting response' : invitations.error || 'Loading invitations…'}</small></span>
      <ArrowRight size={17} aria-hidden="true" /></Link>
    <Link to={'/' + role + '/drafting'}><FileText size={18} aria-hidden="true" /><span><strong>Recent drafts</strong>
      <small>{drafts.data ? drafts.data[0]?.title ?? 'No drafts yet' : drafts.error || 'Loading drafts…'}</small></span><ArrowRight size={17} aria-hidden="true" /></Link>
  </section>
}
