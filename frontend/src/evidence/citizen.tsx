import { ArrowRight } from 'lucide-react'
import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { request } from '../api'
import { useResource } from '../resources'
import { ResourceState } from '../ui'
import { ActionFeedback, SourceList, useAction } from '../workbench/common'
import type { Source } from '../workbench/api'
import './styles.css'

const statuses = {
  supported: 'Supported',
  partially_supported: 'Partially supported',
  needs_clarification: 'Needs clarification',
  conflicting: 'Conflicting evidence',
  unverified: 'Unverified',
}
type Status = keyof typeof statuses
type EvidenceLink = { statement: string; sources: Source[] }
type Row = {
  claim: { id: string; description: string; atom: { party: string; event: string }; sources: Source[] }
  status: Status
  supports: EvidenceLink[]
  conflicts: EvidenceLink[]
  qualifying: EvidenceLink[]
  explanation: string
  action: string
  revision: string
  review: 'unreviewed' | 'reviewed' | 'reconsider'
  review_note: string
  clarification: string
}
type Gap = {
  title: string; issue: string; reason: string; priority: 'Important' | 'Recommended'
  action: string; target: 'preparation' | 'documents'; claim_id: string | null; sources: Source[]
  could_be_questioned: string
}
type Investigation = {
  counts: Record<Status, number>; findings: Row[]; gaps: Gap[]; previous_reviews: string[]
  discrepancies: { id: string; title: string; kind: 'direct_conflict' | 'unresolved_discrepancy'; first: EvidenceLink
    second: EvidenceLink; reason: string; action: string; assistance: string }[]
  timeline: { title: string; date: string; description: string; parties: string[]; sources: Source[]
    status: 'reported' | 'document-supported' | 'approximate' | 'disputed' | 'unknown' }[]
  notice: string; assistance_notice: string; can_use_gemini: boolean
}

const sections = [
  ['evidence-overview', 'Evidence overview'], ['claim-verification', 'Claim verification'],
  ['discrepancies', 'Important discrepancies'], ['case-timeline', 'Case timeline'],
  ['evidence-gaps', 'Missing evidence and recommended actions'],
]
const investigationPath = (id: string) => '/cases/' + id + '/investigation'
const casePath = (id: string) => '/citizen/cases/' + id
const actionPath = (id: string, target: Gap['target']) => casePath(id) + '/' + target + (target === 'documents' ? '#document-upload' : '')
const timelineLabel = { reported: 'Reported', 'document-supported': 'Document-supported', approximate: 'Approximate', disputed: 'Disputed', unknown: 'Date unknown' }

function Links({ items, id }: { items: EvidenceLink[]; id: string }) {
  return <ul className="evidence-links">{items.map((item, index) => <li key={index}>
    <p>{item.statement}</p><SourceList items={item.sources} caseId={id} role="citizen" />
  </li>)}</ul>
}

function ClaimRow({ row, id, onSave }: { row: Row; id: string; onSave: (result: Investigation) => void }) {
  const action = useAction()
  const mine = row.claim.atom.party === 'Citizen' && row.claim.sources.some(source => source.kind !== 'document')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    await action.run(async () => {
      onSave(await request<Investigation>(investigationPath(id) + '/reviews/' + row.claim.id, 'PUT', {
        revision: row.revision, note: String(form.get('note') ?? ''), clarification: String(form.get('clarification') ?? ''),
      }))
    }, 'Review saved.')
  }

  return <li id={'claim-' + row.claim.id}>
    <div className="evidence-heading"><strong>{row.claim.description}</strong>
      <span className={'evidence-status ' + row.status}>{statuses[row.status]}</span></div>
    <p className="muted">Source position · {row.claim.atom.party}{row.review === 'reviewed' ? ' · Reviewed by you' : row.review === 'reconsider' ? ' · Evidence changed since review' : ''}</p>
    <p>{row.explanation}</p>
    {row.action && <p className="muted">{row.action}</p>}
    <details>
      <summary>Sources and review</summary>
      <div className="evidence-details">
        <h3>Original source</h3><SourceList items={row.claim.sources} caseId={id} role="citizen" />
        {row.supports.length > 0 && <><h3>{row.status === 'partially_supported' ? 'Related records' : 'Supporting records'}</h3><Links items={row.supports} id={id} /></>}
        {row.conflicts.length > 0 && <><h3>Conflicting accounts</h3><Links items={row.conflicts} id={id} /></>}
        {row.qualifying.length > 0 && <><h3>Qualifying records</h3><Links items={row.qualifying} id={id} /></>}
        <ActionFeedback action={action} />
        <form className="form-stack evidence-review" key={row.revision + row.review_note + row.clarification} onSubmit={event => void submit(event)}>
          <label>Review note <span className="optional-label">Optional</span><textarea name="note" rows={2} maxLength={2200} defaultValue={row.review_note} /></label>
          {mine && <label>Clarify your account <span className="optional-label">Optional</span><textarea name="clarification" rows={2} maxLength={2200}
            placeholder="Describe the event or value you are clarifying." defaultValue={row.clarification} /></label>}
          <button className="button button-outline button-small w-fit" disabled={action.busy} type="submit">
            {action.busy ? 'Saving…' : 'Save review'}</button>
        </form>
      </div>
    </details>
  </li>
}

function Timeline({ items, caseId }: { items: Investigation['timeline']; caseId: string }) {
  return <ol className="evidence-timeline">{items.map((item, index) => <li key={index}>
    <div className="evidence-heading"><strong>{item.date ? item.date + ' · ' : ''}{item.title}</strong>
      <span className={'evidence-status ' + (item.status === 'disputed' ? 'conflicting' : '')}>{timelineLabel[item.status]}</span></div>
    <p>{item.description}</p><p className="muted">{item.parties.join(' · ')}</p>
    <details><summary>Event sources</summary><SourceList items={item.sources} caseId={caseId} role="citizen" /></details>
  </li>)}</ol>
}

export function CitizenEvidence({ caseId }: { caseId: string }) {
  const load = useCallback((signal: AbortSignal) =>
    request<Investigation>(investigationPath(caseId), 'GET', undefined, signal), [caseId])
  const result = useResource(load)
  const action = useAction()
  const [limit, setLimit] = useState(12)
  const [filter, setFilter] = useState<Status | 'all'>('all')
  const data = result.data
  if (!data) return <ResourceState label="case evidence" error={result.error} retry={result.retry} />
  const rows = data.findings.filter(row => filter === 'all' || row.status === filter)
  const dated = data.timeline.filter(item => item.date)
  const undated = data.timeline.filter(item => !item.date)
  const questions = data.gaps.filter(item => item.could_be_questioned)
  const unresolved = data.counts.unverified + data.counts.partially_supported + data.counts.needs_clarification + data.counts.conflicting

  return <div className="phase-stack citizen-evidence">
    <nav aria-label="Evidence sections" className="evidence-section-links">{sections.map(([id, label]) =>
      <a key={id} href={'#' + id} className="text-link">{label}</a>)}</nav>
    <section id="evidence-overview" className="panel detail-panel">
      <h2>Evidence overview</h2>
      <p>{data.findings.length ? unresolved ?
        (data.counts.supported || data.counts.partially_supported ?
          'Some details have matching records. Review the remaining claims to see what is uncertain and which records could help.' :
          'The current records leave the identified claims open. Review the sources and the suggested evidence to gather next.') :
        'Each counted claim has a matching record in the current material. Check the sources before relying on them.' :
        'No factual claims could be identified yet. Add details in Preparation or upload a record to begin.'}</p>
      <dl className="evidence-counts"><div><dt>Claims identified</dt><dd>{data.findings.length}</dd></div>
        {(Object.entries(statuses) as [Status, string][]).map(([status, label]) =>
          <div key={status}><dt>{label}</dt><dd>{data.counts[status]}</dd></div>)}</dl>
      <p className="muted">Support indicates what the available records corroborate. Authenticity and legal outcomes require separate assessment.</p>
      {data.notice && <p className="muted">{data.notice}</p>}
    </section>
    <section id="claim-verification" className="panel detail-panel">
      <div className="evidence-heading"><h2>Claim verification</h2><label>Show <select value={filter} onChange={event => {
        setFilter(event.target.value as Status | 'all')
        setLimit(12)
      }}><option value="all">All claims</option>{Object.entries(statuses).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label></div>
      {rows.length ? <ul className="evidence-rows">{rows.slice(0, limit).map(row =>
        <ClaimRow key={row.claim.id} row={row} id={caseId} onSave={result.setData} />)}</ul> : <p className="muted">No claims match this view.</p>}
      {rows.length > limit && <button className="button button-outline button-small" onClick={() => setLimit(amount => amount + 12)}>Show more claims</button>}
      {data.previous_reviews.length > 0 && <details className="phase-details"><summary>Reviews of claims no longer in scope</summary>
        <ul className="evidence-rows">{data.previous_reviews.map((item, i) => <li key={i}>{item}</li>)}</ul></details>}
    </section>
    <section id="discrepancies" className="panel detail-panel">
      <h2>Important discrepancies</h2>
      {data.discrepancies.length ? <ul className="evidence-rows">{data.discrepancies.map(item => <li key={item.id}>
        <div className="evidence-heading"><strong>{item.title}</strong><span className={'evidence-status ' + (item.kind === 'direct_conflict' ? 'conflicting' : 'needs_clarification')}>
          {item.kind === 'direct_conflict' ? 'Direct conflict' : 'Unresolved discrepancy'}</span></div>
        <div className="evidence-compare">{[item.first, item.second].map((side, index) => <div key={index}>
          <h3>{index === 0 ? 'First account' : 'Second account'}</h3><p>{side.statement}</p>
          <details><summary>View source</summary><SourceList items={side.sources} caseId={caseId} role="citizen" /></details>
        </div>)}</div>
        <p>{item.reason}</p><p><strong>What would help</strong> {item.action}</p>
        {item.assistance && <p className="muted">{item.assistance}</p>}
      </li>)}</ul> : <p className="muted">No comparable conflicts or discrepancies were identified in the current records.</p>}
      {data.can_use_gemini && <button className="button button-outline button-small" disabled={action.busy} onClick={() => void action.run(async () =>
        result.setData(await request<Investigation>(investigationPath(caseId) + '/assist', 'POST')))}>
        {action.busy ? 'Comparing fictional excerpts…' : 'Compare bundled fictional excerpts with Gemini'}</button>}
      <ActionFeedback action={action} />
      {data.assistance_notice && <p className="muted" role="status">{data.assistance_notice}</p>}
    </section>
    <section id="case-timeline" className="panel detail-panel"><h2>Case timeline</h2>
      {dated.length ? <Timeline items={dated} caseId={caseId} /> : <p className="muted">No incident dates are recorded in the current material.</p>}
      {undated.length > 0 && <details className="phase-details"><summary>Events without a date ({undated.length})</summary>
        <Timeline items={undated} caseId={caseId} /></details>}
    </section>
    <section id="evidence-gaps" className="panel detail-panel"><h2>Missing evidence and recommended actions</h2>
      {data.gaps.length ? <ul className="evidence-rows">{data.gaps.map((gap, index) => <li key={index}>
        <div className="evidence-heading"><strong>{gap.title}</strong><span className="evidence-status">{gap.priority}</span></div>
        <p className="muted">{gap.issue}</p><p>{gap.reason}</p>
        {gap.sources.length > 0 && <details><summary>Related sources</summary><SourceList items={gap.sources} caseId={caseId} role="citizen" /></details>}
        <p>{gap.action}</p><div className="phase-actions">
          <Link to={actionPath(caseId, gap.target)} className="button button-outline button-small">{gap.target === 'documents' ? 'Open document upload' : 'Open Preparation'}</Link>
          {gap.claim_id && rows.slice(0, limit).some(item => item.claim.id === gap.claim_id) &&
            <a className="text-link" href={'#claim-' + gap.claim_id}>Review related claim</a>}
        </div>
      </li>)}</ul> : <p className="muted">No specific gaps were identified in the current material. You can add records as they become available.</p>}
      {questions.length > 0 && <details className="phase-details evidence-stress"><summary>What could be questioned?</summary>
        <p className="muted">These are investigative questions raised by gaps in the current records.</p>
        <ul className="evidence-rows">{questions.map(item => <li key={item.title}><strong>{item.could_be_questioned}</strong>
          <p>{item.reason}</p><p>{item.action}</p></li>)}</ul></details>}
      <div className="evidence-continue"><Link className="button button-primary" to={casePath(caseId) + '/resolution'}>
        Continue to Resolution <ArrowRight size={16} aria-hidden="true" /></Link>
        {unresolved > 0 && <p className="muted">You can continue while these evidence questions remain open.</p>}</div>
    </section>
  </div>
}
