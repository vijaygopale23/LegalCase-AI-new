import { ApiError, request } from './api'
import type { Message } from './workbench/api'

export type Lane = { id: string; case_id: string; case_title: string; name: string; status: string; messages: boolean; evidence_requests: boolean;
  preview: string; unread: number; activity_at: string; scope_version: number }
export type Attachment = { id: string; name: string; type: string; size: number; case_record: boolean; document_id?: string }
export type ChatMessage = Message & { attachment?: Attachment }
export type ItemEvent = { status: string; note: string; document_id?: string; file_id?: string; at: string }
export type Checklist = { id: string; status: string; purpose: string; issue?: string; gap?: string; due?: string; created_at: string;
  items: { id: string; label: string; status: string; history: ItemEvent[] }[] }
export type History = { messages: ChatMessage[]; has_older: boolean }
export const lanePath = (lane: Lane) => `/cases/${lane.case_id}/threads/${lane.id}`
export const messaging = {
  lanes: (signal?: AbortSignal) => request<Lane[]>('/case-conversations', 'GET', undefined, signal),
  recent: (lane: Lane, signal?: AbortSignal, before?: string) => request<History>(lanePath(lane) + '/recent' + (before ? '?before=' + before : ''), 'GET', undefined, signal),
  checklists: (lane: Lane, signal?: AbortSignal) => request<Checklist[]>(lanePath(lane) + '/checklists', 'GET', undefined, signal),
  create: (lane: Lane, data: object) => request<Checklist>(lanePath(lane) + '/checklists', 'POST', data),
  item: (lane: Lane, checklist: string, item: string, data: object) => request<Checklist>(`${lanePath(lane)}/checklists/${checklist}/items/${item}`, 'POST', data),
  cancel: (lane: Lane, id: string) => request<Checklist>(`${lanePath(lane)}/checklists/${id}`, 'DELETE'),
  send: (lane: Lane, body: string, document_id: string | null, client_id: string) => request<Message>(`${lanePath(lane)}/messages`, 'POST', { body, document_id, client_id }),
  add: (lane: Lane, file: string, share: boolean) => request<{ document_id: string }>(`${lanePath(lane)}/files/${file}/case-evidence?share=${share}`, 'POST'),
  disconnect: (lane: Lane) => request<void>(lanePath(lane), 'DELETE'),
}

export function uploadAttachment(lane: Lane, file: File, clientId: string, caption: string, progress: (value: number) => void) {
  return new Promise<void>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api' + lanePath(lane) + '/files?' + new URLSearchParams({ client_id: clientId, name: file.name }))
    xhr.setRequestHeader('X-LegalCase-Request', '1')
    xhr.setRequestHeader('X-LegalCase-Caption', encodeURIComponent(caption))
    xhr.upload.onprogress = event => { if (event.lengthComputable) progress(event.loaded / event.total) }
    xhr.onerror = () => reject(new Error('The upload was interrupted. Retry to send the same attachment.'))
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) { resolve(); return }
      if (xhr.status === 401) window.dispatchEvent(new Event('legalcase:session-ended'))
      let detail = 'Could not send this attachment.'
      try { const parsed = JSON.parse(xhr.responseText); if (typeof parsed.detail === 'string') detail = parsed.detail } catch { /* Response is not JSON. */ }
      reject(new ApiError(xhr.status, detail))
    }
    xhr.send(file)
  })
}
