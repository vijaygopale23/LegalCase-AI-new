import { Copy, FileText, RotateCcw } from 'lucide-react'
import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import type { PortalRole } from '../api'
import { phase2, evidenceKinds } from '../phase2/api'
import type { EvidenceKind } from '../phase2/api'
import { useResource } from '../resources'
import { useSession } from '../session'
import { ActionDialog, ResourceState, formatDate } from '../ui'
import { work } from './api'
import type { EvidenceRequest, Invitation, Thread } from './api'
import { ActionFeedback, Badge, useAction } from './common'

export function SharePanel({ caseId }: { caseId: string }) {
  const loadInvites = useCallback((signal: AbortSignal) => work.invitations(caseId, signal), [caseId])
  const loadDocuments = useCallback((signal: AbortSignal) => phase2.documents(caseId, signal), [caseId])
  const invitations = useResource(loadInvites)
  const documents = useResource(loadDocuments)
  const action = useAction()
  const [link, setLink] = useState('')
  const [revoking, setRevoking] = useState<Invitation>()

  function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const fields = new FormData(form)
    void action.run(async () => {
      const result = await work.invite(caseId, {
        email: String(fields.get('email')), hours: Number(fields.get('hours')),
        description: fields.has('description'), interview: fields.has('interview'),
        messages: fields.has('messages'), evidence_requests: fields.has('evidence_requests'),
        document_ids: fields.getAll('document').map(String),
      })
      invitations.setData((rows) => [result, ...(rows ?? [])])
      setLink(window.location.origin + '/advocate/shared#invite=' + result.token)
      form.reset()
    }, 'Invitation created.')
  }

  function revoke() {
    if (!revoking) return
    const row = revoking
    void action.run(async () => {
      await work.revoke(caseId, row.id)
      invitations.setData((rows) => rows?.map((item) => item.id === row.id ? { ...item, status: 'revoked' } : item))
      if (row.token && link.endsWith(row.token)) setLink('')
      setRevoking(undefined)
    }, 'Access revoked.')
  }

  return <div className="phase-stack">
    {!revoking && <ActionFeedback action={action} />}
    <section className="panel detail-panel"><h2>Invite a verified advocate</h2>
      <p className="muted">The advocate will see the case title, category, and status. Choose any additional information or collaboration actions below.</p>
      <form className="form-stack workspace-editor" onSubmit={create}>
        <div className="form-columns"><label>Advocate email<input type="email" name="email" required /></label>
          <label>Invitation expires<select name="hours" defaultValue="48"><option value="24">In 24 hours</option><option value="48">In 48 hours</option><option value="168">In 7 days</option></select></label></div>
        <fieldset className="workspace-options"><legend>Information and actions</legend>
          <label><input type="checkbox" name="description" /> Case description</label>
          <label><input type="checkbox" name="interview" /> Interview history</label>
          <label><input type="checkbox" name="messages" /> Private case messages</label>
          <label><input type="checkbox" name="evidence_requests" /> Evidence requests and responses</label>
        </fieldset>
        <fieldset className="workspace-options"><legend>Documents to share</legend>
          {!documents.data ? <ResourceState error={documents.error} retry={documents.retry} label="documents" /> :
            documents.data.length ? documents.data.map((item) => <label key={item.id}><input type="checkbox" name="document" value={item.id} />{item.original_name}</label>) :
              <p className="muted">There are no uploaded documents yet.</p>}
        </fieldset>
        <button className="button button-primary w-fit" disabled={action.busy} type="submit">Create invitation</button>
      </form>
      {link && <div className="workspace-editor form-stack">
        <p>Share this single-use link directly with the recipient. Copy it now to keep it.</p>
        <label>Invitation link<input readOnly value={link} onFocus={(event) => event.currentTarget.select()} /></label>
        <button type="button" className="button button-outline w-fit" onClick={() => void action.run(async () => navigator.clipboard.writeText(link), 'Link copied.')}><Copy size={16} aria-hidden="true" />Copy link</button>
      </div>}
    </section>
    <section className="panel detail-panel"><h2>Sent invitations</h2>
      {!invitations.data ? <ResourceState error={invitations.error} retry={invitations.retry} label="invitations" /> :
        invitations.data.length ? <ul className="phase-findings">{invitations.data.map((item) => <li className="workspace-title" key={item.id}>
          <div><strong>{item.email}</strong><p className="muted">Link expires {formatDate(item.expires_at)}</p></div>
          <div className="phase-actions"><Badge status={item.status} />{['pending', 'accepted'].includes(item.status) &&
            <button className="button button-outline button-small" onClick={() => setRevoking(item)}>Revoke</button>}</div>
        </li>)}</ul> : <p className="muted workspace-empty">You have sent no invitations for this case.</p>}
    </section>
    <ActionDialog title="Revoke this invitation?" open={Boolean(revoking)} confirmLabel="Revoke access" danger busy={action.busy}
      error={action.error} onClose={() => setRevoking(undefined)} onConfirm={revoke}>The recipient will lose future access through this invitation.</ActionDialog>
  </div>
}

export function InvitationInbox({ onChange }: { onChange: () => void }) {
  const result = useResource(work.inbox)
  const location = useLocation()
  const navigate = useNavigate()
  const { account } = useSession()
  const [token, setToken] = useState(() => new URLSearchParams(location.hash.slice(1)).get('invite') ?? '')
  const action = useAction()
  const allowed = account?.verification_status === 'verified'

  function decide(decision: 'accept' | 'decline') {
    void action.run(async () => {
      const value = await work.decision(token.trim(), decision)
      result.setData((rows) => rows?.map((item) => item.id === value.id ? value : item) ?? [value])
      setToken('')
      onChange()
      if (location.hash) navigate(location.pathname, { replace: true })
    }, decision === 'accept' ? 'Case access granted.' : 'Invitation declined.')
  }

  return <section className="panel detail-panel workspace-editor"><h2>Case invitations</h2>
    <ActionFeedback action={action} />
    {!allowed && <p className="muted">Manual advocate verification is required to respond to an invitation.</p>}
    {!result.data ? <ResourceState error={result.error} retry={result.retry} label="invitations" /> : result.data.length ?
      <ul className="phase-findings">{result.data.map((item) => <li key={item.id} className="workspace-title">
        <div>{item.status === 'accepted' ?
          <Link className="text-link" to={'/advocate/cases/' + item.case_id}>{item.case_title}</Link> : <strong>{item.case_title}</strong>}
          <p className="muted">Link expires {formatDate(item.expires_at)}</p></div><Badge status={item.status} />
      </li>)}</ul> : <p className="muted workspace-empty">No invitations for your account.</p>}
    {allowed && <form className="form-stack workspace-editor" onSubmit={(event) => { event.preventDefault(); decide('accept') }}>
      <label>Invitation token<input value={token} onChange={(event) => {
        const value = event.target.value
        const marker = value.indexOf('#invite=')
        setToken(marker >= 0 ? value.slice(marker + 8) : value)
      }} required autoComplete="off" placeholder="Paste the invitation link or token" /></label>
      <div className="phase-actions"><button className="button button-primary" disabled={action.busy || !token.trim()} type="submit">Accept invitation</button>
        <button className="button button-outline" disabled={action.busy || !token.trim()} type="button" onClick={() => decide('decline')}>Decline</button></div>
    </form>}
  </section>
}

function Reply({ item, caseId, threadId, onReply }: {
  item: EvidenceRequest; caseId: string; threadId: string; onReply: (result: EvidenceRequest) => void
}) {
  const docsLoader = useCallback((signal: AbortSignal) => phase2.documents(caseId, signal), [caseId])
  const docs = useResource(docsLoader)
  const action = useAction()
  const [uploaded, setUploaded] = useState('')

  function respond(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    void action.run(async () => {
      const file = form.get('file')
      let id = uploaded || String(form.get('document') ?? '')
      if (!uploaded && file instanceof File && file.size > 0) {
        const created = await phase2.upload(caseId, file, form.get('kind') as EvidenceKind)
        id = created.id
        setUploaded(id)
      }
      onReply(await work.respond(caseId, threadId, item.id, String(form.get('response')), id || null))
    }, 'Response recorded.')
  }

  return <form className="form-stack workspace-editor" onSubmit={respond}>
    <ActionFeedback action={action} />
    <label>Response<textarea name="response" required maxLength={5000} rows={3} /></label>
    <label>Attach an existing case document<select name="document" disabled={Boolean(uploaded)}><option value="">No existing attachment</option>
      {docs.data?.map((document) => <option key={document.id} value={document.id}>{document.original_name}</option>)}</select></label>
    <div className="form-columns"><label>Or upload requested evidence<input name="file" type="file" accept=".pdf,.docx,.txt,.jpg,.jpeg,.png" disabled={Boolean(uploaded)} /></label>
      <label>Evidence type<select name="kind" defaultValue="other">{Object.entries(evidenceKinds).map(([kind, label]) => <option key={kind} value={kind}>{label}</option>)}</select></label></div>
    <p className="muted">Sending this response shares the chosen attachment with this advocate.</p>
    <button className="button button-primary w-fit" disabled={action.busy} type="submit">Send evidence response</button>
  </form>
}

function Conversation({ caseId, lane, role, area }: { caseId: string; lane: Thread; role: PortalRole; area: 'messages' | 'requests' }) {
  const { account } = useSession()
  const loadMessages = useCallback((signal: AbortSignal) => area === 'messages' ? work.messages(caseId, lane.id, signal) : Promise.resolve([]), [area, caseId, lane.id])
  const loadRequests = useCallback((signal: AbortSignal) => area === 'requests' ? work.requests(caseId, lane.id, signal) : Promise.resolve([]), [area, caseId, lane.id])
  const messages = useResource(loadMessages)
  const requests = useResource(loadRequests)
  const action = useAction()
  const base = '/' + role + '/cases/' + caseId
  const active = area === 'messages' ? messages : requests

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const body = String(new FormData(form).get('body'))
    void action.run(async () => {
      if (area === 'messages') {
        const sent = await work.send(caseId, lane.id, body)
        messages.setData((rows) => [...(rows ?? []), sent])
      } else {
        const sent = await work.ask(caseId, lane.id, body)
        requests.setData((rows) => [sent, ...(rows ?? [])])
      }
      form.reset()
    }, area === 'messages' ? 'Message sent.' : 'Evidence request sent.')
  }

  return <div className="workspace-editor">
    <button className="button button-outline button-small" onClick={active.retry}><RotateCcw size={15} aria-hidden="true" />Refresh</button>
    <ActionFeedback action={action} />
    {!active.data ? <ResourceState error={active.error} retry={active.retry} label={area} /> :
      area === 'messages' ? messages.data?.length ? <ul className="phase-findings">{messages.data.map((item) => <li key={item.id}>
        <strong>{item.sender_id === account?.id ? 'You' : lane.name}</strong> <span className="muted">· {formatDate(item.created_at)}</span>
        <p className="description-text">{item.body}</p>
      </li>)}</ul> : <p className="muted workspace-empty">No messages in this conversation yet.</p> :
        requests.data?.length ? <ul className="phase-findings">{requests.data.map((item) => <li key={item.id}>
          <div className="workspace-title"><strong>{item.description}</strong><Badge status={item.status} /></div>
          {item.response && <p className="description-text">{item.response}</p>}
          {item.document_id && <Link className="text-link" to={base + '/documents?document=' + item.document_id}><FileText size={15} aria-hidden="true" />Open attached evidence</Link>}
          {role === 'citizen' && item.status === 'open' && <details className="phase-details"><summary>Respond to request</summary>
            <Reply item={item} caseId={caseId} threadId={lane.id} onReply={(result) => requests.setData((rows) => rows?.map((row) => row.id === result.id ? result : row))} />
          </details>}
        </li>)}</ul> : <p className="muted workspace-empty">There are no evidence requests yet.</p>}
    {(area === 'messages' || role === 'advocate') && <form className="form-stack workspace-editor" onSubmit={submit}>
      <label>{area === 'messages' ? 'Message' : 'Evidence needed'}<textarea required rows={3} name="body" maxLength={5000} /></label>
      <button className="button button-primary w-fit" type="submit" disabled={action.busy || !active.data}>{area === 'messages' ? 'Send message' : 'Request evidence'}</button>
    </form>}
  </div>
}

export function CollaborationPanel({ caseId, role, area }: { caseId: string; role: PortalRole; area: 'messages' | 'requests' }) {
  const load = useCallback((signal: AbortSignal) => work.threads(caseId, signal), [caseId])
  const { data, error, retry } = useResource(load)
  const [key, setKey] = useState('')
  const lanes = data?.filter((item) => area === 'messages' ? item.messages : item.evidence_requests) ?? []
  const lane = lanes.find((item) => item.id === key) ?? lanes[0]
  return <section className="panel detail-panel">
    <h2>{area === 'messages' ? 'Case messages' : 'Evidence requests'}</h2>
    {!data ? <ResourceState error={error} retry={retry} label="case collaboration" /> : lane ? <>
      <div className="form-stack workspace-editor"><label>Case collaborator<select value={lane.id} onChange={(event) => setKey(event.target.value)}>
        {lanes.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}</select></label></div>
      <Conversation key={lane.id + area} caseId={caseId} lane={lane} role={role} area={area} />
    </> : <p className="muted workspace-empty">This action requires an active invitation with the corresponding permission.</p>}
  </section>
}

export function PrivateNotes({ caseId }: { caseId: string }) {
  const load = useCallback((signal: AbortSignal) => work.note(caseId, signal), [caseId])
  const { data, setData, error, retry } = useResource(load)
  const action = useAction()
  return <section className="panel detail-panel"><h2>Private advocate notes</h2>
    <p className="muted">These notes are visible only in your advocate account.</p>
    <ActionFeedback action={action} />
    {!data ? <ResourceState error={error} retry={retry} label="private notes" /> : <form className="form-stack workspace-editor" onSubmit={(event) => {
      event.preventDefault()
      const body = String(new FormData(event.currentTarget).get('body'))
      void action.run(async () => setData(await work.writeNote(caseId, body)), 'Notes saved.')
    }}><label>Case notes<textarea name="body" defaultValue={data.body} rows={10} maxLength={20000} /></label>
      <button className="button button-primary w-fit" disabled={action.busy} type="submit">Save notes</button></form>}
  </section>
}
