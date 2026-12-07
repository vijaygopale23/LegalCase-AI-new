import { lazy, Suspense, useCallback, useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useResource } from '../resources'
import { ResourceState, formatDate } from '../ui'
import { ActionFeedback, Badge, useAction } from '../workbench/common'
import { inquiry } from './inquiry-api'
import type { Inquiry, Target } from './inquiry-api'
import { Evidence, Gaps, OfficialSources, References, ReviewControl, Section, smallButton, StressTest } from './inquiry-evidence'
import type { SaveReview } from './inquiry-evidence'
import './inquiry.css'
import { SavedResearch } from './research-chat'

const Map = lazy(() => import('./inquiry-map').then(module => ({ default: module.InquiryMap })))

function useInquiry(caseId: string) {
  return useResource(useCallback((signal: AbortSignal) => inquiry.read(caseId, signal), [caseId]))
}

function Investigation({ value, caseId, save, busy }: { value: Inquiry; caseId: string; save: SaveReview; busy: boolean }) {
  const claims = new globalThis.Map(value.findings.map(row => [row.claim.id, row]))
  const casePath = '/advocate/cases/' + caseId
  const { hash } = useLocation()
  return <>
    <Section id="issues" title="Legal issues and requirement–evidence mapping">
      {value.issues.length ? <ul className="professional-list">{value.issues.map(issue => <li key={issue.id} id={'issue-' + issue.id}>
        <h3>{issue.question}</h3><p className="muted">{issue.character}</p><p>{issue.assessment}</p>
        {issue.claim_ids.length > 0 && <details className="professional-source"><summary>Material facts and related claims</summary>
          <ul>{issue.claim_ids.map(id => <li key={id}><Link className="text-link" to={casePath + '/evidence-analysis#claim-' + id}>
            {claims.get(id)?.claim.description}</Link></li>)}</ul></details>}
        {issue.supporting.length > 0 && <><h4>Supporting evidence</h4><References sources={issue.supporting} caseId={caseId} /></>}
        {issue.opposing.length > 0 && <><h4>Conflicting evidence</h4><References sources={issue.opposing} caseId={caseId} /></>}
        {issue.missing.length > 0 && <p><strong>Information required</strong> {issue.missing.join(' · ')}</p>}
        {issue.requirements.map(item => <div className="inquiry-provision" key={item.topic}>
          <div className="workspace-title"><strong>{item.heading}</strong><Badge status={item.assessment} /></div>
          <p>{item.explanation}</p><p>{item.requirement}</p>
          {item.claims.length > 0 && <details className="professional-source"><summary>Facts and evidence for this requirement</summary>
            <ul>{item.claims.map((claim, index) => <li key={index}>{claim}</li>)}</ul>
            {item.support.length > 0 && <><h4>Supporting records</h4><References sources={item.support} caseId={caseId} /></>}
            {item.conflict.length > 0 && <><h4>Conflicting records</h4><References sources={item.conflict} caseId={caseId} /></>}
            {item.missing.length > 0 && <p><strong>Still required</strong> {item.missing.join(' · ')}</p>}
          </details>}
          <OfficialSources items={item.sources} />
        </div>)}
      </li>)}</ul> : <p className="muted">The available material has not yielded a reviewable legal issue.</p>}
    </Section>
    {Object.keys(value.judgment).length > 0 && <Section id="judgment" title="Findings from the uploaded judgment">
      {Object.entries(value.judgment).map(([group, rows]) => <details key={group} className="professional-source"
        open={group === 'Court reasoning' || group === 'Operative result' || rows.some(row => hash === '#judgment-' + row.key)}>
        <summary>{group}</summary><ul className="professional-list">{rows.map(row => <li key={row.key} id={'judgment-' + row.key}>
          <strong>{row.label}</strong><p className="muted">{row.status}</p><p>{row.value}</p>
          <References sources={[row.source]} caseId={caseId} />
          <ReviewControl key={row.professional.review?.reviewed_at ?? row.professional.id}
            target={row.professional} caseId={caseId} save={save} busy={busy} /></li>)}</ul>
      </details>)}<p className="muted">Check the original decision and the scope of any reasoning before relying on it.</p>
    </Section>}
    <Section id="precedents" title="Relevant judgments and precedents">
      {value.precedents.length ? <ul className="professional-list">{value.precedents.map(item => <li key={item.citation}>
        <h3>{item.title}</h3><p className="muted">{item.court} · {item.citation} · {item.date}</p>
        <p><strong>Issue</strong> {item.legal_issue}</p><p><strong>Material facts</strong> {item.facts}</p>
        <p><strong>Principle</strong> {item.principle}</p><p><strong>Reasoning</strong> {item.reasoning}</p><p><strong>Decision</strong> {item.decision}</p>
        <div className="form-columns"><p><strong>Similarities</strong> {item.similarity}</p><p><strong>Differences</strong> {item.difference}</p></div>
        <p>{item.relevance}</p><p className="muted">{item.limitations}</p><References sources={item.sources} caseId={caseId} />
      </li>)}</ul> : <p>No independently retrieved precedent has sufficient support in the current corpus for these issues.</p>}
    </Section>
    <Section id="jurisdiction" title="Jurisdiction and limitation considerations">
      {value.procedure.length ? <ul className="professional-list">{value.procedure.map(item => <li key={item.title}>
        <strong>{item.title}</strong><p>{item.assessment}</p><OfficialSources items={item.sources} />
      </li>)}</ul> : <p>The record and available sources leave forum and deadlines for professional verification.</p>}
    </Section>
    <StressTest value={value} caseId={caseId} strategy />
    {value.strategies.length > 0 && <Section id="approaches" title="Possible approaches">
      <ul className="professional-list">{value.strategies.map(item => <li key={item.issue_id}>
        <strong>{item.title}</strong><p>{item.objective}</p>
        <p><strong>Practical step</strong> {item.step}</p><p><strong>Limitation</strong> {item.weakness}</p>
        <References sources={item.sources} caseId={caseId} /><OfficialSources items={item.law} />
        <a className="text-link" href={'#issue-' + item.issue_id}>Review legal issue</a>
      </li>)}</ul>
    </Section>}
    <Gaps value={value} caseId={caseId} investigation />
    <Section id="sources" title="Verified research sources">
      <p>{value.coverage || 'No public research sources are available for this view.'}</p>
      <OfficialSources items={Array.from(new globalThis.Map(value.issues.flatMap(item => item.requirements).flatMap(item => item.sources)
        .concat(value.procedure.flatMap(item => item.sources)).map(item => [item.id, item])).values())} />
    </Section>
  </>
}

export function AdvocateInquiry({ caseId, section }: { caseId: string; section: string }) {
  const { data, setData, error, retry } = useInquiry(caseId)
  const { hash } = useLocation()
  const action = useAction()
  useEffect(() => {
    if (!data || !hash) return
    const frame = requestAnimationFrame(() => document.getElementById(hash.slice(1))?.scrollIntoView())
    return () => cancelAnimationFrame(frame)
  }, [data, hash])
  if (!data) return <ResourceState label="professional investigation" error={error} retry={retry} />
  const save = (target: Target, body: object) => {
    void action.run(async () => setData(await inquiry.review(caseId, target.id, body)), 'Professional review saved.')
  }
  return <div className="phase-stack professional inquiry">
    <ActionFeedback action={action} />
    <div className="inquiry-map-tools"><button className={smallButton} onClick={() => void action.run(async () =>
      setData(await inquiry.read(caseId)), 'Current investigation loaded.')} disabled={action.busy}>Refresh findings</button>
      {action.busy && <span role="status">Working…</span>}</div>
    {section !== 'evidence-analysis' && data.notice && <p className="muted">{data.notice}</p>}
    {section === 'evidence-analysis' && <Evidence value={data} caseId={caseId} save={save} busy={action.busy} />}
    {section === 'investigation' && <><Investigation value={data} caseId={caseId} save={save} busy={action.busy} />
      {data.coverage && <SavedResearch caseId={caseId} />}</>}
    {section === 'mind-map' && <Suspense fallback={<p role="status">Loading evidence map…</p>}><Map graph={data.graph} caseId={caseId} /></Suspense>}
  </div>
}

export function InquiryChanges({ caseId }: { caseId: string }) {
  const { data, error, retry } = useInquiry(caseId)
  if (!data) return <ResourceState label="investigation updates" error={error} retry={retry} />
  if (data.shared) return null
  return <Section id="investigation-updates" title="Changes to evidence and legal findings">
    {!data.changes.length && <p>No changes have been recorded since the investigation baseline.</p>}
    {data.changes.map(update => <details key={update.at} className="professional-source">
      <summary>{formatDate(update.at)} · {update.changes.length} changes</summary>
      <ul className="professional-list">{update.changes.map((row, index) => <li key={index}>
        <strong>{row.title}</strong><p>{row.group} · {row.action}</p>
        {row.before && <p>Previous · {row.before}</p>}{row.after && <p>Current · {row.after}</p>}
        <References sources={row.sources} caseId={caseId} />
      </li>)}</ul>
    </details>)}
    {data.stale_drafts.length > 0 && <p>Evidence or reviews have changed since these reports were generated. {' '}
      <Link className="text-link" to={'/advocate/cases/' + caseId + '/reports-drafts'}>{data.stale_drafts.map(item => item.title).join(', ')}</Link></p>}
  </Section>
}
