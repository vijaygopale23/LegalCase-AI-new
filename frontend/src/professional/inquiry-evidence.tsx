import { useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Badge } from '../workbench/common'
import type { Source } from '../workbench/api'
import type { Inquiry, Issue, LegalSource, Target } from './inquiry-api'
import { Passage, RecordedReview } from './workspace'

export const smallButton = 'button button-outline button-small'
export const short = (text: string) => text.length > 180 ? text.slice(0, 177) + '…' : text
export const label = (text: string) => ({
  direct_conflict: 'Potential direct contradiction', unresolved_discrepancy: 'Unresolved discrepancy',
  unverified: 'Unverified', needs_clarification: 'Needs clarification',
}[text] ?? text.replaceAll('_', ' '))
export type SaveReview = (target: Target, input: object) => void
type Props = { value: Inquiry; caseId: string; save: SaveReview; busy: boolean }

export function References({ sources, caseId }: { sources: Source[]; caseId: string }) {
  return <div>{sources.map((source, index) => <Passage key={source.id + index} source={source} caseId={caseId} />)}</div>
}

export function OfficialSources({ items }: { items: LegalSource[] }) {
  return <div>{items.map(item => <details className="professional-source" key={item.id}>
    <summary>{item.title} · {item.kind === 'guidance' ? 'Official guidance' : (item.kind === 'rules' ? 'Rule ' : 'Section ') + item.section}</summary>
    <blockquote>{item.excerpt}</blockquote>
    <p className="muted">{item.publisher} · {item.jurisdiction} · {item.version}{item.page ? ' · PDF page ' + item.page : ''}
      {item.effective_on ? ' · Effective ' + item.effective_on : ''}{item.retrieved_on ? ' · Retrieved ' + item.retrieved_on : ''}</p>
    <a className="text-link" href={item.link} target="_blank" rel="noopener noreferrer">Open official source</a>
  </details>)}</div>
}

export function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return <section id={id} className="panel detail-panel inquiry-section"><h2>{title}</h2>{children}</section>
}

export function ReviewControl({ target, caseId, save, busy }: { target: Target; caseId: string; save: SaveReview; busy: boolean }) {
  const [decision, setDecision] = useState(target.review?.state ?? 'confirmed')
  return <>
    {target.review && <><RecordedReview review={target.review} caseId={caseId} />
      <References sources={target.review.references} caseId={caseId} /></>}
    <details className="inquiry-review"><summary>{target.review ? 'Update professional review' : 'Review finding'}</summary>
      <form className="form-stack" onSubmit={event => {
        event.preventDefault()
        const data = new FormData(event.currentTarget)
        save(target, { basis: target.basis, state: decision, rationale: data.get('rationale'),
          correction: data.get('correction') ?? '', references: Array.from(new Set(data.getAll('reference'))) })
      }}>
        <label>Decision<select value={decision} onChange={event => setDecision(event.target.value)}>
          <option value="confirmed">Agree with the finding</option><option value="corrected">Correct the finding</option>
          <option value="challenged">Challenge the assessment</option><option value="unresolved">Mark unresolved</option>
        </select></label>
        {decision === 'corrected' && <label>Correction<textarea required rows={2} name="correction" maxLength={1000}
          defaultValue={target.review?.correction} /></label>}
        <label>Professional reasoning<textarea required rows={2} name="rationale" maxLength={2000}
          defaultValue={target.review?.rationale} /></label>
        {target.sources.length > 0 && <fieldset><legend>Attach supporting references</legend>
          {Array.from(new Map(target.sources.map(source => [source.id, source])).values()).slice(0, 12).map(source =>
            <label key={source.id} className="check-row"><input type="checkbox" name="reference" value={source.id}
              defaultChecked={target.review?.references.some(item => item.id === source.id)} />
              {source.title}{source.locator ? ' · ' + source.locator : ''}</label>)}</fieldset>}
        <button className={smallButton} disabled={busy}>Save professional review</button>
      </form>
    </details>
  </>
}

function Claims({ value, caseId, save, busy }: Props) {
  const [status, setStatus] = useState('')
  const [party, setParty] = useState('')
  const [review, setReview] = useState('')
  const [limit, setLimit] = useState(12)
  const { hash } = useLocation()
  const rows = value.findings.filter(row => (!status || row.status === status) && (!party || row.claim.atom.party === party) &&
    (!review || (row.professional.review?.reconsider ? 'reconsider' : row.professional.review ? 'reviewed' : 'unreviewed') === review))
  const issues = new Map(value.issues.map(issue => [issue.id, issue]))
  const visible = rows.slice(0, limit)
  const linked = value.findings.find(item => '#claim-' + item.claim.id === hash)
  if (linked && !visible.includes(linked)) visible.unshift(linked)
  return <Section id="claims" title="Professional claim verification">
    <div className="inquiry-filters">
      <label>Verification<select value={status} onChange={event => setStatus(event.target.value)}>
        <option value="">All statuses</option>{['supported', 'partially_supported', 'conflicting', 'unverified', 'needs_clarification'].map(item =>
          <option value={item} key={item}>{label(item)}</option>)}</select></label>
      <label>Party<select value={party} onChange={event => setParty(event.target.value)}>
        <option value="">All parties</option>{Array.from(new Set(value.findings.map(row => row.claim.atom.party))).map(item =>
          <option key={item}>{item}</option>)}</select></label>
      <label>Professional review<select value={review} onChange={event => setReview(event.target.value)}>
        <option value="">All reviews</option><option value="unreviewed">Unreviewed</option><option value="reviewed">Reviewed</option>
        <option value="reconsider">Reconsideration requested</option></select></label>
    </div>
    {visible.length ? <ul className="professional-list">{visible.map(row =>
      <li id={'claim-' + row.claim.id} key={row.claim.id}>
        <div className="workspace-title"><strong>{row.claim.description}</strong><Badge status={label(row.status)} /></div>
        <p className="muted">{row.claim.atom.party} · {row.character}</p><p>{row.explanation}</p>
        {row.issue_ids.map(id => <p key={id}><Link className="text-link" to={'/advocate/cases/' + caseId + '/investigation#issue-' + id}>{short(issues.get(id)?.question ?? '')}</Link></p>)}
        <References sources={row.claim.sources} caseId={caseId} />
        <div className="form-columns">
          <div><h3>Supporting or qualifying sources</h3>{row.supports.length ?
            row.supports.map(item => <div key={item.claim_id}><p>{item.statement}</p><References sources={item.sources} caseId={caseId} /></div>) : <p>No independent match identified.</p>}</div>
          <div><h3>Opposing sources</h3>{row.conflicts.length ?
            row.conflicts.map(item => <div key={item.claim_id}><p>{item.statement}</p><References sources={item.sources} caseId={caseId} /></div>) : <p>No opposing source identified.</p>}</div>
        </div>
        {row.qualifying.length > 0 && <div><h3>Qualifying records</h3>{row.qualifying.map(item =>
          <div key={item.claim_id}><p>{item.statement}</p><References sources={item.sources} caseId={caseId} /></div>)}</div>}
        {row.action && <p>{row.action}</p>}
        <ReviewControl key={row.professional.review?.reviewed_at ?? row.professional.id} target={row.professional} caseId={caseId} save={save} busy={busy} />
      </li>)}</ul> : <p className="muted">There are no claims matching this view.</p>}
    {limit < rows.length && <button className={smallButton} onClick={() => setLimit(limit + 12)}>Show more claims</button>}
  </Section>
}

function issueLabel(issues: Map<string, Issue>, id: string) {
  return issues.get(id)?.question ?? ''
}

function Matrix({ value, caseId }: Pick<Props, 'value' | 'caseId'>) {
  const [selected, setSelected] = useState('')
  const rows = selected ? value.arguments.filter(row => row.issue_id === selected) : value.arguments
  const issues = new Map(value.issues.map(issue => [issue.id, issue]))
  return <Section id="matrix" title="Argument–Evidence Matrix">
    {value.arguments.length ? <>
      <div className="inquiry-filters"><label>Legal issue<select value={selected} onChange={event => setSelected(event.target.value)}>
        <option value="">All legal issues</option>{value.issues.filter(issue => value.arguments.some(row => row.issue_id === issue.id)).map(issue =>
          <option key={issue.id} value={issue.id}>{short(issue.question)}</option>)}</select></label></div>
      <div className="workspace-table inquiry-table" tabIndex={0} role="region" aria-label="Argument–Evidence Matrix">
        <table><thead><tr><th>Issue and proposition</th><th>Supporting evidence</th><th>Opposing evidence</th><th>Legal requirement and missing evidence</th><th>Assessment and review</th></tr></thead>
          <tbody>{rows.map(row => <tr key={row.issue_id + row.finding_id}>
            <td><strong>{issueLabel(issues, row.issue_id)}</strong><p>{row.proposition}</p><p className="muted">{row.party} · {row.character}</p></td>
            <td>{row.supporting.length ? <References sources={row.supporting} caseId={caseId} /> : 'No independent support identified'}</td>
            <td>{row.opposing.length ? <References sources={row.opposing} caseId={caseId} /> : 'No conflicting source identified'}
              {row.qualifying.length > 0 && <><p>Qualifying records</p><References sources={row.qualifying} caseId={caseId} /></>}</td>
            <td>{issues.get(row.issue_id)?.requirements.map(item => <p key={item.topic}>{item.heading} · {item.assessment}</p>)}
              {row.missing.length > 0 && <ul>{row.missing.map(item => <li key={item}>{item}</li>)}</ul>}</td>
            <td><Badge status={label(row.assessment)} /><p>{row.limitations}</p>
              <Link className="text-link" to={'#claim-' + row.finding_id}>Inspect professional review</Link></td>
          </tr>)}</tbody></table>
      </div></> : <p className="muted">No factual propositions could be mapped to an issue in the current material.</p>}
  </Section>
}

function Comparisons({ value, caseId, save, busy }: Props) {
  return <Section id="contradictions" title="Contradictions and discrepancies">
    {value.comparisons.length ? <ul className="professional-list">{value.comparisons.map(row =>
      <li key={row.id}><div className="workspace-title"><strong>{row.title}</strong><Badge status={label(row.kind)} /></div>
        <div className="form-columns">{[row.first, row.second].map((item, index) => <div key={index}><p>{item.statement}</p>
          <References sources={item.sources} caseId={caseId} /></div>)}</div>
        <p>{row.reason}</p><p>{row.significance}</p><p><strong>Investigate</strong> {row.action}</p>
        <ReviewControl key={row.professional.review?.reviewed_at ?? row.professional.id} target={row.professional} caseId={caseId} save={save} busy={busy} />
      </li>)}</ul> : <p className="muted">No incompatible or qualifying records were identified among comparable claims.</p>}
  </Section>
}

function Timeline({ value, caseId, save, busy }: Props) {
  const [category, setCategory] = useState('')
  const [party, setParty] = useState('')
  const [document, setDocument] = useState('')
  const [disputed, setDisputed] = useState(false)
  const events = value.events.filter(item => (!category || item.category === category) && (!party || item.parties.includes(party)) &&
    (!document || item.sources.some(source => source.document_id === document)) && (!disputed || item.status === 'disputed'))
  const documents = new Map(value.events.flatMap(row => row.sources).filter(item => item.document_id).map(item => [item.document_id, item.title]))
  return <Section id="timeline" title="Chronological and procedural timeline">
    <div className="inquiry-filters">
      <label>Category<select value={category} onChange={event => setCategory(event.target.value)}><option value="">All events</option><option>Factual</option><option>Procedural</option></select></label>
      <label>Party<select value={party} onChange={event => setParty(event.target.value)}><option value="">All parties</option>
        {Array.from(new Set(value.events.flatMap(item => item.parties))).map(item => <option key={item}>{item}</option>)}</select></label>
      <label>Document<select value={document} onChange={event => setDocument(event.target.value)}><option value="">All documents</option>
        {Array.from(documents).map(([id, title]) => <option key={id} value={id ?? ''}>{title}</option>)}</select></label>
      <label className="check-row"><input type="checkbox" checked={disputed} onChange={event => setDisputed(event.target.checked)} />Disputed dates only</label>
    </div>
    {events.length === 0 && <p className="muted">No events match these filters.</p>}
    {[true, false].map(known => {
      const rows = events.filter(item => Boolean(item.date) === known)
      return rows.length > 0 && <div key={String(known)}><h3>{known ? 'Recorded and reported dates' : 'Events with unknown dates'}</h3>
        <ol className="inquiry-timeline">{rows.map(item => <li id={'event-' + item.id} key={item.id}>
          <div className="workspace-title"><strong>{item.date ? item.date + ' · ' : ''}{item.title}</strong><Badge status={item.category + ' · ' + item.status} /></div>
          <p>{item.description}</p><p className="muted">{item.parties.join(', ')}</p>
          <References sources={item.sources} caseId={caseId} />
          {item.professional && <ReviewControl key={item.professional.review?.reviewed_at ?? item.professional.id}
            target={item.professional} caseId={caseId} save={save} busy={busy} />}
        </li>)}</ol></div>
    })}
  </Section>
}

export function Gaps({ value, caseId, investigation = false }: Pick<Props, 'value' | 'caseId'> & { investigation?: boolean }) {
  return <Section id="gaps" title={investigation ? 'Investigation priorities' : 'Evidence gaps'}>
    {value.gaps.length ? <ol className="professional-list">{value.gaps.map((gap, index) => <li key={gap.title + index}>
      <div className="workspace-title"><strong>{gap.title}</strong><Badge status={gap.priority} /></div>
      <p className="muted">{gap.issue}</p><p>{gap.reason}</p>
      <p><strong>Next step</strong> {gap.action}</p>{gap.could_be_questioned && <p><strong>Clarify</strong> {gap.could_be_questioned}</p>}
      <References sources={gap.sources} caseId={caseId} />
      <Link className="text-link" to={'/advocate/cases/' + caseId + '/documents'}>Review source documents</Link>
    </li>)}</ol> : <p className="muted">No case-specific gaps were identified in the available material.</p>}
  </Section>
}

export function StressTest({ value, caseId, strategy = false }: Pick<Props, 'value' | 'caseId'> & { strategy?: boolean }) {
  const rows = Array.from(new Map(value.arguments.slice().reverse().map(item => [item.issue_id, item])).values()).reverse()
  return <Section id="stress-test" title={strategy ? 'Opposing arguments' : 'Case Stress Test'}>
    {rows.length ? <ul className="professional-list">{rows.map(row => {
      const issue = value.issues.find(item => item.id === row.issue_id)
      return <li key={row.issue_id}><strong>{issue?.question}</strong>
        <p>{row.party} · {row.character} · {row.proposition}</p>
        <p><strong>Possible opposing interpretation</strong> {row.alternative}</p>
        <p><strong>Current limitation</strong> {row.limitations}</p>
        <p><strong>Suggested investigation</strong> {row.investigation}</p>
        {row.missing.length > 0 && <p><strong>Still required</strong> {row.missing.join(' · ')}</p>}
        <References sources={row.supporting.concat(row.opposing, row.qualifying)} caseId={caseId} />
        {issue?.requirements.map(item => <p key={item.topic}>{item.heading} · {item.requirement}</p>)}
        {strategy && <Link className="text-link" to={'/advocate/cases/' + caseId + '/reports-drafts'}>Open Reports &amp; Drafts</Link>}
      </li>
    })}</ul> : <p className="muted">Add evidence or case facts to compare the available positions.</p>}
  </Section>
}

export const evidenceSections = [
  ['evidence-overview', 'Overview'], ['claims', 'Claims'], ['matrix', 'Argument–Evidence Matrix'],
  ['contradictions', 'Discrepancies'], ['timeline', 'Timeline'], ['gaps', 'Gaps'],
  ['stress-test', 'Stress Test'], ['review', 'Professional review'],
]

export function Evidence(props: Props) {
  const { value, caseId } = props
  const reviewed = value.findings.filter(item => item.professional.review)
  const assessed = [...value.comparisons, ...value.events].filter(item => item.professional?.review)
  const counts = new Map<string, number>()
  value.findings.forEach(item => counts.set(item.status, (counts.get(item.status) ?? 0) + 1))
  return <>
    <nav className="case-subnav inquiry-nav" aria-label="Evidence tools">{evidenceSections.map(([id, title]) =>
      <a key={id} className={smallButton} href={'#' + id}>{title}</a>)}</nav>
    <Section id="evidence-overview" title="Evidence overview">
      <p>{value.findings.length} reviewable claims · {value.comparisons.length} discrepancies · {value.gaps.length} evidence gaps</p>
      <div className="inquiry-badges">{Array.from(counts).map(([status, count]) => <Badge key={status} status={count + ' ' + label(status)} />)}</div>
      <p className="muted">The workspace distinguishes reports, allegations, documentary statements and judicial findings. Professional assessments remain separate.</p>
      {value.notice && <p className="muted">{value.notice}</p>}
    </Section>
    <Claims {...props} /><Matrix value={value} caseId={caseId} /><Comparisons {...props} /><Timeline {...props} />
    <Gaps value={value} caseId={caseId} /><StressTest value={value} caseId={caseId} />
    <Section id="review" title="Professional review">
      <p className="muted">An assessment records the advocate’s reasoning. It does not independently establish the fact under review.</p>
      {reviewed.length === 0 && assessed.length === 0 && value.prior_reviews.length === 0 && <p>No professional reviews have been recorded here.</p>}
      {reviewed.map(item => <p key={item.claim.id}><Link className="text-link" to={'#claim-' + item.claim.id}>{item.claim.description}</Link>
        {' · '}{item.professional.review?.reconsider ? 'Reconsideration requested' : item.professional.review?.state}</p>)}
      {assessed.map(item => <p key={item.id}><a className="text-link" href={'#' + ('category' in item ? 'event-' + item.id : 'contradictions')}>
        {item.title}</a>{' · '}{item.professional?.review?.reconsider ? 'Reconsideration requested' : item.professional?.review?.state}</p>)}
      {value.prior_reviews.map((item, index) => <RecordedReview key={item.reviewed_at + index} review={item} caseId={caseId} />)}
    </Section>
  </>
}
