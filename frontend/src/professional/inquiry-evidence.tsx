import { useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Badge } from '../workbench/common'
import type { Source } from '../workbench/api'
import type { Inquiry, LegalSource, Target } from './inquiry-api'
import { CitizenStatus } from '../citizen-ui'
import { useAdvocateInbox } from './advocate-session'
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
  const [document, setDocument] = useState('')
  const [issue, setIssue] = useState('')
  const [limit, setLimit] = useState(12)
  const { hash } = useLocation()
  const rows = value.findings.filter(row => (!status || row.status === status) && (!party || row.claim.atom.party === party) &&
    (!document || row.professional.sources.some(source => source.document_id === document)) && (!issue || row.issue_ids.includes(issue)) &&
    (!review || (row.professional.review?.reconsider ? 'reconsider' : row.professional.review ? 'reviewed' : 'unreviewed') === review))
  const issues = new Map(value.issues.map(issue => [issue.id, issue]))
  const documents = new Map(value.findings.flatMap(row => row.professional.sources).filter(item => item.document_id).map(item => [item.document_id, item.title]))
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
      <label>Document<select value={document} onChange={event => setDocument(event.target.value)}><option value="">All documents</option>
        {[...documents].map(([id, title]) => <option key={id} value={id ?? ''}>{title}</option>)}</select></label>
      <label>Legal issue<select value={issue} onChange={event => setIssue(event.target.value)}><option value="">All issues</option>
        {value.issues.map(item => <option key={item.id} value={item.id}>{short(item.question)}</option>)}</select></label>
    </div>
    {visible.length ? <ul className="professional-list">{visible.map(row =>
      <li id={'claim-' + row.claim.id} key={row.claim.id}>
        <div className="workspace-title"><strong>{row.claim.description}</strong><Badge status={label(row.status)} /></div>
        <p className="muted">{row.claim.atom.party} · {row.character}</p>
        {row.professional.review && <CitizenStatus tone={row.professional.review.reconsider ? 'attention' : 'info'}>
          {row.professional.review.reconsider ? 'Reconsideration requested' : 'Reviewed'}</CitizenStatus>}
        <details className="professional-source" open={hash === '#claim-' + row.claim.id || undefined}><summary>Why this finding? · Sources and review</summary>
        <p>{row.explanation}</p>
        {(row.supports.length > 0 || row.conflicts.length > 0 || row.qualifying.length > 0) && <div className="inquiry-badges" aria-label="Recorded source relationships">
          {row.supports.length > 0 && <Badge status={row.supports.length + (row.status === 'partially_supported' ? ' partial matches' : ' supporting matches')} />}
          {row.conflicts.length > 0 && <Badge status={row.conflicts.length + ' opposing matches'} />}
          {row.qualifying.length > 0 && <Badge status={row.qualifying.length + ' qualifying matches'} />}
        </div>}
        {row.issue_ids.map(id => <p key={id}><Link className="text-link" to={'/advocate/cases/' + caseId + '/investigation#issue-' + id}>{short(issues.get(id)?.question ?? '')}</Link></p>)}
        <References sources={row.claim.sources} caseId={caseId} />
        <div className="form-columns">
          <div><h3>{row.status === 'partially_supported' ? 'Partially supporting records' : 'Supporting records'}</h3>{row.supports.length ?
            row.supports.map(item => <div key={item.claim_id}><p>{item.statement}</p><References sources={item.sources} caseId={caseId} /></div>) : <p>No independent match identified.</p>}</div>
          <div><h3>Opposing sources</h3>{row.conflicts.length ?
            row.conflicts.map(item => <div key={item.claim_id}><p>{item.statement}</p><References sources={item.sources} caseId={caseId} /></div>) : <p>No opposing source identified.</p>}</div>
        </div>
        {row.qualifying.length > 0 && <div><h3>Qualifying records</h3>{row.qualifying.map(item =>
          <div key={item.claim_id}><p>{item.statement}</p><References sources={item.sources} caseId={caseId} /></div>)}</div>}
        {!row.supports.length && !row.conflicts.length && !row.qualifying.length && <p className="muted">The available evidence is insufficient for an independent assessment of this finding.</p>}
        {row.action && <p>{row.action}</p>}
        {value.gaps.some(gap => gap.claim_id === row.claim.id) && <details className="professional-source"><summary>Missing information</summary>
          <ul>{value.gaps.filter(gap => gap.claim_id === row.claim.id).map((gap, i) => <li key={i}>
            {gap.title} · {gap.reason}
          </li>)}</ul>
        </details>}
        <ReviewControl key={row.professional.review?.reviewed_at ?? row.professional.id} target={row.professional} caseId={caseId} save={save} busy={busy} />
        </details>
      </li>)}</ul> : <p className="muted">There are no claims matching this view.</p>}
    {limit < rows.length && <button className={smallButton} onClick={() => setLimit(limit + 12)}>Show more claims</button>}
  </Section>
}

function Matrix({ value, caseId }: Pick<Props, 'value' | 'caseId'>) {
  const [selected, setSelected] = useState('')
  const rows = selected ? value.arguments.filter(row => row.issue_id === selected) : value.arguments
  const unique = (items: Source[]) => [...new Map(items.map(item => [item.id + item.quote, item])).values()]
  const issues = value.issues.filter(item => rows.some(row => row.issue_id === item.id))
  return <Section id="matrix" title="Argument–Evidence Matrix">
    {value.arguments.length ? <>
      <div className="inquiry-filters"><label>Legal issue<select value={selected} onChange={event => setSelected(event.target.value)}>
        <option value="">All legal issues</option>{value.issues.filter(issue => value.arguments.some(row => row.issue_id === issue.id)).map(issue =>
          <option key={issue.id} value={issue.id}>{short(issue.question)}</option>)}</select></label></div>
      <div className="workspace-table inquiry-table" tabIndex={0} role="region" aria-label="Argument–Evidence Matrix">
        <table><thead><tr><th>Issue and proposition</th><th>Supporting evidence</th><th>Opposing evidence</th><th>Legal requirement and missing evidence</th><th>Assessment and review</th></tr></thead>
          <tbody>{issues.map(issue => {
            const items = rows.filter(row => row.issue_id === issue.id)
            const support = unique(items.flatMap(row => row.supporting))
            const opposing = unique(items.flatMap(row => row.opposing))
            const qualifying = unique(items.flatMap(row => row.qualifying))
            return <tr key={issue.id}><td><strong>{issue.question}</strong>
              <ul>{items.slice(0, 2).map(row => <li key={row.finding_id}>{row.proposition}</li>)}</ul>
              <details className="professional-source"><summary>Individual propositions ({items.length})</summary><ul>
                {items.map(row => <li key={row.finding_id}><Link className="text-link" to={'#claim-' + row.finding_id}>{row.proposition}</Link></li>)}</ul></details></td>
              <td>{support.length ? <References sources={support.slice(0, 3)} caseId={caseId} /> : 'No independent support identified'}</td>
              <td>{opposing.length ? <References sources={opposing.slice(0, 3)} caseId={caseId} /> : 'No direct conflict identified'}
                {qualifying.length > 0 && <><p>Qualifying records</p><References sources={qualifying.slice(0, 3)} caseId={caseId} /></>}</td>
              <td>{issue.requirements.map(item => <p key={item.topic}>{item.heading} · {item.assessment}</p>)}
                <ul>{issue.missing.map(item => <li key={item}>{item}</li>)}</ul></td>
              <td><p>{issue.assessment}</p><Link className="text-link" to={'/advocate/cases/' + caseId + '/investigation#issue-' + issue.id}>Inspect legal reasoning</Link></td>
            </tr>
          })}</tbody></table>
      </div></> : <p className="muted">No factual propositions could be mapped to an issue in the current material.</p>}
  </Section>
}

function Comparisons({ value, caseId, save, busy }: Props) {
  const [kind, setKind] = useState('')
  const rows = value.comparisons.filter(row => !kind || row.kind === kind)
  return <Section id="contradictions" title="Contradictions and discrepancies">
    <div className="inquiry-filters"><label>Discrepancy type<select value={kind} onChange={event => setKind(event.target.value)}>
      <option value="">All comparisons</option>{[...new Set(value.comparisons.map(item => item.kind))].map(item =>
        <option key={item} value={item}>{label(item)}</option>)}</select></label></div>
    {rows.length ? <ul className="professional-list">{rows.map(row =>
      <li key={row.id}><div className="workspace-title"><strong>{row.title}</strong><CitizenStatus tone={row.kind === 'direct_conflict' ? 'danger' : 'attention'}>{label(row.kind)}</CitizenStatus></div>
        <div className="pro-pair">{[row.first, row.second].map((item, index) => <div key={index}><strong>{item.sources[0]?.title}</strong><p>{item.statement}</p>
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
  const inbox = useAdvocateInbox()
  const grant = inbox.data?.find(row => row.case_id === caseId && row.status === 'accepted' && row.selection.evidence_requests)
  const sorted = [...value.gaps].sort((a, b) => Number(b.priority === 'Important') - Number(a.priority === 'Important'))
  return <Section id="gaps" title={investigation ? 'Investigation priorities' : 'Evidence gaps'}>
    {sorted.length ? <ol className="professional-list">{sorted.map((gap, index) => <li key={gap.title + index}>
      <div className="workspace-title"><strong>{gap.title}</strong><Badge status={gap.priority} /></div>
      <p className="muted">{gap.issue}</p><p>{gap.reason}</p>
      <p><strong>Next step</strong> {gap.action}</p>{gap.could_be_questioned && <p><strong>Clarify</strong> {gap.could_be_questioned}</p>}
      <References sources={gap.sources} caseId={caseId} />
      <Link className="text-link" to={'/advocate/cases/' + caseId + '/documents'}>Review source documents</Link>
      {grant && gap.target === 'documents' && <div><Link className="text-link" to={'/advocate/cases/' + caseId + '/case-updates?' +
        new URLSearchParams({ view: 'messages', thread: grant.id })}>Request this record from the citizen</Link></div>}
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
  const { hash } = useLocation()
  const linked = hash.slice(1)
  const active = linked.startsWith('claim-') ? 'claims' : linked.startsWith('event-') ? 'timeline' :
    evidenceSections.some(([id]) => id === linked) ? linked : 'evidence-overview'
  const reconsider = [...reviewed, ...assessed].filter(item => item.professional?.review?.reconsider).length + value.prior_reviews.length
  return <>
    <nav className="case-subnav inquiry-nav pro-evidence-nav" aria-label="Evidence tools">{evidenceSections.map(([id, title]) =>
      <Link key={id} className={smallButton} aria-current={active === id ? 'location' : undefined} to={'#' + id}>{title}</Link>)}</nav>
    <Section id="evidence-overview" title="Evidence overview">
      <p>{value.findings.length} reviewable claims · {value.comparisons.length} discrepancies · {value.gaps.length} evidence gaps · {reconsider} reviews to reconsider</p>
      <div className="inquiry-badges">{Array.from(counts).map(([status, count]) => <Badge key={status} status={count + ' ' + label(status)} />)}</div>
      <p className="muted">The workspace distinguishes reports, allegations, documentary statements and judicial findings. Professional assessments remain separate.</p>
      {value.notice && <p className="muted">{value.notice}</p>}
    </Section>
    {active === 'claims' && <Claims {...props} />}{(active === 'matrix' || active === 'evidence-overview') && <Matrix value={value} caseId={caseId} />}
    {active === 'contradictions' && <Comparisons {...props} />}{active === 'timeline' && <Timeline {...props} />}
    {active === 'gaps' && <Gaps value={value} caseId={caseId} />}{active === 'stress-test' && <StressTest value={value} caseId={caseId} />}
    {active === 'review' && <Section id="review" title="Professional review">
      <p className="muted">An assessment records the advocate’s reasoning. It does not independently establish the fact under review.</p>
      {reviewed.length === 0 && assessed.length === 0 && value.prior_reviews.length === 0 && <p>No professional reviews have been recorded here.</p>}
      {reviewed.map(item => <p key={item.claim.id}><Link className="text-link" to={'#claim-' + item.claim.id}>{item.claim.description}</Link>
        {' · '}{item.professional.review?.reconsider ? 'Reconsideration requested' : item.professional.review?.state}</p>)}
      {assessed.map(item => <p key={item.id}><Link className="text-link" to={'#' + ('category' in item ? 'event-' + item.id : 'contradictions')}>
        {item.title}</Link>{' · '}{item.professional?.review?.reconsider ? 'Reconsideration requested' : item.professional?.review?.state}</p>)}
      {value.prior_reviews.map((item, index) => <RecordedReview key={item.reviewed_at + index} review={item} caseId={caseId} />)}
    </Section>}
  </>
}
