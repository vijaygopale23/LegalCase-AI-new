import { ArrowRight, CheckCircle2, CircleHelp, FileCheck2 } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import type { Source } from './workbench/api'
import { SourceList } from './workbench/common'

export const citizenCase = (id: string) => '/citizen/cases/' + id
export const conversationPath = (id: string, invitation: string) => '/citizen/messages?' +
  new URLSearchParams({ case: id, thread: invitation })

export function useCitizenView() {
  const [params, setParams] = useSearchParams()
  return {
    detailed: params.get('detail') === '1',
    change: (detailed: boolean) => {
      const next = new URLSearchParams(params)
      if (detailed) next.set('detail', '1')
      else next.delete('detail')
      setParams(next, { replace: true, preventScrollReset: true })
    },
  }
}

export function ViewSwitch({ detailed, change }: ReturnType<typeof useCitizenView>) {
  return <div className="cit-segmented" role="group" aria-label="Level of detail">
    <button type="button" aria-pressed={!detailed} onClick={() => change(false)}>Simple view</button>
    <button type="button" aria-pressed={detailed} onClick={() => change(true)}>Detailed view</button>
  </div>
}

export function CitizenSurface({ title, aside, className = '', children }: {
  title?: string; aside?: ReactNode; className?: string; children: ReactNode
}) {
  return <section className={'cit-surface ' + className}>
    {title && <div className="cit-section-title"><h2>{title}</h2>{aside}</div>}
    {children}
  </section>
}

export function CitizenStatus({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'good' | 'attention' | 'danger' | 'info' }) {
  return <span className={'cit-status is-' + tone}>{tone === 'good' && <CheckCircle2 size={13} aria-hidden="true" />}{children}</span>
}

export function RecordsReady({ count, total }: { count: number; total: number }) {
  return <div className="cit-readiness"><FileCheck2 size={18} aria-hidden="true" /><div>
    <strong>{total ? count + ' of ' + total + ' relevant records available' : 'Checklist in preparation'}</strong>
    {total > 0 && <progress aria-label="Relevant records available" value={count} max={total} />}
  </div></div>
}

export function CitizenNext({ title, detail, to, label = 'Continue', urgent, heading = 'Recommended next action' }: {
  title: string; detail: string; to?: string; label?: string; urgent?: boolean; heading?: string
}) {
  return <section className={'cit-next' + (urgent ? ' is-urgent' : '')}>
    <div><div className="cit-next-label"><CircleHelp size={17} aria-hidden="true" /> {heading}</div>
      <h2>{title}</h2><p>{detail}</p></div>
    {to && <Link className="button button-primary" to={to}>{label}<ArrowRight size={17} aria-hidden="true" /></Link>}
  </section>
}

export function CitizenSources({ items, caseId, label = 'View sources' }: { items: Source[]; caseId: string; label?: string }) {
  if (!items.length) return null
  return <details className="cit-source"><summary>{label}</summary><SourceList items={items} caseId={caseId} role="citizen" /></details>
}
