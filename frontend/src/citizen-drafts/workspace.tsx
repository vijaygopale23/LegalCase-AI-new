import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { request } from '../api'
import { CitizenStatus, CitizenSurface } from '../citizen-ui'
import { useResource } from '../resources'
import { useSession } from '../session'
import { ResourceState } from '../ui'
import { ActionFeedback, useAction } from '../workbench/common'
import { DraftStudio } from '../workbench/drafting'
import './styles.css'

type Field = { key: string; label: string; value: string }
type Citation = { id: string; title: string; section: string; link: string; retrieved_on?: string }
type Template = { key: string; title: string; purpose: string; when: string; fields: Field[]; classification: string
  status: string; review: string; formatting: string; authority: string; jurisdiction: string; version: number; sources: Citation[]
  official_form?: { title: string; link: string; classification: string } }
type Recommendation = Template & { stage: 'now' | 'later' | 'optional'; relevance: string }
type FileEntry = { id: string; name: string; description: string; date: string; location: string }
type Saved = { id: string; title: string; template: string; revision: number; approved: boolean }
type Section = { title: string; text: string }
type Proposal = { title: string; previous: string; proposed: string; edited: boolean }
type ChangePreview = { sections: Proposal[]; notes: string[]; basis: string }
type Configuration = { fields: Record<string, string>; annexures: string[] }
type Document = Saved & { sections: Section[]; body: string; case_version: string; prepared_at: string; template_info: Template
  missing: string[]; missing_records: string[]; annexures: (FileEntry & { identifier: string })[]
  checklist: { label: string; status: string }[]; update: ChangePreview; available_files: FileEntry[]; field_values: Record<string, string> }
type Workspace = { recommendations: Recommendation[]; report: Template; report_sections: Record<string, string>
  files: FileEntry[]; saved: Saved[]; has_legacy: boolean }

const stages = { now: 'Recommended now', later: 'Useful at a later stage', optional: 'Optional supporting documents' }
const button = 'button button-outline button-small'
const loadContact = (signal: AbortSignal) => request<{ phone: string; account: { email: string } }>('/account/profile', 'GET', undefined, signal)

function TemplateDetails({ template }: { template: Template }) {
  return <div className="draft-template-details">
    <p><strong>{template.classification}</strong> · {template.authority} · Version {template.version}</p>
    <p className="muted">{template.formatting} {template.review}</p>
    {template.official_form && <p>{template.official_form.classification} · <a className="text-link" href={template.official_form.link}
      target="_blank" rel="noreferrer">{template.official_form.title}</a>. Confirm the Commission before using this form.</p>}
    {template.sources.length > 0 && <details><summary>Official sources</summary><ul>
      {Array.from(new Map(template.sources.map(source => [source.id, source])).values()).map(source => <li key={source.id}>
        <a className="text-link" href={source.link} target="_blank" rel="noreferrer">{source.title} · {source.section}</a>
        {source.retrieved_on && <span className="muted"> · Retrieved {source.retrieved_on}</span>}
      </li>)}
    </ul></details>}
  </div>
}

function Generator({ template, files, busy, generate }: { template: Template; files: FileEntry[]; busy: boolean
  generate: (fields: Record<string, string>, annexures: string[]) => void }) {
  const { account } = useSession()
  const contact = useResource(loadContact)
  const contactField = template.fields.some(field => field.key === 'contact' && !field.value)
  const contactValue = [contact.data?.account.email, contact.data?.phone].filter(Boolean).join(' · ')
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const fields = Object.fromEntries(template.fields.map(field => [field.key, String(form.get(field.key) ?? '')]))
    generate(fields, form.getAll('annexure').map(String))
  }
  const fields = template.fields.map(field => ({
    ...field, value: field.value || (['sender', 'complainant_name'].includes(field.key) ? account?.name ?? '' : ''),
  }))
  const missing = fields.filter(field => field.key !== 'language' && !field.value)
  const populated = fields.filter(field => field.key !== 'language' && field.value)
  return <form id="draft-generator" className="form-stack draft-generator" onSubmit={submit}>
    <h3>Prepare {template.title}</h3>
    <details className="cit-source"><summary>Document type and official references</summary><TemplateDetails template={template} /></details>
    {fields.some(field => field.key === 'language') && <label>Email language<select name="language" defaultValue="en">
      <option value="en">English</option><option value="hi">Hindi correspondence</option><option value="mr">Marathi correspondence</option>
    </select><span className="muted">Case facts and custom requests retain their original wording. Common remedy labels use the selected language.</span></label>}
    {missing.length > 0 && <><p>Fill in the details you know. Blank fields appear as placeholders.</p>
      <div className="form-columns">{missing.map(field => <div key={field.key}><label>{field.label}
        <textarea rows={2} name={field.key} maxLength={1800} /></label>
        {field.key === 'contact' && contactField && contactValue && <button className="text-link" type="button" onClick={event => {
          const field = event.currentTarget.closest('form')?.elements.namedItem('contact')
          if (field instanceof HTMLTextAreaElement) { field.value = contactValue; field.focus() }
        }}>Use my profile contact details</button>}</div>)}</div></>}
    {populated.length > 0 && <details open><summary>Review information already filled in</summary>
      <div className="form-columns">{populated.map(field => <label key={field.key}>{field.label}
        <textarea rows={2} name={field.key} maxLength={1800} defaultValue={field.value} /></label>)}</div></details>}
    {files.length > 0 && <fieldset><legend>Select uploaded records to reference as annexures</legend>
      <div className="draft-checks">{files.map(file => <label className="check-row" key={file.id}>
        <input type="checkbox" name="annexure" value={file.id} /> {file.name} <span className="muted">{file.description}</span>
      </label>)}</div></fieldset>}
    <button className="button button-primary w-fit" type="submit" disabled={busy}>Generate draft</button>
  </form>
}

function TemplateCards({ items, selected, busy, select }: {
  items: Recommendation[]; selected: string; busy: boolean; select: (key: string) => void
}) {
  return <ul className="cit-template-grid">{items.map(item => <li key={item.key} className="cit-template">
    <CitizenStatus tone={item.stage === 'now' ? 'good' : 'neutral'}>{stages[item.stage]}</CitizenStatus>
    <h3>{item.title}</h3><p>{item.purpose}</p><p className="muted">{item.classification}</p>
    <button className={selected === item.key ? 'button button-primary' : button} type="button" onClick={() => select(item.key)}
      disabled={busy} aria-pressed={selected === item.key}>Prepare document<span className="sr-only"> — {item.title}</span></button>
  </li>)}</ul>
}

function PreviewText({ value }: { value: string }) {
  const lines = value.split('\n')
  const blocks = []
  for (let i = 0; i < lines.length;) {
    const line = lines[i]
    if (!/^\| .+ \|$/.test(line)) {
      if (line.trim()) blocks.push(<p key={i}>{line}</p>)
      i++
      continue
    }
    const start = i
    const rows = []
    while (i < lines.length && /^\| .+ \|$/.test(lines[i])) {
      rows.push(lines[i].slice(1, -1).split('|').map(cell => cell.trim()))
      i++
    }
    blocks.push(<div key={start} className="draft-table"><table>
      <thead><tr>{rows[0].map((cell, column) => <th key={column} scope="col">{cell}</th>)}</tr></thead>
      <tbody>{rows.slice(1).map((row, index) => <tr key={index}>{row.map((cell, column) => <td key={column}>{cell}</td>)}</tr>)}</tbody>
    </table></div>)
  }
  return <>{blocks}</>
}

function ConfigurationForm({ document, busy, preview }: { document: Document; busy: boolean; preview: (configuration: Configuration) => void }) {
  if (document.template === 'report' || !(document.template_info.fields.length || document.available_files.length)) return null
  return <details><summary>Update document fields or selected annexures</summary>
    <form className="form-stack" onSubmit={event => {
      event.preventDefault()
      const data = new FormData(event.currentTarget)
      preview({ fields: Object.fromEntries(document.template_info.fields.map(field => [field.key, String(data.get(field.key) ?? '')])),
        annexures: data.getAll('annexure').map(String) })
    }}>
      <div className="form-columns">{document.template_info.fields.map(field => <label key={field.key}>{field.label}
        <textarea rows={2} maxLength={1800} name={field.key} defaultValue={document.field_values?.[field.key] ?? ''} />
      </label>)}</div>
      {document.available_files.length > 0 && <fieldset><legend>Uploaded records</legend>
        <div className="draft-checks">{document.available_files.map(file => <label className="check-row" key={file.id}>
          <input type="checkbox" name="annexure" value={file.id} defaultChecked={document.annexures.some(item => item.id === file.id)} /> {file.name}
        </label>)}</div></fieldset>}
      <button type="submit" className={button} disabled={busy}>Preview field and annexure changes</button>
    </form>
  </details>
}

function Editor({ document, caseId, busy, save, approve, refresh, configure }: { document: Document; caseId: string; busy: boolean
  save: (title: string, sections: Section[]) => void; approve: () => void
  refresh: (replace: string[], basis: string, configuration?: Configuration) => void
  configure: (configuration: Configuration) => Promise<ChangePreview> }) {
  const [title, setTitle] = useState(document.title)
  const [sections, setSections] = useState(document.sections)
  const [copyState, setCopyState] = useState('')
  const [reviewed, setReviewed] = useState(false)
  const [proposal, setProposal] = useState<{ input: Configuration; preview: ChangePreview }>()
  const previewAction = useAction()
  const edited = title !== document.title || sections.some((part, i) => part.text !== document.sections[i].text)
  const stale = Boolean(document.update.notes.length || document.update.sections.length)
  const ready = document.approved && !stale && !edited && !proposal
  const changes = proposal?.preview ?? document.update
  const isReport = document.template === 'report'
  const base = '/api/cases/' + caseId + '/draft-workspace/' + document.id
  const copy = async () => {
    const value = title + '\n\n' + sections.map(part => part.title + '\n' + part.text).join('\n\n')
    try { await navigator.clipboard.writeText(value); setCopyState('Document copied.') }
    catch {
      const field = window.document.getElementById('draft-copy-fallback') as HTMLTextAreaElement | null
      if (field) { field.value = value; field.hidden = false; field.focus(); field.select() }
      setCopyState('Text selected. Use your device’s copy command.')
    }
  }
  return <div className="form-stack">
    <TemplateDetails template={document.template_info} />
    <ConfigurationForm document={document} busy={busy || previewAction.busy} preview={input =>
      void previewAction.run(async () => setProposal({ input, preview: await configure(input) }))} />
    <ActionFeedback action={previewAction} />
    {document.missing.length > 0 && <p><strong>Information to confirm</strong> {document.missing.join(', ')}</p>}
    {document.missing_records.length > 0 && <p><strong>Evidence still to collect or verify</strong> {document.missing_records.join(', ')}</p>}
    {(stale || proposal) && <details className="draft-changes" key={proposal?.preview.basis ?? 'case'} open={proposal ? true : undefined}>
      <summary>{proposal ? 'Review the proposed document changes' : 'Review updates from this case'}</summary>
      <p>Choose the sections to replace. Sections you leave unchecked retain their current text.</p>
      {changes.notes.map(note => <p key={note}>{note}</p>)}
      <form onSubmit={event => {
        event.preventDefault()
        refresh(new FormData(event.currentTarget).getAll('replace').map(String), changes.basis, proposal?.input)
      }}>
        {changes.sections.map(part => <div key={part.title}>
          <label className="check-row"><input type="checkbox" value={part.title} name="replace" />{part.title}{part.edited && ' · Includes your edits'}</label>
          <details><summary>Compare generated text</summary>
            <div className="draft-compare"><div><strong>Previous</strong><PreviewText value={part.previous} /></div>
              <div><strong>Proposed</strong><PreviewText value={part.proposed} /></div></div>
          </details>
        </div>)}
        <button type="submit" className={button} disabled={busy || edited}>Apply reviewed updates</button>
        {proposal && <button type="button" className={button} onClick={() => setProposal(undefined)}>Cancel proposal</button>}
        {edited && <p className="muted">Save your edits before applying updates.</p>}
      </form>
    </details>}
    <form className="form-stack" onSubmit={event => { event.preventDefault(); save(title, sections) }}>
      <label>Document title<input value={title} maxLength={140} onChange={event => setTitle(event.target.value)} required /></label>
      <div className="draft-section-editors">{sections.map((part, index) => <details key={part.title}>
        <summary>{part.title}</summary>
        <label>Section text<textarea rows={6} maxLength={38000} value={part.text} onChange={event => {
          const text = event.target.value
          setSections(current => current.map((section, i) => i === index ? { ...section, text } : section))
        }} /></label>
      </details>)}</div>
      <button type="submit" className="button button-primary w-fit" disabled={busy || !edited}>{isReport ? 'Save report' : 'Save draft'}</button>
    </form>
    {document.checklist.length > 0 && <details><summary>Filing preparation checklist</summary>
      <ul className="draft-checks">{document.checklist.map(item => <li key={item.label}>{item.label} · <strong>{item.status}</strong></li>)}</ul>
      <p className="muted">Confirm filing requirements with the registry or a legal adviser.</p>
    </details>}
    {document.annexures.length > 0 && <details><summary>Selected annexures</summary><ul className="draft-checks">
      {document.annexures.map(file => <li key={file.id}>
        {file.identifier} · <Link className="text-link" to={'/citizen/cases/' + caseId + '/documents?document=' + file.id}>{file.name}</Link>
        {file.location && ' · ' + file.location}
      </li>)}</ul></details>}
    <article className="draft-preview" aria-label="Document preview">
      <h3>{title}</h3>
      {isReport && <p>Prepared {document.prepared_at} · Case version {document.case_version.slice(0, 16)}</p>}
      {sections.map(part => <section key={part.title}><h4>{part.title}</h4><PreviewText value={part.text} /></section>)}
    </article>
    {!ready && <div className="draft-approval">
      <label className="check-row"><input type="checkbox" checked={reviewed} onChange={event => setReviewed(event.target.checked)}
        disabled={edited || stale || !!proposal} /> I reviewed this saved document and its limitations.</label>
      <button type="button" className={button} onClick={approve} disabled={!reviewed || edited || stale || !!proposal || busy}>Approve for export</button>
    </div>}
    <div className="phase-actions">
      <button type="button" className={button} onClick={() => void copy()}>Copy document</button>
      {ready && <><a className={button} href={base + '/export/pdf'}>Download PDF</a>
        <a className={button} href={base + '/export/docx'}>Download DOCX</a>
        <button type="button" className={button} onClick={() => window.print()}>Print</button></>}
    </div>
    <textarea id="draft-copy-fallback" aria-label="Copy document text" hidden />
    <p className="muted" role="status">{copyState}</p>
  </div>
}

export function CitizenDrafts({ caseId }: { caseId: string }) {
  const base = '/cases/' + caseId + '/draft-workspace'
  const [params] = useSearchParams()
  const [selected, setSelected] = useState(params.get('kind') ?? '')
  const [document, setDocument] = useState<Document>()
  const load = useCallback((signal: AbortSignal) => request<Workspace>(base, 'GET', undefined, signal), [base])
  const resource = useResource(load)
  const action = useAction()
  const data = resource.data
  if (!data) return <ResourceState error={resource.error} retry={resource.retry} label="draft workspace" />
  const template = data.recommendations.find(item => item.key === selected)
  const recommended = data.recommendations.filter(item => item.stage === 'now').slice(0, 3)
  const other = data.recommendations.filter(item => !recommended.includes(item))
  function select(key: string) {
    setSelected(key)
    window.requestAnimationFrame(() => window.document.getElementById('draft-generator')?.scrollIntoView({ block: 'nearest' }))
  }
  function run(path: string, method: string, body: object | undefined, message: string) {
    void action.run(async () => {
      const value = await request<Document>(base + path, method, body)
      setDocument(value)
      resource.setData({ ...data!, saved: [value, ...data!.saved.filter(item => item.id !== value.id)] })
      if (method === 'POST' || method === 'GET') window.requestAnimationFrame(() => window.document.getElementById('document-editor')?.scrollIntoView())
    }, message)
  }
  function build(key: string, fields: Record<string, string>, annexures: string[], sections: string[] = []) {
    run('', 'POST', { template: key, fields, annexures, sections }, 'Document prepared.')
  }
  return <div className="phase-stack citizen-drafts">
    <ActionFeedback action={action} />
    <CitizenSurface title="Recommended documents">
      {recommended.length > 0 ? <TemplateCards items={recommended} selected={selected} busy={action.busy} select={select} /> :
        <p className="muted">There are no immediate document recommendations. You can prepare a case report below.</p>}
      {other.length > 0 && <details className="cit-source" open={other.some(item => item.key === selected) || undefined}>
        <summary>Other available documents ({other.length})</summary>
        <TemplateCards items={other} selected={selected} busy={action.busy} select={select} />
      </details>}
      {template && <Generator key={template.key} template={template} files={data.files} busy={action.busy}
        generate={(fields, attachments) => build(template.key, fields, attachments)} />}
    </CitizenSurface>
    <section id="document-editor" className="cit-surface"><div className="cit-section-title"><h2>Saved drafts and reports</h2></div>
      {data.saved.length > 0 && <ul className="cit-compact-list">{data.saved.map(item => <li key={item.id}>
        <button className="cit-compact-row cit-saved-row" type="button" disabled={action.busy}
          aria-pressed={item.id === document?.id} onClick={() => run('/' + item.id, 'GET', undefined, '')}>
          <span>{item.title}</span><CitizenStatus>{item.approved ? 'Approved revision' : 'Working document'}</CitizenStatus>
        </button></li>)}</ul>}
      {params.get('document') && document?.id !== params.get('document') && data.saved.some(item => item.id === params.get('document')) &&
        <button type="button" className={button} onClick={() => run('/' + params.get('document'), 'GET', undefined, '')}>Open document to review</button>}
      {document ? <Editor key={document.id + '-' + document.revision + '-' + document.approved} document={document} caseId={caseId}
        busy={action.busy} save={(title, sections) => run('/' + document.id, 'PUT', { revision: document.revision, title, sections }, 'Edits saved.')}
        approve={() => run('/' + document.id + '/approve', 'PUT', { revision: document.revision, reviewed: true }, 'Approved for export.')}
        refresh={(replace, basis, configuration) => run('/' + document.id + '/refresh', 'PUT', { revision: document.revision, basis, replace, configuration }, 'Reviewed updates saved.')}
        configure={configuration => request<ChangePreview>(base + '/' + document.id + '/preview-configuration', 'POST', configuration)} />
        : <p className="muted">Generate or open a saved document to review its contents.</p>}
      {data.has_legacy && <details><summary>Earlier saved drafts</summary><DraftStudio caseId={caseId} role="citizen" legacyOnly /></details>}
    </section>
    <CitizenSurface title="Case preparation report">
      <p>Choose the case information to include for your own review or selective sharing.</p>
      <form className="form-stack" onSubmit={event => {
        event.preventDefault()
        build('report', {}, [], new FormData(event.currentTarget).getAll('section').map(String))
      }}>
        <fieldset><legend>Report sections</legend><div className="draft-checks draft-check-columns">
          {Object.entries(data.report_sections).map(([key, label]) => <label className="check-row" key={key}>
            <input type="checkbox" value={key} name="section" defaultChecked /> {label}
          </label>)}
        </div></fieldset>
        <button type="submit" className="button button-primary w-fit" disabled={action.busy}>Generate case report</button>
      </form>
    </CitizenSurface>
  </div>
}
