import { ArrowLeft, ArrowRight, Check, FileText, Paperclip, ShieldCheck, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { readableError, request } from './api'
import { useCitizenSession } from './citizen-session'
import { CitizenSurface, citizenCase } from './citizen-ui'
import { acceptedDocuments, preparationApi, validDocument } from './preparation/api'
import { Breadcrumb, Feedback, PageHeading } from './ui'

const steps = ['Your situation', 'Key details', 'Documents', 'Review']
type Preview = { title: string; category: string; subtype: string; facts: { label: string; value: string }[] }
export function CitizenNewCase() {
  const { draft, setDraft, clearDraft } = useCitizenSession()
  const navigate = useNavigate()
  const [files, setFiles] = useState<File[]>([])
  const [classification, setClassification] = useState<Preview>()
  const field = useRef<HTMLHeadingElement>(null)
  const lock = useRef(false)
  const attempt = useRef<{ id: string; key: string }>({ id: '', key: '' })
  const uploaded = useRef(new Set<File>())
  const [caseId, setCaseId] = useState('')
  const [progress, setProgress] = useState('')
  const [transfer, setTransfer] = useState<number>()
  const [error, setError] = useState('')
  const [fictional, setFictional] = useState(false)
  const step = draft.step
  const { title, description, location, outcome } = draft

  useEffect(() => { if (step > 0) field.current?.focus() }, [step])
  useEffect(() => {
    if (step !== 3) return
    const controller = new AbortController()
    void request<Preview>('/assistant/preparation/preview', 'POST',
      { description: description.trim(), location, outcome, request_id: crypto.randomUUID() }, controller.signal)
      .then(setClassification).catch(() => { /* Creation still uses the server classification. */ })
    return () => controller.abort()
  }, [description, location, outcome, step])

  function update(value: Partial<typeof draft>) {
    setDraft({ ...draft, ...value })
  }

  function queue(items: File[]) {
    if (progress) return
    const invalid = items.filter(file => !validDocument(file))
    setError(invalid.length ? 'Choose a nonempty PDF, DOCX, TXT, JPG or PNG within the upload limit. Check ' + invalid.map(file => file.name).join(', ') + '.' : '')
    setFiles(current => [...new Map([...current, ...items.filter(validDocument)].map(file =>
      [file.name + ':' + file.size + ':' + file.lastModified, file])).values()])
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (lock.current) return
    setError('')
    if (step < 3) {
      if (step === 0 && description.trim().length < 12) {
        setError('Describe what happened in at least one short sentence.')
        return
      }
      update({ step: step + 1 })
      return
    }
    lock.current = true
    try {
      const payload = { description: description.trim(), location, outcome, title: title.trim() }
      const key = JSON.stringify(payload)
      if (key !== attempt.current.key) attempt.current = { key, id: crypto.randomUUID() }
      setProgress('Creating your case…')
      const record = await request<{ id: string }>('/assistant/preparation', 'POST', { ...payload, request_id: attempt.current.id })
      setCaseId(record.id)
      for (const file of files) {
        if (uploaded.current.has(file)) continue
        setTransfer(0)
        setProgress('Uploading ' + file.name)
        await preparationApi.upload(record.id, file, sent => {
          setTransfer(sent)
          if (sent === 1) setProgress('Reading ' + file.name)
        })
        uploaded.current.add(file)
      }
      setTransfer(undefined)
      if (fictional) {
        setProgress('Reviewing confirmed fictional details…')
        await request('/cases/' + record.id + '/preparation/assist', 'POST', { fictional_for_gemini: true })
      }
      clearDraft()
      navigate(citizenCase(record.id), { state: { saved: 'Your case is ready.' } })
    } catch (problem) {
      setError(readableError(problem))
    } finally {
      lock.current = false
      setProgress('')
      setTransfer(undefined)
    }
  }

  return <>
    <Breadcrumb to="/citizen/cases" label="My Cases" current="New Case" />
    <PageHeading title="Start a new case" description="Tell us what happened. You can add more details as you go." />
    <div className="cit-intake-grid">
      <CitizenSurface className="cit-intake-main">
        <ol className="cit-steps" aria-label="Case intake progress">{steps.map((label, index) =>
          <li key={label} aria-current={index === step ? 'step' : undefined} className={index <= step ? 'is-reached' : ''}>
            <span aria-hidden="true">{index < step ? <Check size={14} /> : index + 1}</span><span>{label}</span></li>
        )}</ol>
        <form className="form-stack" onSubmit={submit}>
          <h2 tabIndex={-1} ref={field}>{['What happened?', 'A few details', 'Do you have any documents?', 'Review your case'][step]}</h2>
          {error && <Feedback error>{error}</Feedback>}
          {step === 0 && <label>Describe your legal problem<textarea name="description" required minLength={12} rows={7} maxLength={10000}
            value={description} onChange={event => { setClassification(undefined); update({ description: event.target.value, title: '' }) }}
            placeholder="I bought a laptop two months ago. It stopped working, and the seller has refused to repair it under warranty." /></label>}
          {step === 1 && <>
            <label>Where did it happen? <span className="optional-label">Optional</span><input name="location" value={location} maxLength={180}
              onChange={event => update({ location: event.target.value })} placeholder="City and state" /></label>
            <label>What outcome would you like? <span className="optional-label">Optional</span><input name="outcome" value={outcome} maxLength={500}
              onChange={event => update({ outcome: event.target.value })} placeholder="For example, a refund or a written response" /></label>
          </>}
          {step === 2 && <>
            <p className="muted">Add invoices, agreements, messages, or other useful records. You can also upload them later.</p>
            <div className="cit-drop-zone" onDragOver={event => event.preventDefault()} onDrop={event => { event.preventDefault(); queue(Array.from(event.dataTransfer.files)) }}>
              <Paperclip size={23} aria-hidden="true" /><label>Choose or drop files<input type="file" multiple accept={acceptedDocuments}
                onChange={event => { queue(Array.from(event.target.files ?? [])); event.target.value = '' }} /></label>
              <p>PDF, DOCX, TXT, JPG or PNG</p>
            </div>
            {files.length > 0 && <ul className="cit-file-list">{files.map(file => <li key={file.name + file.lastModified}>
              <FileText size={17} aria-hidden="true" /><span>{file.name}</span><button className="icon-button" type="button"
                aria-label={'Remove ' + file.name} onClick={() => setFiles(items => items.filter(item => item !== file))}><X size={17} /></button></li>)}</ul>}
          </>}
          {step === 3 && <>
            {classification && <div className="cit-intake-review"><strong>Suggested category</strong><span>{classification.category} · {classification.subtype}</span></div>}
            {Boolean(classification?.facts.length) && <div><h3>Details from your description</h3>
              <dl className="cit-review-list">{classification?.facts.map(item => <div key={item.label}><dt>{item.label}</dt><dd>{item.value}</dd></div>)}</dl>
              <p className="muted">To correct these details, go back and edit your description.</p></div>}
            <label>Case title <span className="optional-label">Optional</span><input value={title} placeholder={classification?.title ?? 'Suggested from your description'} maxLength={140}
              disabled={Boolean(caseId || progress)}
              onChange={event => update({ title: event.target.value })} /></label>
            <details className="cit-source"><summary>Review your description</summary><p className="description-text">{description}</p></details>
            <dl className="cit-review-list">
              <div><dt>Location</dt><dd>{location || 'To confirm'}</dd></div>
              <div><dt>Preferred outcome</dt><dd>{outcome || 'To confirm'}</dd></div>
              <div><dt>Documents selected</dt><dd>{files.length ? files.map(file => file.name).join(', ') : 'None yet'}</dd></div>
            </dl>
            <details className="cit-source"><summary>Optional assistance for fictional examples</summary><label className="check-row">
              <input type="checkbox" checked={fictional} onChange={event => setFictional(event.target.checked)} disabled={Boolean(progress)} />
              This case is entirely fictional. Allow Gemini to prioritize reported details.</label></details>
          </>}
          {progress && <div role="status" className="cit-upload-progress"><p>{progress}</p>
            {transfer !== undefined && <progress max={1} value={transfer} aria-label="File transfer progress" />}</div>}
          <div className="cit-form-nav">
            {step === 0 ? <Link to="/citizen" className="button button-text">Cancel</Link> : <button type="button" className="button button-outline"
              disabled={Boolean(progress || caseId)} onClick={() => { setError(''); update({ step: step - 1 }) }}><ArrowLeft size={17} /> Back</button>}
            {caseId && error && <Link to={citizenCase(caseId)} className="text-link" onClick={clearDraft}>Open saved case</Link>}
            <button type="submit" className="button button-primary" disabled={Boolean(progress)}>
              {step === 3 ? caseId ? 'Retry remaining work' : 'Create case' : 'Continue'} <ArrowRight size={17} aria-hidden="true" /></button>
          </div>
        </form>
      </CitizenSurface>
      <CitizenSurface title="Before you begin" className="cit-intake-help">
        <p>Start with who was involved, what happened, and when. Include any dates or amounts you remember.</p>
        <p><ShieldCheck size={17} aria-hidden="true" /> Your case stays private until you choose to share it.</p>
        {description && <p className="muted">Your text is kept while you move around this signed-in session.</p>}
      </CitizenSurface>
    </div>
  </>
}
