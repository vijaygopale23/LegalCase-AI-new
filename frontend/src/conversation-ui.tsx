import { useEffect, useId, useRef } from 'react'
import type { KeyboardEvent } from 'react'
import { BookOpen, ChevronDown, Search, X } from 'lucide-react'
import { ResearchSources } from './professional/studio-content'
import type { Reference } from './professional/studio-api'
import './conversation.css'

export function submitOnEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
    event.preventDefault()
    event.currentTarget.form?.requestSubmit()
  }
}

export function jumpToQuestion(id: string, update: (value: string) => void, value: string) {
  update(value)
  document.getElementById(id)?.focus()
}

export async function copyAnswer(text: string) {
  if (navigator.clipboard?.writeText) {
    try { await navigator.clipboard.writeText(text); return } catch { /* Try the selection available in this browser. */ }
  }
  const temporary = document.createElement('textarea')
  temporary.value = text
  temporary.readOnly = true
  temporary.style.cssText = 'position:fixed;inset:0 auto auto -999px;'
  const active = document.activeElement
  document.body.append(temporary)
  temporary.select()
  try {
    if (!document.execCommand('copy')) throw new Error('Select and copy the response text.')
  } finally {
    temporary.remove()
    if (active instanceof HTMLElement) active.focus({ preventScroll: true })
  }
}

export function useLatestTurn(lastMessage: string | undefined) {
  const transcript = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const area = transcript.current
    if (!lastMessage || !area) return
    const turn = area.lastElementChild
    if (turn instanceof HTMLElement) area.scrollTop = area.scrollTop + turn.getBoundingClientRect().top - area.getBoundingClientRect().top
  }, [lastMessage])
  return transcript
}

export function SourcePanel({ sources, caseId, label = 'Official sources' }: { sources: Reference[]; caseId?: string; label?: string }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const id = useId()
  if (!sources.length) return null
  return <>
    <button className="chat-tool" type="button" onClick={() => dialog.current?.showModal()}><BookOpen size={16} aria-hidden="true" />
      {label} <span className="chat-source-count">{sources.length}</span></button>
    <dialog className="chat-source-panel" ref={dialog} aria-labelledby={id}>
      <header><h2 id={id}>{label}</h2><button className="chat-tool" type="button" aria-label="Close sources" onClick={() => dialog.current?.close()}>
        <X size={19} aria-hidden="true" /></button></header>
      <ResearchSources sources={sources} caseId={caseId} />
    </dialog>
  </>
}

export function HistoryToggle({ open, onClick, controls }: { open: boolean; onClick: () => void; controls: string }) {
  return <button className="chat-tool chat-history-toggle" type="button" aria-expanded={open} aria-controls={controls} onClick={onClick}>
    <Search size={16} aria-hidden="true" /> Conversation history <ChevronDown size={16} aria-hidden="true" />
  </button>
}

const componentLabels: Record<string, string> = { proof: 'Evidence', rights: 'Rights', remedy: 'Remedies', time: 'Limitation',
  forum: 'Jurisdiction', filing: 'Filing', agreement: 'Agreement', judgment: 'Precedent', draft: 'Drafting', arguments: 'Arguments',
  compare: 'Comparison', presentation: 'Requested format' }

export type AnswerComponent = { id: string; status: 'answered' | 'limited' }

export function Coverage({ items }: { items?: AnswerComponent[] }) {
  if (!items || items.length < 2) return null
  return <details className="chat-coverage"><summary>Question coverage</summary><ul>
    {items.map(item => <li key={item.id}>{componentLabels[item.id] ?? item.id} <span>{item.status === 'answered' ? 'Addressed' : 'Limited coverage'}</span></li>)}
  </ul></details>
}
