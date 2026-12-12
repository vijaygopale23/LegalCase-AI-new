import { ArrowRight } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { request } from '../api'
import { CitizenSources, CitizenStatus, CitizenSurface, ViewSwitch, useCitizenView } from '../citizen-ui'
import { preparationApi } from '../preparation/api'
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

const groups: { title: string; states: Status[]; tone: 'good' | 'attention' | 'danger' }[] = [
  { title: 'Supported by records', states: ['supported'], tone: 'good' },
  { title: 'Needs clarification', states: ['partially_supported', 'needs_clarification', 'unverified'], tone: 'attention' },
  { title: 'Conflicting information', states: ['conflicting'], tone: 'danger' },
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

function ClaimReview({ row, id, onSave }: { row: Row; id: string; onSave: (result: Investigation) => void }) {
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

  return <details className="cit-source">
      <summary>Why this finding? · Sources and review</summary>
      <div className="evidence-details">
        <p>{row.explanation}</p>
        {row.action && <p className="muted">{row.action}</p>}
        <h3>Original source</h3><SourceList items={row.claim.sources} caseId={id} role="citizen" />
        {row.supports.length > 0 && <><h3>{row.status === 'partially_supported' ? 'Related records' : 'Supporting records'}</h3><Links items={row.supports} id={id} /></>}
        {row.conflicts.length > 0 && <><h3>Conflicting accounts</h3><Links items={row.conflicts} id={id} /></>}
        {row.qualifying.length > 0 && <><h3>Qualifying records</h3><Links items={row.qualifying} id={id} /></>}
        {!row.supports.length && !row.conflicts.length && !row.qualifying.length && <p className="muted">The account is available. Independent evidence is insufficient to fully explain this finding.</p>}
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
}

function ClaimTable({ rows, id, tone, detailed, onSave }: {
  rows: Row[]; id: string; tone: 'good' | 'attention' | 'danger'; detailed: boolean; onSave: (result: Investigation) => void
}) {
  return <div className="cit-evidence-table" tabIndex={0} role="region" aria-label="Evidence findings table">
    <table><thead><tr>{['Important fact', 'Status', 'Supporting record', 'Action'].map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead>
      <tbody>{rows.map(row => {
        const sources = (row.status === 'supported' ? row.supports.flatMap(item => item.sources) : row.claim.sources).filter(item => item.kind === 'document')
        const first = sources[0] ?? row.claim.sources[0]
        return <tr key={row.claim.id} id={'claim-' + row.claim.id}>
          <th scope="row">{row.claim.description}{detailed && <p className="muted">{row.claim.atom.party}</p>}</th>
          <td><CitizenStatus tone={tone}>{statuses[row.status]}</CitizenStatus>
            {row.review === 'reconsider' ? <p className="muted">Evidence changed since review</p> : row.review === 'reviewed' && <p className="muted">Reviewed by you</p>}</td>
          <td>{first ? <><strong>{first.title}</strong><CitizenSources items={[first]} caseId={id} label={first.locator ?? 'View source'} /></> : 'No linked record'}</td>
          <td><ClaimReview row={row} id={id} onSave={onSave} /></td>
        </tr>
      })}</tbody>
    </table>
  </div>
}

function Timeline({ items, caseId }: { items: Investigation['timeline']; caseId: string }) {
  return <ol className="cit-timeline">{items.map((item, index) => <li key={index}>
    {item.date && <strong className="cit-event-date">{item.date}</strong>}
    <div className="evidence-heading"><strong>{item.title}</strong>
      <CitizenStatus tone={item.status === 'disputed' ? 'danger' : 'neutral'}>{timelineLabel[item.status]}</CitizenStatus></div>
    {item.description !== item.title && <p>{item.description}</p>}
    <CitizenSources items={item.sources} caseId={caseId} label={item.sources[0]?.title ?? 'Event sources'} />
  </li>)}</ol>
}

export function CitizenEvidence({ caseId }: { caseId: string }) {
  const load = useCallback((signal: AbortSignal) =>
    request<Investigation>(investigationPath(caseId), 'GET', undefined, signal), [caseId])
  const result = useResource(load)
  const comparisons = useResource(useCallback((signal: AbortSignal) => preparationApi.documents(caseId, signal), [caseId]))
  const action = useAction()
  const view = useCitizenView()
  const { hash } = useLocation()
  const [limit, setLimit] = useState(12)
  const data = result.data
  useEffect(() => {
    if (hash && data) requestAnimationFrame(() => document.getElementById(hash.slice(1))?.scrollIntoView({ block: 'start' }))
  }, [data, hash])
  if (!data) return <ResourceState label="case evidence" error={result.error} retry={result.retry} />
  const described = (row: Row) => row.claim.description.trim().toLocaleLowerCase()
  const different = (rows: Row[]) => rows.filter((row, index) => rows.findIndex(item => described(item) === described(row) &&
    item.claim.atom.party === row.claim.atom.party && item.claim.atom.event === row.claim.atom.event) === index)
  const dated = data.timeline.filter(item => item.date && item.status !== 'approximate')
  const undated = data.timeline.filter(item => !item.date || item.status === 'approximate')
  const questions = data.gaps.filter(item => item.could_be_questioned)
  const unresolved = data.counts.unverified + data.counts.partially_supported + data.counts.needs_clarification + data.counts.conflicting

  return <div className="phase-stack citizen-evidence">
    <div id="evidence-overview"><CitizenSurface title="What the records show" aside={<ViewSwitch {...view} />}>
      <p className="muted">{data.notice || 'Support reflects the current records. Check the original sources before relying on a finding.'}</p>
      <nav className="phase-actions cit-jump-links" aria-label="Evidence sections">
        <a href="#claim-verification" className="text-link">Findings</a><a href="#discrepancies" className="text-link">Compare records</a>
        <a href="#case-timeline" className="text-link">Timeline</a><a href="#evidence-gaps" className="text-link">Evidence gaps</a>
      </nav>
    </CitizenSurface></div>
    <section id="claim-verification" className="cit-surface">
      {groups.map(group => {
        const all = data.findings.filter(row => group.states.includes(row.status))
        const selected = all.find(row => hash === '#claim-' + row.claim.id)
        const rows = (view.detailed ? all : different(all)).slice(0, view.detailed ? limit : 3)
        if (selected && !rows.includes(selected)) rows.push(selected)
        return <section key={group.title} className="cit-check-group">
          <h2>{group.title} <span className="muted">({all.length})</span></h2>
          {rows.length ? <ClaimTable rows={rows} id={caseId} tone={group.tone} detailed={view.detailed} onSave={result.setData} /> :
            <p className="muted">No findings in this group.</p>}
          {all.length > rows.length && <button type="button" className="button button-text" onClick={() => view.detailed ? setLimit(limit + 12) : view.change(true)}>Show more findings</button>}
        </section>
      })}
      {data.previous_reviews.length > 0 && <details className="phase-details"><summary>Reviews of claims no longer in scope</summary>
        <ul className="evidence-rows">{data.previous_reviews.map((item, i) => <li key={i}>{item}</li>)}</ul></details>}
    </section>
    <section id="discrepancies" className="cit-surface">
      <div className="cit-section-title"><h2>Compare documents and accounts</h2></div>
      {data.discrepancies.length ? <ul className="evidence-rows">{(view.detailed ? data.discrepancies : data.discrepancies.slice(0, 3)).map(item => <li key={item.id}>
        <div className="evidence-heading"><strong>{item.title}</strong><span className={'evidence-status ' + (item.kind === 'direct_conflict' ? 'conflicting' : 'needs_clarification')}>
          {item.kind === 'direct_conflict' ? 'Direct conflict' : 'Unresolved discrepancy'}</span></div>
        <div className="evidence-compare">{[item.first, item.second].map((side, index) => <div key={index}>
          <h3>{side.sources[0]?.title ?? (index === 0 ? 'First account' : 'Second account')}</h3><p>{side.statement}</p>
          <CitizenSources items={side.sources} caseId={caseId} />
        </div>)}</div>
        <p>{item.reason}</p><p><strong>What would help</strong> {item.action}</p>
        {item.assistance && <p className="muted">{item.assistance}</p>}
      </li>)}</ul> : <p className="muted">No comparable conflicts or discrepancies were identified in the current records.</p>}
      {!comparisons.data ? <ResourceState label="related documents" error={comparisons.error} retry={comparisons.retry} /> :
        <ul className="evidence-rows">{(view.detailed ? comparisons.data.findings : comparisons.data.findings.slice(0, 3)).map((finding, index) =>
          <li key={index}><strong>{finding.label}</strong><p>{finding.detail}</p><CitizenSources items={finding.sources} caseId={caseId} /></li>)}</ul>}
      {!view.detailed && (data.discrepancies.length > 3 || (comparisons.data?.findings.length ?? 0) > 3) &&
        <button type="button" className="button button-text" onClick={() => view.change(true)}>Show more comparisons</button>}
      {view.detailed && data.can_use_gemini && <button className="button button-outline button-small" disabled={action.busy} onClick={() => void action.run(async () =>
        result.setData(await request<Investigation>(investigationPath(caseId) + '/assist', 'POST')))}>
        {action.busy ? 'Comparing fictional excerpts…' : 'Compare bundled fictional excerpts with Gemini'}</button>}
      <ActionFeedback action={action} />
      {data.assistance_notice && <p className="muted" role="status">{data.assistance_notice}</p>}
    </section>
    <section id="case-timeline" className="cit-surface"><div className="cit-section-title"><h2>Case timeline</h2></div>
      {dated.length ? <Timeline items={dated} caseId={caseId} /> : <p className="muted">No incident dates are recorded in the current material.</p>}
      {undated.length > 0 && <details className="phase-details"><summary>Uncertain or missing dates ({undated.length})</summary>
        <Timeline items={undated} caseId={caseId} /></details>}
    </section>
    <section id="evidence-gaps" className="cit-surface"><div className="cit-section-title"><h2>What needs more evidence?</h2></div>
      {data.gaps.length ? <ul className="evidence-rows">{(view.detailed ? data.gaps : data.gaps.slice(0, 3)).map((gap, index) => <li key={index}>
        <div className="evidence-heading"><strong>{gap.title}</strong><span className="evidence-status">{gap.priority}</span></div>
        {view.detailed && <p className="muted">{gap.issue}</p>}<p>{gap.reason}</p>
        {gap.sources.length > 0 && <details><summary>Related sources</summary><SourceList items={gap.sources} caseId={caseId} role="citizen" /></details>}
        <p>{gap.action}</p><div className="phase-actions">
          <Link to={actionPath(caseId, gap.target)} className="button button-outline button-small">{gap.target === 'documents' ? 'Open document upload' : 'Open Preparation'}</Link>
          {gap.claim_id && data.findings.some(item => item.claim.id === gap.claim_id) &&
            <a className="text-link" href={'#claim-' + gap.claim_id}>Review related claim</a>}
        </div>
      </li>)}</ul> : <p className="muted">No specific gaps were identified in the current material. You can add records as they become available.</p>}
      {!view.detailed && data.gaps.length > 3 && <button type="button" className="button button-text" onClick={() => view.change(true)}>Show all evidence gaps</button>}
      {questions.length > 0 && <details className="phase-details evidence-stress"><summary>What could be questioned?</summary>
        <p className="muted">These are investigative questions raised by gaps in the current records.</p>
        <ul className="evidence-rows">{(view.detailed ? questions : questions.slice(0, 3)).map(item => <li key={item.title}><strong>{item.could_be_questioned}</strong>
          <p>{item.action}</p></li>)}</ul></details>}
      <div className="evidence-continue"><Link className="button button-primary" to={casePath(caseId) + '/resolution'}>
        Continue to Resolution <ArrowRight size={16} aria-hidden="true" /></Link>
        {unresolved > 0 && <p className="muted">You can continue while these evidence questions remain open.</p>}</div>
    </section>
  </div>
}
