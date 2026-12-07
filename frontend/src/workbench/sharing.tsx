import { Copy, FileText, RotateCcw } from 'lucide-react'
import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import type { PortalRole } from '../api'
import { phase2, evidenceKinds } from '../phase2/api'
import type { EvidenceKind } from '../phase2/api'
import { useResource } from '../resources'
import { useSession } from '../session'
import { ActionDialog, ResourceState, formatDate } from '../ui'
import { work } from './api'
import type { EvidenceRequest, Invitation, Thread } from './api'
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
          <div><strong>{item.email}</strong><p className="muted">Link expires {formatDate(item.expires_at)}</p></div>
          <div className="phase-actions"><Badge status={item.status} />{['pending', 'accepted'].includes(item.status) &&
            <button className="button button-outline button-small" onClick={() => setRevoking(item)}>{item.status === 'pending' ? 'Cancel request' : 'Revoke'}</button>}</div></div>
          {item.status === 'accepted' && <><p>{selectedLabels(item).join(', ') || 'Case header only'}</p>
            {item.selection.messages || item.selection.evidence_requests ? <Link className="text-link" to={'/citizen/cases/' + caseId + '/case-updates?view=messages&thread=' + item.id}>Open conversation</Link> : null}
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

  function decide(decision: 'accept' | 'decline') {
    void action.run(async () => {
      const value = await work.decision(token.trim(), decision)
      result.setData((rows) => rows?.map((item) => item.id === value.id ? value : item) ?? [value])
      setToken('')
      onChange()
      if (location.hash) navigate(location.pathname, { replace: true })
    }, decision === 'accept' ? 'Case access granted.' : 'Invitation declined.')
  }

  function review(item: Invitation, decision: 'accept' | 'decline') {
    void action.run(async () => {
      await work.inboxDecision(item.id, decision)
      result.retry()
      onChange()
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

function Conversation({ caseId, lane, role }: { caseId: string; lane: Thread; role: PortalRole }) {
  const { account } = useSession()
  const messages = useResource(useCallback((signal: AbortSignal) => lane.messages ? work.messages(caseId, lane.id, signal) : Promise.resolve([]), [caseId, lane]))
  const requests = useResource(useCallback((signal: AbortSignal) => lane.evidence_requests ? work.requests(caseId, lane.id, signal) : Promise.resolve([]), [caseId, lane]))
  const notes = useResource(useCallback((signal: AbortSignal) => lane.messages ? work.observations(caseId, lane.id, signal) : Promise.resolve([]), [caseId, lane]))
  const shared = useResource(useCallback((signal: AbortSignal) => work.shared(caseId, lane.id, signal), [caseId, lane]))
  const files = useResource(useCallback((signal: AbortSignal) => phase2.documents(caseId, signal), [caseId]))
  const action = useAction()
  const [unposted, setUnposted] = useState('')
  const base = '/' + role + '/cases/' + caseId
  const transcript = [
    ...(messages.data ?? []).map(item => ({ kind: 'message' as const, item })),
    ...(requests.data ?? []).map(item => ({ kind: 'request' as const, item })),
    ...(notes.data ?? []).map(item => ({ kind: 'observation' as const, item })),
  ].sort((a, b) => a.item.created_at.localeCompare(b.item.created_at))

  function reload() {
    messages.retry(); requests.retry(); notes.retry(); shared.retry(); files.retry()
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const input = new FormData(form)
    const body = String(input.get('body'))
    const kind = String(input.get('mode') ?? 'message')
    void action.run(async () => {
      if (kind === 'evidence') {
        const result = await work.ask(caseId, lane.id, body)
        requests.setData(items => [...(items ?? []), result])
      } else if (kind === 'observation' || kind === 'correction') {
        const result = await work.observe(caseId, lane.id, body, kind === 'correction')
        notes.setData(items => [...(items ?? []), result])
      } else {
        let document = unposted || String(input.get('document') ?? '')
        const file = input.get('upload')
        if (!unposted && file instanceof File && file.size) {
          const result = await phase2.upload(caseId, file, 'other')
          document = result.id
          setUnposted(document)
        }
        const result = await work.send(caseId, lane.id, body, document || null)
        messages.setData(items => [...(items ?? []), result])
        setUnposted('')
        files.retry()
      }
      form.reset()
    }, kind === 'evidence' ? 'Evidence requested.' : 'Sent to this conversation.')
  }

  return <div className="workspace-editor">
    <div className="phase-actions"><button className="button button-outline button-small" type="button" onClick={reload}><RotateCcw size={15} aria-hidden="true" />Refresh</button>
      {!!shared.data?.unread && lane.messages && <button type="button" className="text-link" onClick={() => void action.run(async () => {
        await work.read(caseId, lane.id)
        shared.setData(current => current && { ...current, unread: 0 })
      })}>{shared.data.unread} unread · Mark as read</button>}</div>
    <ActionFeedback action={action} />
    {shared.error && <ResourceState label="shared case information" error={shared.error} retry={shared.retry} />}
    {role === 'advocate' && shared.data && <details className="phase-details"><summary>Shared case information</summary>
      {shared.data.summary && <p>{shared.data.summary}</p>}
      {shared.data.facts.length > 0 && <details><summary>Interview answers</summary><ul className="phase-findings">
        {shared.data.facts.map((row, i) => <li key={i}><strong>{row.question}</strong><p>{row.answer}</p></li>)}</ul></details>}
      {shared.data.resolution && <details><summary>Resolution findings</summary>
        <p>{shared.data.resolution.preference} · {shared.data.resolution.next_action}</p><p>{shared.data.resolution.coverage}</p>
        {shared.data.resolution.rights.map(right => <div key={right.heading}><strong>{right.heading}</strong><p>{right.meaning}</p>
          {right.sources.map(source => <a key={source.id} className="text-link" href={source.link} target="_blank" rel="noreferrer">{source.title}</a>)}</div>)}</details>}
      {shared.data.documents.map((item, i) => <details key={i}><summary>{item.title}</summary><p className="description-text">{item.body}</p></details>)}
      {!!shared.data.conversation.length && <details><summary>Selected Legal Aid excerpts</summary>
        {shared.data.conversation.map((item, i) => <p key={i}>{item}</p>)}</details>}
      {shared.data.limited && <p className="muted">An output needs source permission or a current reviewed version before it can be displayed.</p>}
    </details>}
    {messages.error || requests.error || notes.error
      ? <ResourceState label="conversation" error={messages.error || requests.error || notes.error} retry={reload} />
      : !messages.data || !requests.data || !notes.data ? <ResourceState label="conversation" error="" retry={reload} />
      : transcript.length ? <ul className="phase-findings">{transcript.map(({ kind, item }) => <li key={item.id}>
        <p className="muted"><time dateTime={item.created_at}>{new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' }).format(new Date(item.created_at))}</time></p>
        {kind === 'message' ? <><strong>{item.sender_id === account?.id ? 'You' : lane.name}</strong>
          <p className="description-text">{item.body}</p>
          {item.document_id && <Link className="text-link" to={base + '/documents?document=' + item.document_id}><FileText size={15} aria-hidden="true" />Open attachment</Link>}</>
          : kind === 'request' ? <><div className="workspace-title"><strong>Evidence request · {item.description}</strong><Badge status={item.status} /></div>
            {item.response && <p>{item.response}</p>}
            {item.document_id && <Link className="text-link" to={base + '/documents?document=' + item.document_id}>Open attached evidence</Link>}
            {role === 'citizen' && item.status === 'open' && <details className="phase-details"><summary>Respond with evidence</summary>
              <Reply item={item} caseId={caseId} threadId={lane.id} onReply={value => {
                requests.setData(rows => rows?.map(row => row.id === value.id ? value : row)); files.retry()
              }} /></details>}</>
            : <><strong>{item.correction ? 'Suggested correction' : 'Advocate observation'} · {item.name}</strong>
              <p>{item.body}</p><Badge status={item.status} />
              {role === 'citizen' && item.correction && item.status === 'pending' && <div className="phase-actions">
                {(['accept', 'decline'] as const).map(decision => <button key={decision} className="button button-outline button-small" type="button"
                  disabled={action.busy} onClick={() => void action.run(async () => {
                    const value = await work.correction(caseId, lane.id, item.id, decision)
                    notes.setData(rows => rows?.map(row => row.id === item.id ? value : row))
                  }, decision === 'accept' ? 'Accepted for case review.' : 'Correction declined.')}>
                  {decision === 'accept' ? 'Accept as a case clarification' : 'Decline correction'}</button>)}</div>}</>}
      </li>)}</ul> : <p className="muted">There are no messages or evidence requests in this connection yet.</p>}
    {(lane.messages || role === 'advocate' && lane.evidence_requests) && !messages.error && !requests.error &&
      <form className="form-stack workspace-editor" onSubmit={submit}>
        {role === 'advocate' && <label>Send as<select name="mode" defaultValue={lane.messages ? 'message' : 'evidence'}>
          {lane.messages && <><option value="message">Message</option><option value="observation">Professional observation</option><option value="correction">Suggested correction</option></>}
          {lane.evidence_requests && <option value="evidence">Evidence request</option>}</select></label>}
        <label>Message or request<textarea required rows={3} name="body" maxLength={5000} /></label>
        {lane.messages && <label>Attach a case document<select name="document" disabled={!!unposted}><option value="">No attachment</option>
          {files.data?.map(file => <option key={file.id} value={file.id}>{file.original_name}</option>)}</select></label>}
        {role === 'citizen' && lane.messages && <><label>Or upload an attachment<input name="upload" type="file" accept=".txt,.jpg,.jpeg,.png,.pdf,.docx" disabled={!!unposted}/></label>
          <p className="muted">Sending shares the selected attachment with this advocate.</p></>}
        <button className="button button-primary w-fit" type="submit" disabled={action.busy}>Send</button>
      </form>}
  </div>
}

export function CollaborationPanel({ caseId, role }: { caseId: string; role: PortalRole }) {
  const load = useCallback((signal: AbortSignal) => work.threads(caseId, signal), [caseId])
  const { data, error, retry } = useResource(load)
  const [params] = useSearchParams()
  const [key, setKey] = useState(params.get('thread') ?? '')
  const lanes = data ?? []
  const lane = lanes.find(item => item.id === key) ?? lanes[0]
  return <section className="panel detail-panel">
    <h2>Case conversation</h2>
    {!data ? <ResourceState error={error} retry={retry} label="case collaboration" /> : lane ? <>
      {lanes.length > 1 ? <label>Case collaborator<select value={lane.id} onChange={event => setKey(event.target.value)}>
        {lanes.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}</select></label> : <p>{lane.name}</p>}
      <Conversation key={lane.id} caseId={caseId} lane={lane} role={role} />
    </> : <p className="muted">A case conversation opens after a verified advocate accepts your request and you grant communication permissions.</p>}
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
