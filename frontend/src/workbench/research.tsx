import { Search } from 'lucide-react'
import { useState } from 'react'
import type { FormEvent } from 'react'
import type { Report } from '../phase2/api'
import { PageHeading } from '../ui'
import { work } from './api'
import { ActionFeedback, OfficialPassages, useAction } from './common'

export function LegalResearch() {
  const action = useAction()
  const [result, setResult] = useState<Report>()
  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    void action.run(async () => setResult(await work.research(String(fields.get('query')), fields.has('explain'))))
  }

  return <div className="phase-stack"><PageHeading title="Legal Research" description="Search the available official Maharashtra rental provisions and open the source PDF at the cited page." />
    <ActionFeedback action={action} />
    <section className="panel detail-panel"><h2>Search official law</h2>
      <form className="form-stack workspace-editor" onSubmit={search}>
        <label>Legal query<input required name="query" minLength={4} maxLength={1000} placeholder="For example, Maharashtra rental agreement registration" /></label>
        <label className="phase-check workspace-review"><input type="checkbox" name="explain" /> Request a Gemini explanation of the public topic and retrieved law</label>
        <button className="button button-primary w-fit" disabled={action.busy} type="submit"><Search size={16} aria-hidden="true" />{action.busy ? 'Searching…' : 'Find official sources'}</button>
      </form>
    </section>
    {result && <section className="panel detail-panel"><h2>Research results</h2><p>{result.message}</p>
      {result.model && <p className="muted">{result.model} · Check the law’s applicability before use.</p>}
      {result.explanation.length > 0 && <ul className="phase-findings">{result.explanation.map((item, index) =>
        <li key={item.title + '-' + index}><strong>{item.title}</strong><p>{item.text}</p><OfficialPassages items={item.citations} /></li>,
      )}</ul>}
      {result.sources.length > 0 && <><h3 className="workspace-editor">Retrieved official passages</h3><OfficialPassages items={result.sources} /></>}
    </section>}
  </div>
}
