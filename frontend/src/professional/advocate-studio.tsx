import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { BookOpen, FileText, Search } from 'lucide-react'
import { api } from '../api'
import { CitizenStatus } from '../citizen-ui'
import type { CaseRecord } from '../api'
import { useResource } from '../resources'
import { ActionDialog, PageHeading, ResourceState, formatDate } from '../ui'
import { work } from '../workbench/api'
import { ActionFeedback, useAction } from '../workbench/common'
import { DraftStudio } from '../workbench/drafting'
import { studio } from './studio-api'
import type { AvailableDocument, Preparation, StudioDocument, StudioTemplate } from './studio-api'
import { ResearchSources, TextBlocks } from './studio-content'
import './studio.css'

const small = 'button button-outline button-small'
const fieldArea = new Set(['facts', 'position', 'terms', 'objective', 'jurisdiction', 'limitation', 'opposite_parties', 'relief'])
const optional = new Set(['contact', 'position', 'payment_instructions', 'verification', 'filing_date', 'valuation', 'sender_address', 'location'])
const components = { index: 'Filing index', proforma: 'Filing information worksheet', synopsis: 'Synopsis', dates: 'Dates and events',
  parties: 'Memo of parties', complaint: 'Main complaint', verification: 'Verification', affidavit: 'Supporting affidavit', annexures: 'Annexure index' }

function Template({ value }: { value: StudioTemplate }) {
  return <details className="professional-source studio-template"><summary>{value.name} · {value.classification}</summary>
    <p>{value.authority} · {value.jurisdiction} · Template version {value.version}</p>
    <p>{value.formatting}</p><p>{value.review}</p><p>{value.research.basis}</p><p>{value.research.signature}</p>
    <p>{value.research.format_review}</p>{value.research.verified_on && <p>Source review {value.research.verified_on}</p>}
    {value.research.format_sources.map(source => <p key={source.url}><a href={source.url} target="_blank" rel="noreferrer" className="text-link">{source.title}</a> · {source.version}</p>)}
    <ResearchSources sources={value.sources} />
  </details>
}

function FieldInputs({ labels, values, onChange, states }: {
  labels: Record<string, string>; values: Record<string, string>; onChange: (values: Record<string, string>) => void; states?: Record<string, string>
}) {
  const entries = Object.entries(labels)
  const render = (items: [string, string][]) => <div className="form-columns studio-fields">{items.map(([key, label]) =>
    <label key={key}><span>{label}</span>{states?.[key] && <small className="studio-field-state">{states[key]}</small>}{fieldArea.has(key) ?
      <textarea maxLength={3500} rows={3} value={values[key] ?? ''} onChange={event => onChange({ ...values, [key]: event.target.value })} /> :
      <input maxLength={3500} value={values[key] ?? ''} inputMode={key === 'response_days' ? 'numeric' : undefined}
        onChange={event => onChange({ ...values, [key]: event.target.value })} />}</label>)}</div>
  const main = entries.filter(([key]) => !optional.has(key) || values[key])
  const extra = entries.filter(([key]) => optional.has(key) && !values[key])
  return <>{render(main)}{extra.length > 0 && <details className="professional-source"><summary>Optional details</summary>{render(extra)}</details>}</>
}

function Documents({ items, selected, onChange }: {
  items: AvailableDocument[]; selected: string[]; onChange: (next: string[]) => void
}) {
  return <fieldset><legend>Supporting documents</legend>
    {!items.length && <p className="muted">There are no selectable case documents.</p>}
    {items.map(item => <label key={item.id} className="studio-check"><input type="checkbox" checked={selected.includes(item.id)}
      onChange={event => onChange(event.target.checked ? [...selected, item.id] : selected.filter(id => id !== item.id))} />
      <span>{selected.includes(item.id) && `A${selected.indexOf(item.id) + 1} · `}{item.name}<small className="studio-field-state">{[item.type, item.date, item.status, item.relevance].filter(Boolean).join(' · ')}</small></span></label>)}
  </fieldset>
}

function Generator({ caseId, cases, onCreate, initialKind = '', handoff }: { caseId: string; cases: CaseRecord[]; onCreate: (value: StudioDocument) => void;
  initialKind?: string; handoff?: { researchTurn: string; instruction: string } }) {
  const types = useResource(studio.templates)
  const action = useAction()
  const [attached, setAttached] = useState(caseId)
  const [instruction, setInstruction] = useState(handoff?.instruction ?? '')
  const [kind, setKind] = useState(initialKind)
  const [prepared, setPrepared] = useState<Preparation>()
  const [fields, setFields] = useState<Record<string, string>>({})
  const [annexures, setAnnexures] = useState<string[]>([])
  const [tone, setTone] = useState('formal')
  const [title, setTitle] = useState('')
  const [omitted, setOmitted] = useState<string[]>([])
  const [search, setSearch] = useState('')
  const [group, setGroup] = useState('')
  const requestId = useRef(crypto.randomUUID())
  const inputs = { case_id: attached || null, kind, instruction, ...(handoff && attached === caseId ? { research_turn_id: handoff.researchTurn } : {}) }
  function prepare(next = inputs) {
    void action.run(async () => {
      const result = await studio.prepare(next)
      setPrepared(result)
      setFields(result.fields)
      setAnnexures([])
      setOmitted([])
      setKind(result.template?.key ?? next.kind)
      setTitle(result.suggested_title.slice(0, 140))
      requestId.current = crypto.randomUUID()
    })
  }
  function generate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void action.run(async () => onCreate(await studio.create({ ...inputs,
      request_id: requestId.current, fields, annexures, tone, title, omit_sections: omitted,
    })), 'Draft created.')
  }
  useEffect(() => {
    if (!caseId) return
    let current = true
    void studio.prepare({ case_id: caseId }).then(value => {
      if (current) setPrepared(previous => previous ?? value)
    }).catch(() => undefined)
    return () => { current = false }
  }, [caseId])
  const groups = [...new Set(types.data?.map(item => item.category) ?? [])]
  const matching = types.data?.filter(item => (!group || item.category === group) &&
    (item.name + ' ' + item.purpose).toLowerCase().includes(search.trim().toLowerCase())) ?? []
  const quickChoices = types.data?.filter(item => item.key === kind ||
    ['notice', 'consumer_complaint', 'analysis_report'].includes(item.key)) ?? []
  return <section className="panel detail-panel studio-generator studio-start">
    <h2>Prepare a document</h2><ActionFeedback action={action} />
    {!types.data ? <ResourceState label="document templates" error={types.error} retry={types.retry} /> : <>
      <form className="form-stack studio-intake" onSubmit={event => { event.preventDefault(); prepare() }}>
        <div className="form-columns">
          <label>Use a case<select value={attached} disabled={Boolean(caseId)} onChange={event => {
            setAttached(event.target.value); setPrepared(undefined); setAnnexures([])
          }}>
            <option value="">Independent document</option>{cases.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
          <label>Template<select value={kind} onChange={event => { setKind(event.target.value); setPrepared(undefined) }}>
            <option value="">Identify from instructions</option>{quickChoices.map(item => <option key={item.key} value={item.key}>{item.name}</option>)}</select></label>
        </div>
        <label>Drafting instructions<textarea rows={3} maxLength={3500} value={instruction}
          placeholder="For example, draft a legal notice seeking return of a deposit withheld after handover."
          onChange={event => { setInstruction(event.target.value); if (prepared?.template) setPrepared(undefined) }} /></label>
        <button className={small} disabled={action.busy}>Review template and fields</button>
      </form>
      <details className="studio-catalogue professional-source" open={!prepared && !caseId && !handoff}>
        <summary><BookOpen size={17} aria-hidden="true" /> Browse document templates</summary>
        <div className="form-columns"><label><span><Search size={14} aria-hidden="true" /> Search templates</span><input type="search" value={search} onChange={event => setSearch(event.target.value)} /></label>
          <label>Category<select value={group} onChange={event => setGroup(event.target.value)}><option value="">All categories</option>{groups.map(item => <option key={item}>{item}</option>)}</select></label></div>
        <div className="studio-choice-grid">{matching.map(item => <article className="studio-choice" key={item.key}><FileText size={18} aria-hidden="true" />
          <h3>{item.name}</h3><small>{item.classification}</small><p>{item.purpose}</p>
          {item.authority !== 'Case-specific' && <small>{item.authority}</small>}
          <button type="button" className="text-link" disabled={action.busy} onClick={() => { setKind(item.key); prepare({ ...inputs, kind: item.key }) }}>Use {item.name}</button></article>)}</div>
        {!matching.length && <p>No templates match the search.</p>}
      </details>
      {Boolean(prepared?.recommendations.length) && <section><h3>Recommended for this case</h3><ul className="cit-template-grid">
        {prepared?.recommendations.map(item => <li key={item.key} className="cit-template"><strong>{types.data?.find(value => value.key === item.key)?.name}</strong><p>{item.reason}</p>
          <button className={small} disabled={action.busy} type="button" onClick={() => prepare({ ...inputs, kind: item.key })}>Prepare document</button></li>)}
      </ul></section>}
      {prepared && !prepared.template && <p className="muted">Select a template or describe a supported document to see its required fields.</p>}
      {prepared?.template && <form className="form-stack studio-template" onSubmit={generate}>
        <Template value={prepared.template} />
        <div className="form-columns"><label>Document title<input maxLength={140} value={title} onChange={event => setTitle(event.target.value)} /></label>
          <label>Tone<select value={tone} onChange={event => setTone(event.target.value)}>
            <option value="formal">Formal</option><option value="neutral">Neutral</option><option value="settlement">Settlement-oriented</option>
          </select></label></div>
        <FieldInputs labels={prepared.template.field_labels} values={fields} onChange={setFields} states={prepared.field_states} />
        {prepared.assessment && <details className="professional-source" open><summary>Financial and filing review</summary><TextBlocks text={prepared.assessment.calculation} />
          <p>{prepared.assessment.forum}</p><p>{prepared.assessment.cause}</p><p>{prepared.assessment.limitation}</p><ResearchSources sources={prepared.assessment.sources} /></details>}
        {prepared.handoff_sources?.length > 0 && <details className="professional-source"><summary>Research carried into this draft</summary><ResearchSources sources={prepared.handoff_sources} caseId={attached || undefined} /></details>}
        {prepared.mentioned?.length > 0 && <p className="muted">Mentioned in the instructions: {prepared.mentioned.join(', ')}. Select the available case records you want to cite as annexures.</p>}
        {!!prepared.template.optional_sections?.length && <fieldset><legend>Optional report sections</legend>
          {prepared.template.optional_sections.map(section => <label key={section} className="studio-check">
            <input type="checkbox" checked={!omitted.includes(section)} disabled={section === 'Supporting documents' && annexures.length > 0}
              onChange={event => setOmitted(event.target.checked ? omitted.filter(item => item !== section) : [...omitted, section])} />{section}
          </label>)}</fieldset>}
        {attached && !omitted.includes('Supporting documents') && <Documents items={prepared.documents} selected={annexures} onChange={setAnnexures} />}
        <button className="button button-primary w-fit" disabled={action.busy}>Generate draft</button>
      </form>}
    </>}
  </section>
}

function Editor({ draft, cases, replace, close }: {
  draft: StudioDocument; cases: CaseRecord[]; replace: (next: StudioDocument) => void; close: () => void
}) {
  const action = useAction()
  const [title, setTitle] = useState(draft.title)
  const [edits, setEdits] = useState(draft.details.sections)
  const [fields, setFields] = useState(draft.details.fields)
  const [annexures, setAnnexures] = useState(draft.details.annexures.map(item => item.id))
  const [section, setSection] = useState(edits[0]?.id ?? '')
  const sectionInput = useRef<HTMLTextAreaElement>(null)
  const [regenerating, setRegenerating] = useState(false)
  const [confirmed, setConfirmed] = useState(false)
  const [working, setWorking] = useState(false)
  const [autosave, setAutosave] = useState(false)
  const [previewPdf, setPreviewPdf] = useState(false)
  const [undo, setUndo] = useState<typeof edits[]>([])
  const [redo, setRedo] = useState<typeof edits[]>([])
  const [linkCase, setLinkCase] = useState('')
  const [linkConfirm, setLinkConfirm] = useState(false)
  const dirty = title !== draft.title || JSON.stringify(edits) !== JSON.stringify(draft.details.sections) ||
    JSON.stringify(fields) !== JSON.stringify(draft.details.fields) ||
    JSON.stringify(annexures) !== JSON.stringify(draft.details.annexures.map(item => item.id))
  const active = edits.find(item => item.id === section)
  const path = draft.case_id ? '/advocate/cases/' + draft.case_id : ''
  const staleReport = (draft.kind === 'analysis_report' || draft.template.version >= 2) &&
    Boolean(draft.case_id && (draft.stale_sections.length || draft.source_basis_changed))

  function loadSaved(next: StudioDocument) {
    setTitle(next.title); setEdits(next.details.sections); setFields(next.details.fields)
    setAnnexures(next.details.annexures.map(item => item.id)); setConfirmed(false); replace(next)
  }

  const save = useCallback(() => {
    const payload = { revision: draft.revision, title: title.trim(), sections: Object.fromEntries(edits.map(item => [item.id, item.text])),
      ...(draft.details.memo ? {} : { fields, annexures }) }
    void action.run(async () => replace(await studio.save(draft.id, payload)), 'Draft revision saved.')
  }, [action, annexures, draft.details.memo, draft.id, draft.revision, edits, fields, replace, title])
  useEffect(() => {
    if (!autosave || !dirty || !title.trim() || action.busy || action.error || draft.approved) return
    const timer = window.setTimeout(save, 1300)
    return () => window.clearTimeout(timer)
  }, [autosave, dirty, title, action.busy, action.error, draft.approved, save])

  function editSection(text: string) {
    if (action.busy || text === active?.text) return
    setUndo(stack => [...stack.slice(-29), edits]); setRedo([])
    setEdits(current => current.map(item => item.id === section ? { ...item, text } : item))
  }

  function undoEdit(isRedo: boolean) {
    const stack = isRedo ? redo : undo
    const previous = stack.at(-1)
    if (!previous) return
    if (isRedo) { setRedo(stack.slice(0, -1)); setUndo(current => [...current, edits]) }
    else { setUndo(stack.slice(0, -1)); setRedo(current => [...current, edits]) }
    setEdits(previous)
  }
  function regenerate(replaceEdit: boolean) {
    void action.run(async () => {
      loadSaved(await studio.regenerate(draft.id, { revision: draft.revision, section, replace_edit: replaceEdit }))
      setRegenerating(false)
    }, 'Selected section updated.')
  }

  function formatSelection(prefix: string, suffix = '') {
    const input = sectionInput.current
    if (!input || !active) return
    const { selectionStart, selectionEnd } = input
    editSection((active.text.slice(0, selectionStart) + prefix + active.text.slice(selectionStart, selectionEnd) + suffix + active.text.slice(selectionEnd)).slice(0, 6500))
    requestAnimationFrame(() => { input.focus(); input.setSelectionRange(selectionStart + prefix.length, selectionEnd + prefix.length) })
  }
  function exportPath(format: 'pdf' | 'docx') {
    return work.exportUrl(draft.id, format) + (working || !draft.approved ? '?working=true' : '')
  }
  return <section className="panel detail-panel studio-editor"><div className="workspace-title">
    <h2>{draft.title}</h2><button className={small} onClick={close}>Close editor</button>
  </div>
    <ActionFeedback action={action} />
    <p className="muted">{draft.approved ? 'Professionally reviewed' : 'Working draft'}
      {draft.review && ' · Last review by ' + draft.review.reviewer + ' on ' + formatDate(draft.review.at)}</p>
    <Template value={draft.template} />
    <details className="professional-source" open={Boolean(draft.stale_sections.length || draft.source_basis_changed || draft.template_changed || draft.stale_research)}>
      <summary>Validation and changed sections</summary>
      <ul className="studio-validation">{draft.validation.map(item => <li key={item.item}>{item.item} · <strong>{item.status}</strong></li>)}</ul>
      {draft.stale_research && <p>The case changed after this memorandum was created. Check current findings before using it.</p>}
      {draft.template_changed && <p>The template version changed. Review the current formatting and structure.</p>}
      {draft.source_basis_changed && <p>The source basis changed. Review the affected sections and refresh the generated sources before approval.</p>}
      {draft.stale_sections.map(item => <details className="professional-source" key={item.id}>
        <summary>Review {item.heading}</summary>
        <p><strong>Previous generated text</strong></p><TextBlocks text={item.before} />
        <p><strong>Current suggested text</strong></p><TextBlocks text={item.after} />
      </details>)}
    </details>
    <div className="studio-edit-workspace">
    <nav className="studio-outline" aria-label="Document outline"><h3>Sections</h3>{edits.map(item =>
      <button className="text-link" type="button" key={item.id} aria-current={item.id === section ? 'location' : undefined} onClick={() => setSection(item.id)}>{item.heading}</button>)}</nav>
    <form className="form-stack studio-template studio-edit-form" onSubmit={event => { event.preventDefault(); save() }}>
      <fieldset className="form-stack" disabled={action.busy}>
      <label>Document title<input required maxLength={140} value={title} onChange={event => setTitle(event.target.value)} /></label>
      {!draft.details.memo && <details className="professional-source"><summary>Template fields and annexures</summary>
        <FieldInputs labels={draft.template.field_labels} values={fields} onChange={setFields} />
        {path && <Documents items={draft.available_documents} selected={annexures} onChange={setAnnexures} />}
        <p className="muted">Save these inputs, then regenerate only the sections that should use them.</p>
      </details>}
      <label>Section<select value={section} onChange={event => setSection(event.target.value)}>
        {edits.map(item => <option key={item.id} value={item.id}>{item.heading}</option>)}</select></label>
      {active && <div className="studio-markup"><button type="button" className={small} onClick={() => formatSelection('**', '**')}>Bold</button>
        <button type="button" className={small} onClick={() => formatSelection('*', '*')}>Italic</button>
        <button type="button" className={small} onClick={() => formatSelection('\n- ')}>Bullet</button>
        <button type="button" className={small} onClick={() => formatSelection('\n1) ')}>Number</button>
        <button type="button" className={small} onClick={() => formatSelection('\n| Heading | Heading |\n| Value | Value |\n')}>Table</button>
        <button type="button" className={small} disabled={!undo.length} onClick={() => undoEdit(false)}>Undo edit</button>
        <button type="button" className={small} disabled={!redo.length} onClick={() => undoEdit(true)}>Redo edit</button></div>}
      {active && <label>{active.heading}<textarea ref={sectionInput} rows={9} maxLength={6500} value={active.text} onChange={event => editSection(event.target.value)} /></label>}
      {!draft.approved && <label className="studio-check"><input type="checkbox" checked={autosave} onChange={event => setAutosave(event.target.checked)} /> Automatically save working edits</label>}
      <p role="status" className="muted">{action.busy ? 'Saving or applying changes…' : dirty ? 'Unsaved edits' : 'Saved revision ' + draft.revision}</p>
      <div className="phase-actions">
        <button className="button button-primary" disabled={!dirty || action.busy}>Save draft</button>
        <button type="button" className={small} disabled={dirty || action.busy || !active} onClick={() => {
          if (draft.manual_sections.includes(section)) setRegenerating(true)
          else regenerate(false)
        }}>{draft.details.memo ? 'Restore original section' : 'Regenerate selected section'}</button>
      </div>
      </fieldset>
    </form>
    </div>
    {draft.details.sources.length > 0 && <details className="professional-source"><summary>Inspect official sources</summary>
      <ResearchSources sources={draft.details.sources} caseId={draft.case_id ?? undefined} /></details>}
    {path && draft.details.annexures.length > 0 && <ul className="professional-list">{draft.details.annexures.map(item =>
      <li key={item.id}>{item.label} · <Link className="text-link" to={path + '/documents?' + new URLSearchParams({
        document: item.id, ...(item.passage_id ? { passage: item.passage_id } : {}),
      })}>{item.name}</Link> · {item.reference}</li>)}</ul>}
    <details className="professional-source studio-preview-wrap" open><summary>Formatting preview</summary>
      <p className="muted">The editor flows continuously. Open the saved PDF to inspect final pagination.</p>
      <button type="button" className={small} disabled={dirty || action.busy} aria-expanded={previewPdf} onClick={() => setPreviewPdf(!previewPdf)}> {previewPdf ? 'Close saved PDF preview' : 'Preview saved PDF pages'}</button>
      {previewPdf && !dirty && <iframe title="Paginated saved draft" className="studio-paginated" src={work.exportUrl(draft.id, 'pdf') + '?working=true&preview=true&revision=' + draft.revision} />}
      <article className="studio-print"><h2>{title}</h2>
        {edits.map(item => <section key={item.id}><h3>{item.heading}</h3><TextBlocks text={item.text} /></section>)}
      </article>
    </details>
    {!path && cases.length > 0 && <form className="form-stack studio-template" onSubmit={event => {
      event.preventDefault()
      void action.run(async () => loadSaved(await studio.link(draft.id, {
        case_id: linkCase, revision: draft.revision, confirmed: linkConfirm,
      })), 'Draft linked to case.')
    }}><label>Link to case<select value={linkCase} required onChange={event => { setLinkCase(event.target.value); setLinkConfirm(false) }}>
      <option value="">Choose an authorized case</option>{cases.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
      <label className="studio-check"><input type="checkbox" required checked={linkConfirm} onChange={event => setLinkConfirm(event.target.checked)} />
        Associate this saved document with the selected case.</label>
      <button className={small} disabled={!linkCase || !linkConfirm || dirty || action.busy}>Confirm case link</button>
    </form>}
    {!draft.approved && <div className="studio-template">
      <label className="studio-check"><input type="checkbox" checked={confirmed} disabled={dirty} onChange={event => setConfirmed(event.target.checked)} />
        I have professionally reviewed this saved revision and its remaining limitations.</label>
      <button className={small} disabled={dirty || staleReport || !confirmed || action.busy} onClick={() => void action.run(async () => {
        const approved = await work.approve(draft.id, draft.revision)
        replace({ ...draft, approved: approved.approved, revision: approved.revision, updated_at: approved.updated_at,
          review: approved.studio_review ?? undefined })
      }, 'Professional review recorded.')}>Mark as professionally reviewed</button>
    </div>}
    <div className="studio-template">
      <label className="studio-check"><input type="checkbox" checked={working} disabled={dirty} onChange={event => setWorking(event.target.checked)} />
        Include the working-draft label on exports.</label>
      <div className="phase-actions">
        <button className={small} onClick={() => void action.run(async () => navigator.clipboard.writeText(title + '\n\n' +
          edits.map(item => item.heading + '\n' + item.text).join('\n\n')), 'Document copied.')}>Copy document</button>
        <button className={small} onClick={() => window.print()}>Print preview</button>
        {!dirty && ((draft.approved && !staleReport) || working) && <>
          <a className={small} href={exportPath('pdf')} download>Export PDF</a>
          <a className={small} href={exportPath('docx')} download>Export DOCX</a>
        </>}
      </div>
    </div>
    {draft.kind === 'consumer_complaint' && <details className="professional-source studio-package"><summary>Filing preparation components</summary>
      <p>Download separate working components. Confirm signatures, applicable proforma, counsel authorization and running page numbers before filing.</p>
      {!dirty && <a className={small} href={work.exportUrl(draft.id, 'pdf') + '?working=true&component=packet'} download>Download working packet with index</a>}
      <ul>{Object.entries(components).map(([key, name]) => <li key={key}><strong>{name}</strong>
        {!dirty && <span><a className="text-link" href={work.exportUrl(draft.id, 'pdf') + '?working=true&component=' + key} download>PDF</a>
          <a className="text-link" href={work.exportUrl(draft.id, 'docx') + '?working=true&component=' + key} download>Word</a></span>}</li>)}</ul>
    </details>}
    <ActionDialog title="Replace edits to this section?" open={regenerating} busy={action.busy} error={action.error}
      confirmLabel="Replace selected section" onClose={() => setRegenerating(false)} onConfirm={() => regenerate(true)}>
      The saved revision keeps the earlier text. Other sections retain their current edits.
    </ActionDialog>
  </section>
}

export function AdvocateStudio({ caseId = '' }: { caseId?: string }) {
  const location = useLocation()
  const [params, setParams] = useSearchParams()
  const selected = params.get('draft') ?? ''
  const caseParam = caseId || params.get('case') || ''
  const selectedKind = params.get('kind') ?? ''
  const kind = ['notice', 'demand_notice', 'client_report', 'research_memo'].includes(selectedKind) ? selectedKind : ''
  const cases = useResource(api.cases)
  const list = useResource(useCallback((signal: AbortSignal) => work.drafts(signal, caseId || undefined), [caseId]))
  const detail = useResource(useCallback((signal: AbortSignal) => selected ? studio.detail(selected, signal) : Promise.resolve(undefined), [selected]))
  const draft = detail.data?.id === selected && (!caseId || detail.data.case_id === caseId) ? detail.data : undefined
  function select(id: string) {
    const next = new URLSearchParams(params)
    if (id) next.set('draft', id)
    else next.delete('draft')
    setParams(next)
  }
  function replace(next: StudioDocument) {
    detail.setData(next)
    if (selected !== next.id) select(next.id)
    list.retry()
  }
  return <div className="phase-stack professional studio">
    {!caseId && <PageHeading title="Drafting Studio" />}
    {caseId && <Link className={small + ' w-fit'} to={'/advocate/drafting?' + new URLSearchParams({ case: caseId })}>Open Drafting Studio</Link>}
    {draft ? <Editor key={draft.id} draft={draft} cases={cases.data ?? []} replace={replace}
      close={() => select('')} /> :
      selected ? <><button className={small + ' w-fit'} onClick={() => select('')}>Back to Drafting Studio</button>
        <ResourceState label="studio draft" error={detail.error || (detail.data ? 'This draft belongs to another case.' : '')} retry={detail.retry} /></> :
      <Generator key={caseParam + ':' + kind} caseId={caseParam} initialKind={kind} handoff={location.state?.researchTurn ? location.state : undefined} cases={cases.data ?? []} onCreate={replace} />}
    <section className="panel detail-panel studio-drafts"><h2>Saved drafts and reports</h2>
      {!list.data ? <ResourceState label="studio drafts" error={list.error} retry={list.retry} /> :
        list.data.some(item => item.studio) ? <ul className="professional-list">{list.data.filter(item => item.studio).map(item => <li key={item.id}>
          <button className="text-link" onClick={() => select(item.id)}>{item.title}</button>
          <div className="phase-actions"><CitizenStatus tone={item.approved ? 'good' : 'neutral'}>{item.approved ? 'Professionally reviewed' : 'Working draft'}</CitizenStatus>
            {item.investigation_changed && <CitizenStatus tone="attention">Investigation changed</CitizenStatus>}</div>
        </li>)}</ul> : <p className="muted">No saved Studio drafts in this view.</p>}
      {list.data?.some(item => !item.studio) && <details className="professional-source"><summary>Earlier drafts</summary>
        <DraftStudio role="advocate" caseId={caseId || undefined} legacyOnly /></details>}
    </section>
  </div>
}

export function StudioChanges({ caseId }: { caseId: string }) {
  const load = useCallback((signal: AbortSignal) => work.drafts(signal, caseId), [caseId])
  const { data } = useResource(load)
  const changed = data?.filter(item => item.studio && item.investigation_changed)
  if (!changed?.length) return null
  return <section className="panel detail-panel"><h2>Studio drafts to review</h2>
    <p>Case findings changed since these drafts were prepared. Open a draft to inspect affected sections.</p>
    <ul className="professional-list">{changed.map(item => <li key={item.id}>
      <Link className="text-link" to={'/advocate/cases/' + caseId + '/reports-drafts?' + new URLSearchParams({ draft: item.id })}>{item.title}</Link>
    </li>)}</ul>
  </section>
}
