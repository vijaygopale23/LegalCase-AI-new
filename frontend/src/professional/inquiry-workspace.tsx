import { lazy, Suspense, useCallback, useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useResource } from '../resources'
import { ResourceState } from '../ui'
import { CitizenStatus } from '../citizen-ui'
import { WhatIfAnalysis } from '../components/explainability'
import { ActionFeedback, Badge, useAction } from '../workbench/common'
import { inquiry } from './inquiry-api'
import type { Inquiry, Target } from './inquiry-api'
import { Evidence, Gaps, OfficialSources, References, ReviewControl, Section, smallButton } from './inquiry-evidence'
import type { SaveReview } from './inquiry-evidence'
import './inquiry.css'
import { SavedResearch } from './research-chat'

const Map = lazy(() => import('./inquiry-map').then(module => ({ default: module.InquiryMap })))

function useInquiry(caseId: string, graph: boolean) {
  return useResource(useCallback((signal: AbortSignal) => inquiry.read(caseId, signal, graph), [caseId, graph]))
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
        {(issue.supporting.length > 0 || issue.opposing.length > 0) && <details className="professional-source"><summary>Supporting and opposing records</summary>
          {issue.supporting.length > 0 && <><h4>Supporting evidence</h4><References sources={issue.supporting} caseId={caseId} /></>}
          {issue.opposing.length > 0 && <><h4>Conflicting evidence</h4><References sources={issue.opposing} caseId={caseId} /></>}
        </details>}
        {issue.missing.length > 0 && <p><strong>Information required</strong> {issue.missing.join(' · ')}</p>}
        {issue.requirements.map(item => <div className="inquiry-provision" key={item.topic}>
          <div className="workspace-title"><strong>{item.heading}</strong><Badge status={item.assessment} /></div>
          <p>{item.explanation}</p><details className="professional-source"><summary>Legal requirement and source</summary>
          <p>{item.requirement}</p><OfficialSources items={item.sources} /></details>
          {item.claims.length > 0 && <details className="professional-source"><summary>Facts and evidence for this requirement</summary>
            <ul>{item.claims.map((claim, index) => <li key={index}>{claim}</li>)}</ul>
            {item.support.length > 0 && <><h4>Supporting records</h4><References sources={item.support} caseId={caseId} /></>}
            {item.conflict.length > 0 && <><h4>Conflicting records</h4><References sources={item.conflict} caseId={caseId} /></>}
            {item.missing.length > 0 && <p><strong>Still required</strong> {item.missing.join(' · ')}</p>}
          </details>}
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
        <p><strong>Principle</strong> {item.principle}</p><p>{item.relevance}</p>
        <div className="pro-pair"><div><strong>Similarities</strong><p>{item.similarity}</p></div><div><strong>Differences</strong><p>{item.difference}</p></div></div>
        <p className="muted">{item.limitations}</p><details className="professional-source"><summary>Decision, reasoning and original sources</summary>
          <p>{item.legal_issue}</p><p>{item.facts}</p><p>{item.reasoning}</p><p>{item.decision}</p>
          <References sources={item.sources} caseId={caseId} /></details>
      </li>)}</ul> : <p>No independently retrieved precedent has sufficient support in the current corpus for these issues.</p>}
    </Section>
    <Section id="jurisdiction" title="Jurisdiction and limitation considerations">
      {value.procedure.length ? <ul className="professional-list">{value.procedure.map(item => <li key={item.title}>
        <strong>{item.title}</strong><p>{item.assessment}</p><OfficialSources items={item.sources} />
      </li>)}</ul> : <p>The record and available sources leave forum and deadlines for professional verification.</p>}
    </Section>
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

export function AdvocateInquiry({ caseId, section, hasReportedAccount }: { caseId: string; section: string; hasReportedAccount: boolean }) {
  const map = section === 'mind-map'
  const { data, setData, error, retry } = useInquiry(caseId, map)
  const { hash } = useLocation()
  const action = useAction()
  useEffect(() => {
    if (!data || !hash) return
    const frame = requestAnimationFrame(() => document.getElementById(hash.slice(1))?.scrollIntoView())
    return () => cancelAnimationFrame(frame)
  }, [data, hash])
  if (!data) return <ResourceState label="professional investigation" error={error} retry={retry} />
  const save = (target: Target, body: object) => {
    void action.run(async () => setData(await inquiry.review(caseId, target.id, body, map)), 'Professional review saved.')
  }
  const targets: Record<string, Target> = {}
  if (map) {
    for (const row of data.findings) targets['claim:' + row.claim.id] = row.professional
    for (const row of data.comparisons) targets['conflict:' + row.id] = row.professional
    for (const row of data.events) if (row.professional) targets['event:' + row.id] = row.professional
    for (const rows of Object.values(data.judgment)) for (const row of rows) targets['judicial:' + row.key] = row.professional
  }
  return <div className="phase-stack professional inquiry">
    <ActionFeedback action={action} />
    <div className="inquiry-map-tools"><button className={smallButton} onClick={() => void action.run(async () =>
      setData(await inquiry.read(caseId, undefined, map)), 'Current investigation loaded.')} disabled={action.busy}>Refresh findings</button>
      {section === 'investigation' && hasReportedAccount && <WhatIfAnalysis caseId={caseId} />}
      {action.busy && <span role="status">Working…</span>}</div>
    {section !== 'evidence-analysis' && data.notice && <p className="muted">{data.notice}</p>}
    {section === 'evidence-analysis' && <Evidence value={data} caseId={caseId} save={save} busy={action.busy} />}
    {section === 'investigation' && <><Investigation value={data} caseId={caseId} save={save} busy={action.busy} />
      {data.coverage && <SavedResearch caseId={caseId} />}</>}
    {map && <Suspense fallback={<p role="status">Loading evidence map…</p>}><Map graph={data.graph} caseId={caseId} targets={targets}
      save={save} busy={action.busy} allowExport={async () => {
        const latest = await inquiry.read(caseId, undefined, true)
        return !!latest.graph && latest.revision === data.revision && JSON.stringify(latest.graph) === JSON.stringify(data.graph)
      }} /></Suspense>}
  </div>
}

export function InquiryChanges({ caseId }: { caseId: string }) {
  const { data, error, retry } = useInquiry(caseId, false)
  if (!data) return <ResourceState label="investigation updates" error={error} retry={retry} />
  const timestamp = (date: string) => new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' }).format(new Date(date))
  return <Section id="investigation-updates" title="Changes to evidence and legal findings">
    {!data.changes.length && <p>No changes have been recorded since the investigation baseline.</p>}
    {data.changes.map(update => <details key={update.at} className="professional-source pro-case-update">
      <summary><time dateTime={update.at}>{timestamp(update.at)}</time> · {update.changes.length} changes</summary>
      <ul>{update.changes.slice(0, 3).map((row, i) => <li key={i}><CitizenStatus tone={row.action === 'added' ? 'good' : 'info'}>
        {row.action}</CitizenStatus> {row.title}</li>)}</ul>
      <ul className="professional-list">{update.changes.map((row, index) => <li key={index}>
        <strong>{row.title}</strong><p>{row.group} · {row.action}</p>
        {row.before !== row.after && <div className="pro-pair">{row.before && <div><strong>Previous</strong><p>{row.before}</p></div>}
          {row.after && <div><strong>Current</strong><p>{row.after}</p></div>}</div>}
        <References sources={row.sources} caseId={caseId} />
      </li>)}</ul>
    </details>)}
    {!!data.changes.length && <Link className="text-link" to={'/advocate/cases/' + caseId + '/evidence-analysis#review'}>Review affected findings</Link>}
    {data.stale_drafts.length > 0 && <p>Evidence or reviews have changed since these reports were generated. {' '}
      <Link className="text-link" to={'/advocate/cases/' + caseId + '/reports-drafts'}>{data.stale_drafts.map(item => item.title).join(', ')}</Link></p>}
  </Section>
}
