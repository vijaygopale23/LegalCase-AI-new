import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import type { CaseRecord } from '../api'
import { useResource } from '../resources'
import { ActionDialog, PageHeading, ResourceState, formatDate } from '../ui'
import { work } from '../workbench/api'
import { ActionFeedback, useAction } from '../workbench/common'
import { DraftStudio } from '../workbench/drafting'
import { studio } from './studio-api'
import type { Preparation, StudioDocument, StudioTemplate } from './studio-api'
import { ResearchSources, TextBlocks } from './studio-content'
import './studio.css'

const small = 'button button-outline button-small'
const fieldArea = new Set(['facts', 'position', 'terms', 'objective', 'jurisdiction', 'limitation', 'opposite_parties', 'relief'])

function Template({ value }: { value: StudioTemplate }) {
  return <details className="professional-source studio-template"><summary>{value.name} · {value.classification}</summary>
    <p>{value.authority} · {value.jurisdiction} · Template version {value.version}</p>
    <p>{value.formatting}</p><p>{value.review}</p><ResearchSources sources={value.sources} />
  </details>
}

function FieldInputs({ labels, values, onChange }: {
  labels: Record<string, string>; values: Record<string, string>; onChange: (values: Record<string, string>) => void
}) {
  return <div className="form-columns studio-fields">{Object.entries(labels).map(([key, label]) =>
    <label key={key}>{label}{fieldArea.has(key) ?
      <textarea maxLength={3500} rows={3} value={values[key] ?? ''} onChange={event => onChange({ ...values, [key]: event.target.value })} /> :
      <input maxLength={3500} value={values[key] ?? ''} inputMode={key === 'response_days' ? 'numeric' : undefined}
        onChange={event => onChange({ ...values, [key]: event.target.value })} />}</label>)}</div>
}

function Documents({ items, selected, onChange }: {
  items: { id: string; name: string }[]; selected: string[]; onChange: (next: string[]) => void
}) {
  return <fieldset><legend>Supporting documents</legend>
    {!items.length && <p className="muted">There are no selectable case documents.</p>}
    {items.map(item => <label key={item.id} className="studio-check"><input type="checkbox" checked={selected.includes(item.id)}
      onChange={event => onChange(event.target.checked ? [...selected, item.id] : selected.filter(id => id !== item.id))} />{item.name}</label>)}
  </fieldset>
}

function Generator({ caseId, cases, onCreate }: { caseId: string; cases: CaseRecord[]; onCreate: (value: StudioDocument) => void }) {
  const types = useResource(studio.templates)
  const action = useAction()
  const [attached, setAttached] = useState(caseId)
  const [instruction, setInstruction] = useState('')
  const [kind, setKind] = useState('')
  const [prepared, setPrepared] = useState<Preparation>()
  const [fields, setFields] = useState<Record<string, string>>({})
  const [annexures, setAnnexures] = useState<string[]>([])
  const [tone, setTone] = useState('formal')
  const [title, setTitle] = useState('')
  const inputs = { case_id: attached || null, kind, instruction }
  function prepare(next = inputs) {
    void action.run(async () => {
      const result = await studio.prepare(next)
      setPrepared(result)
      setFields(result.fields)
      setAnnexures([])
      setKind(result.template?.key ?? next.kind)
      setTitle(result.template?.name ?? '')
    })
  }
  function generate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void action.run(async () => onCreate(await studio.create({ ...inputs,
      request_id: crypto.randomUUID(), fields, annexures, tone, title,
    })), 'Draft created.')
  }
  useEffect(() => {
    if (!caseId) return
    let current = true
    void studio.prepare({ case_id: caseId }).then(value => {
      if (current) setPrepared(value)
    }).catch(() => undefined)
    return () => { current = false }
  }, [caseId])
  return <section className="panel detail-panel studio-generator">
    <h2>Prepare a document</h2><ActionFeedback action={action} />
    {!types.data ? <ResourceState label="document templates" error={types.error} retry={types.retry} /> : <>
      <form className="form-stack" onSubmit={event => { event.preventDefault(); prepare() }}>
        <div className="form-columns">
          <label>Use a case<select value={attached} disabled={Boolean(caseId)} onChange={event => {
            setAttached(event.target.value); setPrepared(undefined); setAnnexures([])
          }}>
            <option value="">Independent document</option>{cases.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
          <label>Template<select value={kind} onChange={event => { setKind(event.target.value); setPrepared(undefined) }}>
            <option value="">Identify from instructions</option>{types.data.map(item => <option key={item.key} value={item.key}>{item.name}</option>)}</select></label>
        </div>
        <label>Drafting instructions<textarea rows={3} maxLength={3500} value={instruction}
          placeholder="For example, draft a legal notice seeking return of a deposit withheld after handover."
          onChange={event => { setInstruction(event.target.value); if (prepared?.template) setPrepared(undefined) }} /></label>
        <button className={small} disabled={action.busy}>Review template and fields</button>
      </form>
      {Boolean(prepared?.recommendations.length) && <section><h3>Recommended for this case</h3><ul className="professional-list">
        {prepared?.recommendations.map(item => <li key={item.key}><button className="text-link" disabled={action.busy}
          onClick={() => prepare({ ...inputs, kind: item.key })}>{types.data?.find(value => value.key === item.key)?.name}</button><p>{item.reason}</p></li>)}
      </ul></section>}
      {prepared && !prepared.template && <p className="muted">Select a template or describe a supported document to see its required fields.</p>}
      {prepared?.template && <form className="form-stack studio-template" onSubmit={generate}>
        <Template value={prepared.template} />
        <div className="form-columns"><label>Document title<input maxLength={140} value={title} onChange={event => setTitle(event.target.value)} /></label>
          <label>Tone<select value={tone} onChange={event => setTone(event.target.value)}>
            <option value="formal">Formal</option><option value="neutral">Neutral</option><option value="settlement">Settlement-oriented</option>
          </select></label></div>
        <FieldInputs labels={prepared.template.field_labels} values={fields} onChange={setFields} />
        {attached && <Documents items={prepared.documents} selected={annexures} onChange={setAnnexures} />}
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
  const [regenerating, setRegenerating] = useState(false)
  const [confirmed, setConfirmed] = useState(false)
  const [working, setWorking] = useState(false)
  const [linkCase, setLinkCase] = useState('')
  const [linkConfirm, setLinkConfirm] = useState(false)
  const dirty = title !== draft.title || JSON.stringify(edits) !== JSON.stringify(draft.details.sections) ||
    JSON.stringify(fields) !== JSON.stringify(draft.details.fields) ||
    JSON.stringify(annexures) !== JSON.stringify(draft.details.annexures.map(item => item.id))
  const active = edits.find(item => item.id === section)
  const path = draft.case_id ? '/advocate/cases/' + draft.case_id : ''
  const staleReport = draft.kind === 'analysis_report' && Boolean(draft.case_id && draft.stale_sections.length)

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const payload = { revision: draft.revision, title, sections: Object.fromEntries(edits.map(item => [item.id, item.text])),
      ...(draft.details.memo ? {} : { fields, annexures }) }
    void action.run(async () => replace(await studio.save(draft.id, payload)), 'Draft revision saved.')
  }
  function regenerate(replaceEdit: boolean) {
    void action.run(async () => {
      replace(await studio.regenerate(draft.id, { revision: draft.revision, section, replace_edit: replaceEdit }))
      setRegenerating(false)
    }, 'Selected section updated.')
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
    <details className="professional-source" open={Boolean(draft.stale_sections.length || draft.template_changed || draft.stale_research)}>
      <summary>Validation and changed sections</summary>
      <ul className="studio-validation">{draft.validation.map(item => <li key={item.item}>{item.item} · <strong>{item.status}</strong></li>)}</ul>
      {draft.stale_research && <p>The case changed after this memorandum was created. Check current findings before using it.</p>}
      {draft.template_changed && <p>The template version changed. Review the current formatting and structure.</p>}
      {draft.stale_sections.map(item => <details className="professional-source" key={item.id}>
        <summary>Review {item.heading}</summary>
        <p><strong>Previous generated text</strong></p><TextBlocks text={item.before} />
        <p><strong>Current suggested text</strong></p><TextBlocks text={item.after} />
      </details>)}
    </details>
    <form className="form-stack studio-template" onSubmit={save}>
      <label>Document title<input required maxLength={140} value={title} onChange={event => setTitle(event.target.value)} /></label>
      {!draft.details.memo && <details className="professional-source"><summary>Template fields and annexures</summary>
        <FieldInputs labels={draft.template.field_labels} values={fields} onChange={setFields} />
        {path && <Documents items={draft.available_documents} selected={annexures} onChange={setAnnexures} />}
        <p className="muted">Save these inputs, then regenerate only the sections that should use them.</p>
      </details>}
      <label>Section<select value={section} onChange={event => setSection(event.target.value)}>
        {edits.map(item => <option key={item.id} value={item.id}>{item.heading}</option>)}</select></label>
      {active && <label>{active.heading}<textarea rows={9} maxLength={6500} value={active.text} onChange={event =>
        setEdits(edits.map(item => item.id === section ? { ...item, text: event.target.value } : item))} /></label>}
      <div className="phase-actions">
        <button className="button button-primary" disabled={!dirty || action.busy}>Save draft</button>
        <button type="button" className={small} disabled={dirty || action.busy || !active} onClick={() => {
          if (draft.manual_sections.includes(section)) setRegenerating(true)
          else regenerate(false)
        }}>{draft.details.memo ? 'Restore original section' : 'Regenerate selected section'}</button>
      </div>
    </form>
    {draft.details.sources.length > 0 && <details className="professional-source"><summary>Inspect official sources</summary>
      <ResearchSources sources={draft.details.sources} caseId={draft.case_id ?? undefined} /></details>}
    {path && draft.details.annexures.length > 0 && <ul className="professional-list">{draft.details.annexures.map(item =>
      <li key={item.id}>{item.label} · <Link className="text-link" to={path + '/documents?' + new URLSearchParams({
        document: item.id, ...(item.passage_id ? { passage: item.passage_id } : {}),
      })}>{item.name}</Link> · {item.reference}</li>)}</ul>}
    <details className="professional-source studio-preview-wrap" open><summary>Formatting preview</summary>
      <article className="studio-print"><h2>{title}</h2>
        {edits.map(item => <section key={item.id}><h3>{item.heading}</h3><TextBlocks text={item.text} /></section>)}
      </article>
    </details>
    {!path && cases.length > 0 && <form className="form-stack studio-template" onSubmit={event => {
      event.preventDefault()
      void action.run(async () => replace(await studio.link(draft.id, {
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
      <button className={small} disabled={dirty || !confirmed || action.busy} onClick={() => void action.run(async () => {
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
    <ActionDialog title="Replace edits to this section?" open={regenerating} busy={action.busy} error={action.error}
      confirmLabel="Replace selected section" onClose={() => setRegenerating(false)} onConfirm={() => regenerate(true)}>
      The saved revision keeps the earlier text. Other sections retain their current edits.
    </ActionDialog>
  </section>
}

export function AdvocateStudio({ caseId = '' }: { caseId?: string }) {
  const [params, setParams] = useSearchParams()
  const selected = params.get('draft') ?? ''
  const caseParam = caseId || params.get('case') || ''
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
    {draft ? <Editor key={draft.id + ':' + draft.revision} draft={draft} cases={cases.data ?? []} replace={replace}
      close={() => select('')} /> :
      selected ? <><button className={small + ' w-fit'} onClick={() => select('')}>Back to Drafting Studio</button>
        <ResourceState label="studio draft" error={detail.error || (detail.data ? 'This draft belongs to another case.' : '')} retry={detail.retry} /></> :
      <Generator key={caseParam} caseId={caseParam} cases={cases.data ?? []} onCreate={replace} />}
    <section className="panel detail-panel studio-drafts"><h2>Saved drafts</h2>
      {!list.data ? <ResourceState label="studio drafts" error={list.error} retry={list.retry} /> :
        list.data.some(item => item.studio) ? <ul className="professional-list">{list.data.filter(item => item.studio).map(item => <li key={item.id}>
          <button className="text-link" onClick={() => select(item.id)}>{item.title}</button>
          <p className="muted">{item.approved ? 'Professionally reviewed' : 'Working draft'}{item.investigation_changed ? ' · Investigation changed' : ''}</p>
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
