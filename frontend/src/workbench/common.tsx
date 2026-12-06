import { ArrowUpRight, FileText } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { readableError } from '../api'
import type { PortalRole } from '../api'
import { Feedback } from '../ui'
import type { Citation } from '../phase2/api'
import type { Source } from './api'

export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  async function run(action: () => Promise<void>, success = '') {
    setBusy(true)
    setError('')
    setMessage('')
    try { await action(); setMessage(success) }
    catch (problem) { setError(readableError(problem)) }
    finally { setBusy(false) }
  }

  return { busy, error, message, run }
}

export function ActionFeedback({ action }: { action: ReturnType<typeof useAction> }) {
  return <>{action.error && <Feedback error>{action.error}</Feedback>}{action.message && <Feedback>{action.message}</Feedback>}</>
}

export function Badge({ status }: { status: string }) {
  const labels: Record<string, string> = { reviewed: 'Human reviewed', pending: 'Pending', responded: 'Responded', confirmed: 'Confirmed conflict' }
  const style = ['confirmed', 'disputed', 'missing', 'expired'].includes(status) ? 'evidence-disputed'
    : ['reviewed', 'accepted', 'responded', 'available'].includes(status) ? 'evidence-available' : 'status-muted'
  return <span className={'status-badge ' + style}>{labels[status] ?? status.charAt(0).toUpperCase() + status.slice(1)}</span>
}

export function SourceList({ items, caseId, role = 'advocate' }: { items: Source[]; caseId: string; role?: PortalRole }) {
  if (!items.length) return <p className="muted">No source recorded.</p>
  const base = '/' + role + '/cases/' + caseId
  return <ul className="workspace-sources">{items.map((item, position) => <li key={item.id + '-' + position}>
    {item.document_id ? <Link className="text-link" to={base + '/documents?' + new URLSearchParams({
      document: item.document_id, ...(item.passage_id ? { passage: item.passage_id } : {}),
    })}><FileText size={15} aria-hidden="true" />{item.title}{item.locator ? ' · ' + item.locator : ''}</Link> :
      item.url ? <a className="text-link" href={item.url} target="_blank" rel="noreferrer">{item.title} · {item.locator} <ArrowUpRight size={14} aria-hidden="true" /></a> :
      <details><summary>{item.title}</summary><blockquote>{item.quote}</blockquote></details>}
    {(item.document_id || item.url) && item.quote && <blockquote>{item.quote}</blockquote>}
  </li>)}</ul>
}

export function OfficialPassages({ items }: { items: Citation[] }) {
  return <ul className="phase-findings">{items.map((item, position) => <li key={item.passage_id + '-' + position}>
    <a className="text-link" href={item.pdf_url + '#page=' + item.page} target="_blank" rel="noreferrer">
      {item.act}, section {item.section}, PDF page {item.page} <ArrowUpRight size={15} aria-hidden="true" />
    </a>
    <blockquote>{item.quote}</blockquote><small className="muted">{item.jurisdiction} · {item.version}</small>
  </li>)}</ul>
}
