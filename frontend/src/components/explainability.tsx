import { useEffect, useId, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { X } from 'lucide-react'
import { ApiError, readableError, request } from '../api'
import { ResearchSources } from '../professional/studio-content'
import type { Reference } from '../professional/studio-api'
import '../conversation.css'
import './explainability.css'

const small = 'button button-outline button-small'
const root = (caseId: string) => '/xai/cases/' + caseId

function explanationError(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 404 && error.message === 'Not Found') {
      return 'The running backend does not have this explanation endpoint. Stop LegalCase-AI and relaunch it with start.cmd.'
    }
    if (error.status === 404 && error.message === 'Case not found.') {
      return 'This case is unavailable. Open it again from your case list to check your current access.'
    }
    if (error.status >= 500) return 'The explanation service is unavailable. Try again shortly.'
  }
  return readableError(error)
}

export function Explanation({ label, children }: { label: string; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const title = useId()
  const [open, setOpen] = useState(false)
  return <>
    <button className="chat-tool" type="button" aria-haspopup="dialog" onClick={() => {
      dialog.current?.showModal()
      setOpen(true)
    }}>{label}</button>
    <dialog className="chat-source-panel xai-panel" ref={dialog} aria-labelledby={title} onClose={() => setOpen(false)}>
      <header><h2 id={title}>{label}</h2>
        <button className="chat-tool" type="button" aria-label="Close explanation" onClick={() => dialog.current?.close()}><X size={19} aria-hidden="true" /></button>
      </header>
      {open && <div className="xai-content">{children}</div>}
    </dialog>
  </>
}

function useExplanationData<T>(url: string) {
  const [state, setState] = useState<{ data?: T; error?: string }>({})
  useEffect(() => {
    const controller = new AbortController()
    void request<T>(url, 'GET', undefined, controller.signal)
      .then(data => setState({ data }))
      .catch(error => { if (!controller.signal.aborted) setState({ error: explanationError(error) }) })
    return () => controller.abort()
  }, [url])
  return state
}

function useExplanationAction<T>(url: string) {
  const current = useRef<AbortController | null>(null)
  const [state, setState] = useState<{ data?: T; error?: string; busy?: boolean }>({})
  useEffect(() => () => current.current?.abort(), [])
  async function run(input: object) {
    if (current.current) return
    const controller = new AbortController()
    current.current = controller
    setState({ busy: true })
    try { setState({ data: await request<T>(url, 'POST', input, controller.signal) }) }
    catch (error) { if (!controller.signal.aborted) setState({ error: explanationError(error) }) }
    finally { current.current = null }
  }
  return { ...state, run, clear: () => setState({}) }
}

type ClassificationResult = {
  category: string; subtype: string; matches_display: boolean; signals: { label: string; text: string }[]
  decisive_statements: { text: string; category: string; subtype: string }[]
}

function ClassificationContent({ caseId, displayed }: { caseId: string; displayed: string }) {
  const { data, error } = useExplanationData<ClassificationResult>(root(caseId) + '/classification?' + new URLSearchParams({ displayed }))
  if (error) return <p role="alert">{error}</p>
  if (!data) return <p role="status">Checking the reported description…</p>
  return <>
    <div className="xai-metrics"><div><span>Category</span><strong>{data.category}</strong></div>
      <div><span>Subtype</span><strong>{data.subtype}</strong></div></div>
    <p>The intake rules returned this result from the current reported description.</p>
    {!data.matches_display && <p>The displayed classification may use other records, earlier inputs, or a manual selection. Its original decision basis is unavailable here.</p>}
    {data.signals.length > 0 && <ul className="xai-signals" aria-label="Phrases matched by intake patterns">
      {data.signals.map(item => <li key={item.label}>{item.label} <mark>{item.text}</mark></li>)}
    </ul>}
    {data.decisive_statements.length > 0 && <details><summary>Which statements change the result?</summary>
      <ul>{data.decisive_statements.map((item, i) => <li key={i}>Without <q>{item.text}</q> the same rules return {item.category} · {item.subtype}.</li>)}</ul>
    </details>}
    <p className="muted">The quoted phrases are rule inputs from the reported account. Some rules combine multiple phrases. Document-based decisions are outside this check.</p>
  </>
}

export function ClassificationExplanation(props: { caseId: string; displayed: string }) {
  return <Explanation label="Why this classification?"><ClassificationContent key={props.caseId + props.displayed} {...props} /></Explanation>
}

type Options = { revision: string; limited: boolean; statements: { id: number; text: string }[] }
type Indicator = { event: string; attribute: string; value: string; quote: string }
type Comparison = { source: string; original: string; hypothetical: string; comparisons: {
  field: string; original: string | string[]; hypothetical: string | string[]; changed: boolean
}[]; original_indicators: Indicator[]; hypothetical_indicators: Indicator[] }
const compareValue = (value: string | string[]) => Array.isArray(value) ? value.join(', ') || 'None' : value

function IndicatorChanges({ before, after }: { before: Indicator[]; after: Indicator[] }) {
  const key = (item: Indicator) => JSON.stringify([item.event, item.attribute, item.value])
  const prior = new Map(before.map(item => [key(item), item]))
  const next = new Map(after.map(item => [key(item), item]))
  const groups = [
    ['Removed', [...prior].filter(([id]) => !next.has(id))],
    ['Added', [...next].filter(([id]) => !prior.has(id))],
    ['Unchanged', [...next].filter(([id]) => prior.has(id))],
  ] as const
  if (!before.length && !after.length) return <p>No structured indicators were extracted from either statement.</p>
  return <dl>{groups.filter(([, items]) => items.length).map(([label, items]) => <div key={label}>
    <dt>{label}</dt><dd><ul>{items.map(([id, item]) => <li key={id}>
      {item.event.replaceAll('_', ' ')} · {item.attribute.replaceAll('_', ' ')} <strong>{item.value}</strong>
      <blockquote>{item.quote}</blockquote>
    </li>)}</ul></dd>
  </div>)}</dl>
}

function ScenarioForm({ caseId, options }: { caseId: string; options: Options }) {
  const [selected, setSelected] = useState('')
  const { data, error, busy, run, clear } = useExplanationAction<Comparison>(root(caseId) + '/what-if')
  const statement = options.statements.find(item => String(item.id) === selected)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    if (statement) void run({ revision: options.revision, statement: statement.id, replacement: form.get('replacement') })
  }
  return <>
    <p>Replace one statement from the reported case description to see how the existing intake classifier responds.</p>
    <form className="form-stack" onSubmit={submit}>
      <label>Case statement<select value={selected} disabled={busy} onChange={event => { setSelected(event.target.value); clear() }} required>
        <option value="">Choose one statement</option>
        {options.statements.map(item => <option key={item.id} value={item.id}>{item.text.length > 100 ? item.text.slice(0, 99) + '…' : item.text}</option>)}
      </select></label>
      {statement && <><p><q>{statement.text}</q></p><label>Hypothetical statement<textarea key={selected} rows={3} name="replacement"
        maxLength={1000} required disabled={busy} onChange={clear} /></label></>}
      <button className={small} type="submit" disabled={!statement || busy}>{busy ? 'Comparing…' : 'Run comparison'}</button>
    </form>
    {options.limited && <p className="muted">The first 40 reported statements are available for comparison.</p>}
    <p className="muted">The comparison covers intake classification and indicators extracted from the selected text. Evidence checks and remedy calculations require separate case analysis.</p>
    {error && <p role="alert">{error}</p>}
    {data && <div aria-live="polite">
      <p>{data.comparisons.slice(0, 2).some(item => item.changed)
        ? 'The replacement changes how the current intake rules classify the description.'
        : 'The current intake rules return the same category and subtype for both descriptions.'}</p>
      <table className="xai-comparison"><thead><tr><th scope="col">Intake result</th><th scope="col">Before</th><th scope="col">What if</th></tr></thead>
        <tbody>{data.comparisons.map(item => <tr key={item.field} className={item.changed ? 'xai-changed' : undefined}>
          <th scope="row">{item.field}</th><td>{compareValue(item.original)}</td>
          <td>{item.changed ? compareValue(item.hypothetical) : 'Unchanged'}</td>
        </tr>)}</tbody></table>
      <details><summary>Compare extracted indicators</summary>
        <p><strong>{data.source}</strong> <q>{data.original}</q></p>
        <p><strong>Hypothetical assumption</strong> <q>{data.hypothetical}</q></p>
        <IndicatorChanges before={data.original_indicators} after={data.hypothetical_indicators} />
      </details>
      <p className="muted">The original case remains unchanged.</p>
    </div>}
  </>
}

function ScenarioContent({ caseId }: { caseId: string }) {
  const { data, error } = useExplanationData<Options>(root(caseId) + '/what-if')
  if (error) return <p role="alert">{error}</p>
  if (!data) return <p role="status">Loading reported statements…</p>
  if (!data.statements.length) return <p>There are no reported statements to compare.</p>
  return <ScenarioForm caseId={caseId} options={data} />
}

export function WhatIfAnalysis({ caseId }: { caseId: string }) {
  return <Explanation label="What-if Analysis"><ScenarioContent key={caseId} caseId={caseId} /></Explanation>
}

type Attribution = { status: 'complete'; source: string; section: string; method: string; target: string; masking: string
  baseline: number; score: number; residual: number; elapsed_ms: number; cached: boolean; model_evaluations: number
  permutations: number; model_revision: string; corpus_version: string
  features: { text: string; value: number }[]
  ranking: { scope: string; semantic_rank: number | null; bm25_rank: number | null; bm25_score: number; rrf_rank: number | null }
} | { status: 'unavailable' | 'timeout' | 'busy'; message: string }

const signed = (value: number) => (value > 0 ? '+' : '') + value.toPrecision(4)

function AttributionChart({ result }: { result: Extract<Attribution, { status: 'complete' }> }) {
  const magnitude = Math.max(1e-9, ...result.features.map(item => Math.abs(item.value)))
  return <>
    <p><strong>{result.source} · {result.section}</strong></p>
    <div className="xai-metrics"><div><span>Similarity</span><strong>{result.score.toFixed(5)}</strong></div>
      <div><span>Empty-query baseline</span><strong>{result.baseline.toFixed(5)}</strong></div></div>
    <p>Phrases on the right increased the semantic match on average. Phrases on the left decreased it.</p>
    <ul className="xai-attribution" aria-label="Signed feature contributions">
      {result.features.map((item, i) => <li key={i}>
        <mark>{item.text}</mark><span>{signed(item.value)}</span>
        <div className="xai-track" aria-hidden="true"><span className={item.value < 0 ? 'xai-negative' : 'xai-positive'}
          style={{ width: (50 * Math.abs(item.value) / magnitude) + '%' }} /></div>
      </li>)}
    </ul>
    <details><summary>Method and ranking details{result.cached ? ' · cached result' : ''}</summary><dl>
      <div><dt>Target</dt><dd>{result.target}</dd></div>
      <div><dt>Method</dt><dd>{result.method} · {result.permutations} sampled orders</dd></div>
      <div><dt>Masking</dt><dd>{result.masking}</dd></div>
      <div><dt>Additivity residual</dt><dd>{result.residual.toExponential(2)}</dd></div>
      <div><dt>Compute</dt><dd>{result.model_evaluations} query embeddings · {result.elapsed_ms} ms{result.cached ? ' · cached result' : ''}</dd></div>
      <div><dt>Model and corpus revisions</dt><dd>{result.model_revision} · {result.corpus_version.slice(0, 12)}</dd></div>
      <div><dt>{result.ranking.scope}</dt><dd>Semantic rank {result.ranking.semantic_rank ?? 'unranked'} · BM25 {result.ranking.bm25_score.toFixed(3)} (rank {result.ranking.bm25_rank ?? 'unranked'}) · Weighted RRF rank {result.ranking.rrf_rank ?? 'unranked'}</dd></div>
    </dl></details>
    <p className="muted">This explains MiniLM cosine similarity for this query and passage. The historical hybrid ranking, Gemini reasoning, and legal applicability are outside its scope.</p>
  </>
}

function SemanticComparison({ question, sources }: { question: string; sources: Reference[] }) {
  const [selected, setSelected] = useState('')
  const { data, error, busy, run, clear } = useExplanationAction<Attribution>('/xai/semantic')
  if (!sources.length || !question.trim() || question.length > 512) return null
  return <details><summary>Technical details · Why this source?</summary>
    <p>Compare this question with one of the cited public passages using local semantic search. The answer may have used different search terms or direct source lookup.</p>
    <form className="form-stack" onSubmit={event => {
      event.preventDefault()
      if (selected) void run({ query: question, passage_id: selected })
    }}>
      <label>Public source<select value={selected} disabled={busy} onChange={event => { setSelected(event.target.value); clear() }} required>
        <option value="">Choose a source</option>
        {sources.map(source => <option key={source.id} value={source.passage_id ?? source.id}>{source.title} · {source.section}</option>)}
      </select></label>
      <button className={small} type="submit" disabled={!selected || busy}>{busy ? 'Calculating attribution…' : 'Calculate attribution'}</button>
    </form>
    {busy && <p role="status">Calculating the local semantic match…</p>}
    {error && <p role="alert">{error}</p>}
    {data?.status === 'complete' && <div role="region" aria-label="Semantic attribution result"><AttributionChart result={data} /></div>}
    {data && data.status !== 'complete' && <p role="status">{data.message}</p>}
  </details>
}

export function AnswerExplanation({ question, method, sources, caseId, context, limitations, facts, missingSources }: {
  question: string; method?: string; sources: Reference[]; caseId?: string; context?: string; limitations?: string; facts?: string[]
  missingSources?: string
}) {
  const publicSources = sources.filter(item => !item.document_id && !item.id.startsWith('directory-') && /^https?:\/\//i.test(item.link))
  return <Explanation label="Explain this answer">
    <p>{method || 'The processing method was not recorded for this response.'}</p>
    {sources.some(item => !item.document_id && item.excerpt && /^https?:\/\//i.test(item.link)) &&
      <p>Verified public passages were attached to this answer.</p>}
    {sources.some(item => item.id.startsWith('directory-')) &&
      <p>Official reporting links are available from the local service directory.</p>}
    <p><strong>Question</strong> <q>{question}</q></p>
    {context && <p>{context}</p>}
    {!!facts?.length && <details><summary>Reported conversation context</summary>
      <ul>{facts.slice(0, 6).map((fact, i) => <li key={i}>{fact}</li>)}</ul>
    </details>}
    {sources.length > 0 ? <details><summary>Recorded sources and excerpts ({sources.length})</summary>
      <ResearchSources sources={sources} caseId={caseId} />
    </details> : <p>{missingSources ?? 'No supporting passages were recorded with this response.'}</p>}
    {limitations && <p>{limitations}</p>}
    <SemanticComparison question={question} sources={publicSources} />
  </Explanation>
}
