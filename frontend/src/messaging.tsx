import { ArrowLeft, FileText, MessageSquare, Paperclip, Send } from 'lucide-react'
import { Fragment, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ApiError, readableError } from './api'
import type { PortalRole } from './api'
import { messaging, lanePath, uploadAttachment } from './messaging-api'
import type { Attachment, ChatMessage, Checklist, History, Lane } from './messaging-api'
import { acceptedDocuments, validDocument } from './preparation/api'
import { phase2 } from './phase2/api'
import { useResource } from './resources'
import { useSession } from './session'
import { ActionDialog, PageHeading, ResourceState, formatDate } from './ui'
import { work } from './workbench/api'
import type { EvidenceRequest, Observation, SharedContent } from './workbench/api'
import './collaboration.css'

type Draft = { text: string; file?: File; document: string; id: string }
const newDraft = (): Draft => ({ text: '', document: '', id: crypto.randomUUID() })
const avatar = (name: string) => name.split(' ').slice(0, 2).map(item => item[0]).join('')
const label = (state: string) => ({ submitted: 'Submitted for review', accepted: 'Accepted', open: 'Open' }[state] ?? state.replaceAll('_', ' '))
const notify = () => window.dispatchEvent(new Event('legalcase:connections-updated'))
const inaccessible = (error: unknown) => error instanceof ApiError && [401, 403, 404].includes(error.status)

function usePolling(refresh: (signal: AbortSignal) => Promise<void>, milliseconds: number) {
  useEffect(() => {
    const controller = new AbortController()
    let timer: number
    let running = false
    async function tick() {
      if (running || controller.signal.aborted) return
      running = true
      try { if (document.visibilityState === 'visible') await refresh(controller.signal) }
      finally { running = false; if (!controller.signal.aborted) timer = window.setTimeout(() => void tick(), milliseconds) }
    }
    function wake() { window.clearTimeout(timer); void tick() }
    void tick()
    document.addEventListener('visibilitychange', wake)
    return () => { controller.abort(); window.clearTimeout(timer); document.removeEventListener('visibilitychange', wake) }
  }, [refresh, milliseconds])
}

export function MessagesPage({ role }: { role: PortalRole }) {
  const [params, setParams] = useSearchParams()
  const [lanes, setLanes] = useState<Lane[]>()
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [unread, setUnread] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [drafts, setDrafts] = useState<Record<string, Draft>>({})
  const wanted = params.get('thread') ?? ''
  const caseId = params.get('case') ?? ''
  const refresh = useCallback(async (signal: AbortSignal) => {
    try {
      const data = await messaging.lanes(signal)
      if (signal.aborted) return
      setLanes(data)
      setError('')
      setDrafts(current => Object.fromEntries(Object.entries(current).filter(([id]) => data.some(item => item.id === id && item.messages))))
    } catch (problem) {
      if (signal.aborted) return
      if (inaccessible(problem)) { setLanes([]); setDrafts({}) }
      setError(readableError(problem))
    }
  }, [])
  const poll = useCallback((signal: AbortSignal) => { void attempt; return refresh(signal) }, [refresh, attempt])
  usePolling(poll, 6500)
  const selected = lanes?.find(item => item.id === wanted || (!wanted && caseId && item.case_id === caseId))
  const matching = lanes?.filter(item => (!unread || item.unread > 0) && `${item.name} ${item.case_title} ${item.preview}`.toLowerCase().includes(search.toLowerCase().trim()))
  return <><PageHeading title="Messages" />
    <section className="collab-layout" data-active={!!selected}>
      <nav className="collab-conversation-list" aria-label="Case conversations">
        <label>Search conversations<input type="search" value={search} onChange={event => setSearch(event.target.value)} /></label>
        <label className="check-row"><input type="checkbox" checked={unread} onChange={event => setUnread(event.target.checked)} />Unread only</label>
        {!lanes ? <ResourceState label="conversations" error={error} retry={() => setAttempt(value => value + 1)} /> :
          !matching?.length && <p className="muted">{lanes.length ? 'No conversations match.' : 'Accepted connections with messaging or evidence requests appear here.'}</p>}
        {matching?.map(item => <Link className="collab-lane" key={item.id} aria-current={selected?.id === item.id ? 'page' : undefined}
          to={'/' + role + '/messages?' + new URLSearchParams({ case: item.case_id, thread: item.id })}>
          <span className="collab-avatar" aria-hidden="true">{avatar(item.name)}</span><span><strong>{item.name}</strong><small>{item.case_title}</small>
            <small>{item.preview || 'Connection accepted'} · {formatDate(item.activity_at)}</small></span>
          {item.unread > 0 && <b className="collab-unread">{item.unread} unread</b>}</Link>)}
      </nav>
      {selected ? <Conversation key={`${selected.id}:${selected.messages}:${selected.evidence_requests}:${selected.scope_version}`} lane={selected} role={role} draft={drafts[selected.id]} setDraft={value => setDrafts(current => ({ ...current, [selected.id]: value }))}
        back={() => setParams({})} changed={() => { setAttempt(value => value + 1); notify() }} /> : <div className="collab-thread detail-panel">
        <p className="collab-inline"><MessageSquare size={19} />{wanted && lanes ? 'This conversation is unavailable under the current sharing permissions.' : 'Choose a conversation to see messages and requests.'}</p>
      </div>}
    </section></>
}

function Conversation({ lane, role, draft: stored, setDraft, back, changed }: {
  lane: Lane; role: PortalRole; draft?: Draft; setDraft: (value: Draft) => void; back: () => void; changed: () => void;
}) {
  const { account } = useSession()
  const [initial] = useState(newDraft)
  const draft = stored ?? initial
  const [history, setHistory] = useState<History>()
  const [older, setOlder] = useState<ChatMessage[]>([])
  const [reachedStart, setReachedStart] = useState(false)
  const [checks, setChecks] = useState<Checklist[]>([])
  const [legacy, setLegacy] = useState<EvidenceRequest[]>([])
  const [observations, setObservations] = useState<Observation[]>([])
  const [observe, setObserve] = useState(false)
  const [notice, setNotice] = useState('')
  const [denied, setDenied] = useState(false)
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState<number>()
  const [attach, setAttach] = useState(false)
  const [ask, setAsk] = useState(false)
  const [confirm, setConfirm] = useState<{ file?: Attachment }>()
  const shareChoice = useRef(false)
  const [attempt, setAttempt] = useState(0)
  const { id, case_id: caseId, messages, evidence_requests: evidence } = lane
  const stream = useRef<HTMLDivElement>(null)
  const read = useRef('')
  const pending = useRef(false)
  const documents = useResource(useCallback((signal: AbortSignal) => phase2.documents(caseId, signal), [caseId]))
  const poll = useCallback(async (signal: AbortSignal) => {
    void attempt
    const current = { id, case_id: caseId } as Lane
    if (messages) {
      try {
        const [latest, notes] = await Promise.all([messaging.recent(current, signal), work.observations(caseId, id, signal)])
        if (signal.aborted) return
        setHistory(latest); setObservations(notes); setDenied(false)
        const last = latest.messages.at(-1)
        if (last && read.current !== last.id && document.visibilityState === 'visible') {
          await work.read(caseId, id, last.id)
          if (!signal.aborted) { read.current = last.id; notify() }
        }
      } catch (error) {
        if (signal.aborted) return
        if (inaccessible(error)) { setHistory(undefined); setOlder([]); setObservations([]); setDenied(true) }
        setNotice(readableError(error))
      }
    }
    if (evidence) {
      try {
        const [latest, previous] = await Promise.all([messaging.checklists(current, signal), work.requests(caseId, id, signal)])
        if (!signal.aborted) { setChecks(latest); setLegacy(previous) }
      } catch (error) { if (!signal.aborted && inaccessible(error)) { setChecks([]); setLegacy([]) } }
    }
  }, [id, caseId, messages, evidence, attempt])
  usePolling(poll, 3500)
  const lastId = history?.messages.at(-1)?.id
  useLayoutEffect(() => { if (lastId && stream.current) stream.current.scrollTop = stream.current.scrollHeight }, [lastId])
  const refresh = () => { setAttempt(value => value + 1); documents.retry(); changed() }
  function modify(values: Partial<Draft>) { setDraft({ ...draft, ...values, id: crypto.randomUUID() }) }
  async function action(operation: () => Promise<unknown>, success = '') {
    if (pending.current) return
    pending.current = true; setBusy(true); setNotice('')
    try { await operation(); if (success) setNotice(success); refresh() }
    catch (error) { setNotice(readableError(error)); if (inaccessible(error)) refresh() }
    finally { pending.current = false; setBusy(false); setProgress(undefined) }
  }
  async function send() {
    if (!draft.text.trim() && !draft.file && !draft.document) return
    await action(async () => {
      if (draft.file) await uploadAttachment(lane, draft.file, draft.id, draft.text, setProgress)
      else await messaging.send(lane, draft.text.trim() || 'Shared a case document.', draft.document || null, draft.id)
      setDraft(newDraft()); setAttach(false)
    })
  }
  const items = [...new Map([...older, ...(history?.messages ?? [])].map(item => [item.id, item])).values()]
  const files = items.flatMap(item => item.attachment && !item.attachment.case_record ? [item.attachment] : [])
  const caseLink = `/${role}/cases/${caseId}`
  return <div className="collab-thread">
    <header className="collab-thread-header"><button type="button" className="button button-text collab-mobile-back" aria-label="Back to conversations" onClick={back}><ArrowLeft size={19} /></button>
      <span className="collab-avatar" aria-hidden="true">{avatar(lane.name)}</span><div><h2>{lane.name}</h2><p>{lane.case_title}</p></div>
      <details><summary>Options</summary><Link className="text-link" to={caseLink}>View case</Link><br /><button type="button" className="text-link" onClick={() => setConfirm({})}>End connection</button></details>
    </header>
    <div className="collab-stream" ref={stream} role="region" aria-label="Conversation history" tabIndex={0}>
      {role === 'advocate' && <SharedCaseInformation caseId={caseId} inviteId={id} key={lane.scope_version} />}
      {denied && <p role="status">Messaging is unavailable under the current permissions.</p>}
      {!denied && messages && !history && <p role="status">Loading conversation…</p>}
      {!denied && !reachedStart && history?.has_older && <button type="button" className="text-link" onClick={() => void action(async () => {
        const first = items[0]; if (!first) return
        const page = await messaging.recent(lane, undefined, first.id)
        setOlder(current => [...page.messages, ...current])
        if (!page.has_older) { setReachedStart(true); setNotice('Beginning of conversation.') }
      })}>Load earlier messages</button>}
      {items.map((item, index) => {
        const own = item.sender_id === account?.id
        const day = formatDate(item.created_at)
        return <Fragment key={item.id}>{(!index || day !== formatDate(items[index - 1].created_at)) && <div className="collab-date">{day}</div>}
          <article className="collab-bubble" data-own={own}><span className="sr-only">{own ? 'You' : lane.name}</span>{item.body && <p>{item.body}</p>}
            {item.attachment && <FileCard item={item.attachment} lane={lane} role={role} add={() => { shareChoice.current = false; setConfirm({ file: item.attachment }) }} />}
            <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</time></article></Fragment>
      })}
      {checks.map(check => <EvidenceCard key={check.id} value={check} lane={lane} role={role} files={files} documents={documents.data ?? []} busy={busy} action={action} />)}
      {observations.map(item => <article key={item.id} className="collab-request"><h3>{item.correction ? 'Suggested correction' : 'Shared advocate observation'}</h3>
        <p>{item.name} · {formatDate(item.created_at)}</p><p>{item.body}</p>
        {item.correction && <p>{label(item.status)}</p>}
        {role === 'citizen' && item.correction && item.status === 'pending' && <div className="phase-actions">{(['accept', 'decline'] as const).map(decision =>
          <button key={decision} type="button" className="button button-outline button-small" disabled={busy}
            onClick={() => void action(() => work.correction(caseId, id, item.id, decision), 'Correction reviewed.')}>{decision === 'accept' ? 'Accept correction' : 'Decline correction'}</button>)}</div>}
      </article>)}
      {legacy.map(item => <article key={item.id} className="collab-request"><h3>Earlier evidence request</h3><p>{item.description}</p><p>{label(item.status)} {item.response}</p>
        {item.document_id && <Link className="text-link" to={caseLink + '/documents?document=' + item.document_id}>Open submitted evidence</Link>}
        {role === 'citizen' && item.status === 'open' && <form onSubmit={event => {
          event.preventDefault(); const fields = new FormData(event.currentTarget)
          void action(() => work.respond(caseId, id, item.id, String(fields.get('body')), String(fields.get('document') || '') || null))
        }}><label>Response<textarea name="body" required maxLength={5000} /></label>
          <label>Share a case record<select name="document"><option value="">No attachment</option>{documents.data?.map(file => <option key={file.id} value={file.id}>{file.original_name}</option>)}</select></label>
          <button type="submit" className="button button-outline button-small" disabled={busy}>Submit response</button></form>}</article>)}
      {!items.length && !checks.length && !legacy.length && history && <p className="muted">No messages yet.</p>}
    </div>
    <div className="collab-composer">
      {notice && <p role="status">{notice}</p>}
      {!denied && messages && <form onSubmit={event => { event.preventDefault(); void send() }}>
        <label><span className="sr-only">Message</span><textarea rows={2} value={draft.text} maxLength={draft.file ? 1800 : 5000} disabled={busy}
          placeholder="Write a message…" onChange={event => modify({ text: event.target.value })} onKeyDown={event => {
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void send() }
          }} /></label>
        {attach && <div className="collab-file form-stack"><label>Upload a new attachment<input type="file" accept={acceptedDocuments} disabled={busy} onChange={event => {
          const file = event.target.files?.[0]; if (!file) return
          if (!validDocument(file)) { setNotice('Choose a supported document within the upload limit.'); return }
          modify({ file, document: '' })
        }} /></label><label>Or select a case document<select value={draft.document} disabled={busy} onChange={event => modify({ file: undefined, document: event.target.value })}>
          <option value="">Select a document</option>{documents.data?.map(file => <option key={file.id} value={file.id}>{file.original_name}</option>)}</select></label>
          <p className="muted">Send shares the selected item with this conversation. New attachments enter the case only if the case owner adds them.</p></div>}
        {(draft.file || draft.document) && <div className="collab-inline"><FileText size={16} />{draft.file?.name || documents.data?.find(file => file.id === draft.document)?.original_name}
          <button type="button" className="text-link" disabled={busy} onClick={() => modify({ file: undefined, document: '' })}>Remove</button></div>}
        {progress !== undefined && <progress aria-label="Upload progress" value={progress} max={1} />}
        <div className="phase-actions"><button type="button" className="button button-outline button-small" aria-expanded={attach} onClick={() => setAttach(!attach)}><Paperclip size={16} /> Attach</button>
          <button type="submit" className="button button-primary button-small" disabled={busy || !(draft.text.trim() || draft.document || draft.file)}><Send size={16} /> Send</button></div>
      </form>}
      {role === 'advocate' && evidence && <button type="button" className="text-link w-fit" aria-expanded={ask} onClick={() => setAsk(!ask)}>{ask ? 'Close evidence request form' : 'Request evidence'}</button>}
      {role === 'advocate' && messages && !denied && <button type="button" className="text-link w-fit" aria-expanded={observe} onClick={() => setObserve(!observe)}>Share an observation</button>}
      {observe && messages && !denied && <form onSubmit={event => {
        event.preventDefault(); const fields = new FormData(event.currentTarget)
        void action(async () => { await work.observe(caseId, id, String(fields.get('observation')), fields.has('correction')); setObserve(false) }, 'Observation shared.')
      }}><label>Observation<textarea name="observation" required maxLength={5000} rows={2} /></label><label className="check-row"><input type="checkbox" name="correction" /> Suggest a factual correction for the citizen to review</label>
        <button type="submit" className="button button-primary button-small w-fit" disabled={busy}>Share observation</button></form>}
      {ask && evidence && <form onSubmit={event => { event.preventDefault(); const fields = new FormData(event.currentTarget)
        void action(async () => { await messaging.create(lane, { items: String(fields.get('items')).split('\n').map(value => value.trim()).filter(Boolean),
          purpose: fields.get('purpose'), due: fields.get('due') || null, issue: fields.get('issue') || null, gap: fields.get('gap') || null }); setAsk(false) }, 'Evidence request sent.') }}>
        <label>Items to request, one per line<textarea name="items" rows={3} required maxLength={1400} /></label><label>Why are they needed?<textarea name="purpose" maxLength={1200} /></label>
        <div className="form-columns"><label>Related legal issue<input name="issue" maxLength={180} /></label><label>Related evidence gap<input name="gap" maxLength={180} /></label><label>Requested response date<input name="due" type="date" /></label></div>
        <button type="submit" className="button button-primary button-small w-fit" disabled={busy}>Send evidence request</button></form>}
    </div>
    <ActionDialog open={!!confirm} title={confirm?.file ? 'Add attachment to case evidence?' : 'End this connection?'}
      confirmLabel={confirm?.file ? 'Add to case evidence' : 'End connection'} busy={busy} error={notice} onClose={() => setConfirm(undefined)} onConfirm={() => {
        if (confirm?.file) {
          const file = confirm.file
          void action(async () => { await messaging.add(lane, file.id, shareChoice.current); setConfirm(undefined) }, 'Attachment added to the case.')
        } else void action(async () => { await messaging.disconnect(lane); setConfirm(undefined); back() }, 'Connection ended.')
      }}>{confirm?.file ? <p><label className="check-row"><input type="checkbox" onChange={event => { shareChoice.current = event.target.checked }} /> Also grant access to the new case record in this connection</label></p> :
        <p>Future shared case and conversation access will end. Previously downloaded copies stay with the recipient.</p>}</ActionDialog>
  </div>
}

function SharedCaseInformation({ caseId, inviteId }: { caseId: string; inviteId: string }) {
  const [content, setContent] = useState<SharedContent>()
  const [message, setMessage] = useState('')
  const [open, setOpen] = useState(false)
  const load = useCallback(async (signal: AbortSignal) => {
    if (!open) return
    try {
      const data = await work.shared(caseId, inviteId, signal)
      if (!signal.aborted) { setContent(data); setMessage('') }
    } catch (error) { if (!signal.aborted) { setContent(undefined); setMessage(readableError(error)) } }
  }, [caseId, inviteId, open])
  usePolling(load, 10000)
  return <details className="collab-file" onToggle={event => { setOpen(event.currentTarget.open); if (!event.currentTarget.open) setContent(undefined) }}>
    <summary>Shared case information</summary>
    {message && <p role="status">{message}</p>}
    {open && !content && !message && <p role="status">Loading shared information…</p>}
    {content && <>
      {content.summary && <p>{content.summary}</p>}
      {!!content.facts.length && <details><summary>Interview answers</summary><dl>{content.facts.map((row, index) =>
        <div key={index}><dt>{row.question}</dt><dd>{row.answer}</dd></div>)}</dl></details>}
      {content.resolution && <details><summary>Resolution findings</summary><p>{content.resolution.preference} · {content.resolution.next_action}</p>
        {content.resolution.rights.map(right => <p key={right.heading}><strong>{right.heading}</strong> {right.meaning}
          {right.sources.map(source => <a key={source.id} className="text-link" href={source.link} target="_blank" rel="noreferrer"> {source.title}</a>)}</p>)}</details>}
      {content.documents.map((record, index) => <details key={index}><summary>{record.title}</summary><p className="description-text">{record.body}</p></details>)}
      {!!content.conversation.length && <details><summary>Selected Legal Aid excerpts</summary>{content.conversation.map((line, index) => <p key={index}>{line}</p>)}</details>}
      {content.limited && <p>Some outputs require access to their current supporting records.</p>}
      {!(content.summary || content.facts.length || content.resolution || content.documents.length || content.conversation.length || content.limited) &&
        <p>No case information was selected for this view.</p>}
    </>}
  </details>
}

function FileCard({ item, lane, role, add }: { item: Attachment; lane: Lane; role: PortalRole; add: () => void }) {
  const href = item.case_record ? `/api/cases/${lane.case_id}/documents/${item.id}/download` : '/api' + lanePath(lane) + '/files/' + item.id
  const document = item.case_record ? item.id : item.document_id
  return <div className="collab-file"><p className="collab-inline"><FileText size={16} /><strong>{item.name}</strong></p>
    <small>{item.type} · {Math.max(1, Math.ceil(item.size / 1024))} KB · {item.case_record ? 'Case record' : 'Conversation attachment'}</small>
    <div className="phase-actions"><a className="text-link" href={href} download>Download</a>
      {!item.case_record && /^(application\/pdf|image\/|text\/plain)/.test(item.type) && <a className="text-link" href={href + '?preview=true'} target="_blank" rel="noreferrer">Preview</a>}
      {document ? <Link className="text-link" to={`/${role}/cases/${lane.case_id}/documents?document=${document}`}>Open in Documents</Link> :
        role === 'citizen' && <button type="button" className="text-link" onClick={add}>Add to case evidence</button>}</div></div>
}

function EvidenceCard({ value, lane, role, documents, files, busy, action }: {
  value: Checklist; lane: Lane; role: PortalRole; documents: { id: string; original_name: string }[]; files: Attachment[];
  busy: boolean; action: (operation: () => Promise<unknown>, success?: string) => Promise<void>;
}) {
  const closed = ['completed', 'cancelled'].includes(value.status)
  return <article className="collab-request"><h3>Evidence requested</h3><p>{label(value.status)} · {formatDate(value.created_at)}</p>
    {value.purpose && <p>{value.purpose}</p>}{value.issue && <p>Related issue · {value.issue}</p>}{value.gap && <p>Evidence gap · {value.gap}</p>}{value.due && <p>Requested by {value.due}</p>}
    {value.items.map(item => <div className="collab-item" key={item.id}><strong>{item.label}</strong><p>{label(item.status)}</p>
      {!!item.history.length && <details><summary>Activity</summary><ul>{item.history.map((event, index) => <li key={index}>{formatDate(event.at)} · {label(event.status)} {event.note}
        {event.file_id && <a className="text-link" href={'/api' + lanePath(lane) + '/files/' + event.file_id}> Download attachment</a>}
        {event.document_id && <Link className="text-link" to={`/${role}/cases/${lane.case_id}/documents?document=${event.document_id}`}> View case record</Link>}</li>)}</ul></details>}
      {!closed && item.status !== 'accepted' && (role === 'citizen' || ['submitted', 'unavailable'].includes(item.status)) && <details><summary>{role === 'citizen' ? 'Respond to item' : 'Review item'}</summary>
        <form onSubmit={event => { event.preventDefault(); const fields = new FormData(event.currentTarget); const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement
          const attachment = String(fields.get('attachment') ?? '').split(':')
          void action(() => messaging.item(lane, value.id, item.id, { action: button.value, note: fields.get('note'),
            ...(button.value === 'submit' && attachment[1] ? { [attachment[0]]: attachment[1] } : {}) }), 'Evidence item updated.') }}>
          <label>{role === 'citizen' ? 'Explanation' : 'Review note'}<textarea name="note" maxLength={1200} rows={2} /></label>
          {role === 'citizen' && <label>Attach a case record or a file sent above<select name="attachment"><option value="">No attachment</option>
            {documents.map(file => <option key={file.id} value={'document_id:' + file.id}>{file.original_name}</option>)}
            {files.map(file => <option key={file.id} value={'file_id:' + file.id}>{file.name} · message attachment</option>)}</select></label>}
          <div className="phase-actions">{role === 'citizen' ? <><button type="submit" value="submit" disabled={busy} className="button button-primary button-small">Submit item</button>
            <button type="submit" value="unavailable" disabled={busy} className="button button-outline button-small">Mark unavailable</button></> : <>
            {item.status === 'submitted' && <button type="submit" value="accept" disabled={busy} className="button button-primary button-small">Accept item</button>}
            <button type="submit" value="clarify" disabled={busy} className="button button-outline button-small">Ask for clarification</button></>}</div>
        </form></details>}</div>)}
    {!closed && role === 'advocate' && <button type="button" className="text-link" disabled={busy} onClick={() => void action(() => messaging.cancel(lane, value.id), 'Request cancelled.')}>Cancel request</button>}
  </article>
}
