import { Copy } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { phase2 } from '../phase2/api'
import { useResource } from '../resources'
import { useSession } from '../session'
import { ActionDialog, ResourceState, formatDate } from '../ui'
import { work } from './api'
import type { Invitation } from './api'
import { ActionFeedback, Badge, useAction } from './common'

const permissions = {
  summary: 'Case summary', description: 'Citizen’s description', interview: 'Interview answers and facts',
  evidence_analysis: 'Evidence analysis of shared records', timeline: 'Timeline of shared records', resolution: 'Resolution findings',
  messages: 'Case conversation', evidence_requests: 'Requests for specific evidence',
} as const

function selectedLabels(invitation: Invitation) {
  return (Object.keys(permissions) as (keyof typeof permissions)[]).filter(key => invitation.selection[key]).map(key => permissions[key])
}

export function SharePanel({ caseId, onChanged }: { caseId: string; onChanged?: () => void }) {
  const loadInvites = useCallback((signal: AbortSignal) => work.invitations(caseId, signal), [caseId])
  const loadDocuments = useCallback((signal: AbortSignal) => phase2.documents(caseId, signal), [caseId])
  const loadCase = useCallback((signal: AbortSignal) => api.case(caseId, signal), [caseId])
  const loadChoices = useCallback((signal: AbortSignal) => work.choices(caseId, signal), [caseId])
  const invitations = useResource(loadInvites)
  const documents = useResource(loadDocuments)
  const selectedCase = useResource(loadCase)
  const choices = useResource(loadChoices)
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
        summary: fields.has('summary'), evidence_analysis: fields.has('evidence_analysis'), timeline: fields.has('timeline'), resolution: fields.has('resolution'),
        purpose: String(fields.get('purpose')), introduction: String(fields.get('introduction')), consent: fields.has('consent'),
        share_identity: fields.has('share_identity'), artifact_ids: fields.getAll('artifact').map(String),
        exchange_ids: fields.getAll('exchange').map(String), conversation_id: fields.has('exchange') ? choices.data?.conversation?.id : undefined,
      })
      invitations.setData((rows) => [result, ...(rows ?? [])])
      setLink(result.token ? window.location.origin + '/advocate/client-requests#invite=' + result.token : '')
      onChanged?.()
      form.reset()
    }, 'Request sent to the advocate’s Client Requests inbox.')
  }

  function revoke() {
    if (!revoking) return
    const row = revoking
    void action.run(async () => {
      await work.revoke(caseId, row.id)
      invitations.setData((rows) => rows?.map((item) => item.id === row.id ? { ...item, status: item.status === 'pending' && item.in_app ? 'cancelled' : 'revoked' } : item))
      if (row.token && link.endsWith(row.token)) setLink('')
      setRevoking(undefined)
      onChanged?.()
    }, revoking.status === 'pending' ? 'Request cancelled.' : 'Future access revoked.')
  }

  return <div className="phase-stack">
    {!revoking && <ActionFeedback action={action} />}
    <section className="panel detail-panel"><h2>Connect with Advocate</h2>
      {selectedCase.data && <p><strong>{selectedCase.data.title}</strong> · {selectedCase.data.category}</p>}
      <p className="muted">Use the address of an advocate you already know. Before accepting, they can see the case title and category, your purpose, and any introduction or name you choose to include. {<Link className="text-link" to="/citizen/legal-aid">Find help through Legal Aid</Link>}.</p>
      <form className="form-stack workspace-editor" onSubmit={create}>
        <div className="form-columns"><label>Advocate email<input type="email" name="email" required /></label>
          <label>Invitation expires<select name="hours" defaultValue="48"><option value="24">In 24 hours</option><option value="48">In 48 hours</option><option value="168">In 7 days</option></select></label></div>
        <label>Purpose of consultation<input name="purpose" required maxLength={120} placeholder="For example, review my draft complaint" /></label>
        <label>Optional introduction<textarea name="introduction" rows={2} maxLength={1200} /></label>
        <label className="check-row"><input type="checkbox" name="share_identity" /> Include my account name in the request</label>
        <fieldset className="workspace-options"><legend>Information and actions</legend>
          {Object.entries(permissions).map(([key, title]) => <label key={key}><input type="checkbox" name={key} /> {title}</label>)}
        </fieldset>
        <fieldset className="workspace-options"><legend>Documents to share</legend>
          {!documents.data ? <ResourceState error={documents.error} retry={documents.retry} label="documents" /> :
            documents.data.length ? documents.data.map((item) => <label key={item.id}><input type="checkbox" name="document" value={item.id} />{item.original_name}</label>) :
              <p className="muted">There are no uploaded documents yet.</p>}
        </fieldset>
        {choices.error && <ResourceState error={choices.error} retry={choices.retry} label="draft and conversation sharing choices" />}
        {!!choices.data?.drafts.length && <fieldset className="workspace-options"><legend>Reviewed drafts and reports</legend>
          {choices.data.drafts.map(item => <label key={item.id}><input type="checkbox" name="artifact" value={item.id} /> {item.title}</label>)}</fieldset>}
        {choices.data?.conversation && <fieldset className="workspace-options"><legend>Optional Legal Aid excerpts</legend>
          {choices.data.conversation.turns.map(item => <label key={item.id}><input type="checkbox" name="exchange" value={item.id} /> {item.text}</label>)}</fieldset>}
        <p className="muted">Resolution and saved document previews require the related case description, interview, and source documents. Changed or incomplete material is withheld.</p>
        <label className="check-row"><input type="checkbox" name="consent" required /> I agree to share the selected information with this verified advocate.</label>
        <button className="button button-primary w-fit" disabled={action.busy || !selectedCase.data} type="submit">Send request</button>
      </form>
      {link && <div className="workspace-editor form-stack">
        <p>The request is in the advocate’s inbox. You can also give them this private single-use link.</p>
        <label>Invitation link<input readOnly value={link} onFocus={(event) => event.currentTarget.select()} /></label>
        <button type="button" className="button button-outline w-fit" onClick={() => void action.run(async () => navigator.clipboard.writeText(link), 'Link copied.')}><Copy size={16} aria-hidden="true" />Copy link</button>
      </div>}
    </section>
    <section className="panel detail-panel"><h2>Sent invitations</h2>
      {!invitations.data ? <ResourceState error={invitations.error} retry={invitations.retry} label="invitations" /> :
        invitations.data.length ? <ul className="phase-findings">{invitations.data.map((item) => <li key={item.id}>
          <div className="workspace-title">
          <div><strong>{item.advocate_name || item.email}</strong><p className="muted">Link expires {formatDate(item.expires_at)}</p></div>
          <div className="phase-actions"><Badge status={item.status} />{['pending', 'accepted'].includes(item.status) &&
            <button className="button button-outline button-small" onClick={() => setRevoking(item)}>{item.status === 'pending' ? 'Cancel request' : 'Revoke'}</button>}</div></div>
          {item.status === 'accepted' && <><p>{selectedLabels(item).join(', ') || 'Case header only'}</p>
            {item.selection.messages || item.selection.evidence_requests ? <Link className="text-link" to={'/citizen/messages?' + new URLSearchParams({ case: caseId, thread: item.id })}>Open conversation</Link> : null}
            {item.in_app && <details><summary>Manage shared information</summary><form className="form-stack" onSubmit={event => {
              event.preventDefault()
              const fields = new FormData(event.currentTarget)
              void action.run(async () => {
                const flags = await work.permissions(caseId, item.id, Object.fromEntries(Object.keys(permissions).map(key => [key, fields.has(key)])))
                invitations.setData(rows => rows?.map(row => row.id === item.id ? { ...row, selection: { ...row.selection, ...flags } } : row))
                onChanged?.()
              }, 'Sharing permissions updated.')
            }}><fieldset className="workspace-options"><legend>Information and actions</legend>{Object.entries(permissions).map(([key, name]) =>
              <label key={key}><input type="checkbox" name={key} defaultChecked={item.selection[key as keyof typeof permissions]} />{name}</label>)}</fieldset>
              <button type="submit" className="button button-outline button-small" disabled={action.busy}>Save permissions</button>
            </form></details>}
            <details><summary>Manage shared documents</summary><form className="form-stack" onSubmit={event => {
              event.preventDefault()
              const ids = new FormData(event.currentTarget).getAll('shared').map(String)
              void action.run(async () => {
                const state = await work.documentGrant(caseId, item.id, ids)
                invitations.setData(rows => rows?.map(row => row.id === item.id ? { ...row, selection: { ...row.selection, ...state } } : row))
                onChanged?.()
              }, 'Shared documents updated.')
            }}><fieldset className="workspace-options">{documents.data?.map(file => <label key={file.id}>
              <input type="checkbox" name="shared" value={file.id} defaultChecked={item.selection.document_ids.includes(file.id)} /> {file.original_name}</label>)}</fieldset>
              <button type="submit" className="button button-outline button-small" disabled={action.busy || !documents.data}>Save document access</button>
            </form></details></>}
        </li>)}</ul> : <p className="muted workspace-empty">You have sent no invitations for this case.</p>}
    </section>
    <ActionDialog title={revoking?.status === 'pending' ? 'Cancel this request?' : 'Revoke access?'} open={Boolean(revoking)}
      confirmLabel={revoking?.status === 'pending' ? 'Cancel request' : 'Revoke access'} danger busy={action.busy}
      error={action.error} onClose={() => setRevoking(undefined)} onConfirm={revoke}>Future access through this invitation will end. Copies already downloaded stay with the recipient.</ActionDialog>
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
  const refresh = result.retry
  useEffect(() => {
    const timer = window.setInterval(() => { if (document.visibilityState === 'visible') refresh() }, 8000)
    return () => window.clearInterval(timer)
  }, [refresh])

  function decide(decision: 'accept' | 'decline') {
    void action.run(async () => {
      const value = await work.decision(token.trim(), decision)
      result.setData((rows) => rows?.map((item) => item.id === value.id ? value : item) ?? [value])
      setToken('')
      onChange()
      window.dispatchEvent(new Event('legalcase:connections-updated'))
      if (location.hash) navigate(location.pathname, { replace: true })
    }, decision === 'accept' ? 'Case access granted.' : 'Invitation declined.')
  }

  function review(item: Invitation, decision: 'accept' | 'decline') {
    void action.run(async () => {
      await work.inboxDecision(item.id, decision)
      result.retry()
      onChange()
      window.dispatchEvent(new Event('legalcase:connections-updated'))
    }, decision === 'accept' ? 'Case accepted. Open it from My Cases or this page.' : 'Request declined.')
  }

  return <section className="panel detail-panel workspace-editor"><h2>Incoming requests</h2>
    <ActionFeedback action={action} />
    {!allowed && <p className="muted">Manual advocate verification is required to respond to an invitation.</p>}
    {!result.data ? <ResourceState error={result.error} retry={result.retry} label="invitations" /> : result.data.length ?
      <ul className="phase-findings">{result.data.map((item) => <li key={item.id} className="workspace-title">
        <div>{item.status === 'accepted' ?
          <Link className="text-link" to={'/advocate/cases/' + item.case_id}>{item.case_title}</Link> : <strong>{item.case_title}</strong>}
          {item.category && <p>{item.category}{item.identity ? ' · ' + item.identity : ''}</p>}
          {item.purpose && <p>{item.purpose}</p>}{item.introduction && <p className="description-text">{item.introduction}</p>}
          {item.created_at && <p className="muted">Requested {formatDate(item.created_at)}</p>}
          {item.status === 'pending' && <p className="muted">Request expires {formatDate(item.expires_at)}</p>}
          {item.in_app && <p>{selectedLabels(item).join(', ') || 'Case header only'}{item.document_count ? ' · ' + item.document_count + ' selected documents' : ''}</p>}
          {item.status === 'accepted' && (item.selection.messages || item.selection.evidence_requests) &&
            <Link className="text-link" to={'/advocate/messages?' + new URLSearchParams({ case: item.case_id, thread: item.id })}>Open conversation</Link>}
          {allowed && item.in_app && item.status === 'pending' && <div className="phase-actions">
            <button type="button" className="button button-primary button-small" disabled={action.busy} onClick={() => review(item, 'accept')}>Accept request</button>
            <button type="button" className="button button-outline button-small" disabled={action.busy} onClick={() => review(item, 'decline')}>Decline request</button>
          </div>}
        </div><Badge status={item.status} />
      </li>)}</ul> : <p className="muted workspace-empty">No invitations for your account.</p>}
    {allowed && <p className="muted">Review the permitted information for potential conflicts. Accepting gives case access and does not establish an engagement or payment arrangement.</p>}
    {allowed && <details open={token ? true : undefined}><summary>Use a private invitation link</summary><form className="form-stack workspace-editor" onSubmit={(event) => { event.preventDefault(); decide('accept') }}>
      <label>Invitation token<input value={token} onChange={(event) => {
        const value = event.target.value
        const marker = value.indexOf('#invite=')
        setToken(marker >= 0 ? value.slice(marker + 8) : value)
      }} required autoComplete="off" placeholder="Paste the invitation link or token" /></label>
      <div className="phase-actions"><button className="button button-primary" disabled={action.busy || !token.trim()} type="submit">Accept invitation</button>
        <button className="button button-outline" disabled={action.busy || !token.trim()} type="button" onClick={() => decide('decline')}>Decline</button></div>
    </form></details>}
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
