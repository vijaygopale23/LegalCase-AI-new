import { ApiError, request } from '../api'
import type { Turn } from '../phase2/api'
import type { Source } from '../workbench/api'

export const acceptedDocuments = '.pdf,.docx,.txt,.png,.jpg,.jpeg'
export function validDocument(file: File) {
  return file.size > 0 && file.size <= 30 * 1024 * 1024 && /\.(?:pdf|docx|txt|png|jpe?g)$/i.test(file.name)
}

export interface ChecklistItem {
  key: string
  title: string
  reason: string
  priority: 'important' | 'recommended' | 'optional'
  status: 'available' | 'missing' | 'partial' | 'needs_review'
  sources: Source[]
  instruction: string
}

export interface Clarification {
  key: string
  text: string
  why: string
  control: 'choice' | 'date' | 'amount' | 'text'
  options: string[]
}

export interface Preparation {
  question: Clarification | null
  answers: Turn[]
  skipped: string[]
  checklist: ChecklistItem[]
  complete: number
  total: number
  urgent: boolean
}

export interface AnalyzedFile {
  id: string
  name: string
  mime_type: string
  extraction: string
  warnings: string[]
  reading: {
    kind: string
    category: string
    summary: string
    supports: string
    limits: string
    follow_up: string
    findings: { key: string; label: string; value: string; source: Source }[]
    missing: string[]
    source: Source | null
    matches: string[]
  }
  revision: string
  review: 'unreviewed' | 'reviewed' | 'needs_review' | 'changed'
  review_note: string
}

export interface Library {
  documents: AnalyzedFile[]
  checklist: ChecklistItem[]
  findings: {
    label: string
    detail: string
    state: 'consistent' | 'potential_conflict' | 'uncertain' | 'context' | 'missing'
    sources: Source[]
  }[]
}

const preparation = (id: string) => '/cases/' + id + '/preparation'
const documents = (id: string, file = '') => '/cases/' + id + '/documents' + (file ? '/' + file : '')

export const preparationApi = {
  load: (id: string, signal?: AbortSignal) => request<Preparation>(preparation(id) + '/workspace', 'GET', undefined, signal),
  answer: (id: string, key: string, action: 'answer' | 'skip' | 'correct', answer = '', previous?: string) =>
    request<Preparation>(preparation(id) + '/answers/' + encodeURIComponent(key), 'PUT', { action, answer, previous }),
  restore: (id: string) => request<Preparation>(preparation(id) + '/skips', 'DELETE'),
  documents: (id: string, signal?: AbortSignal) => request<Library>('/cases/' + id + '/document-intelligence', 'GET', undefined, signal),
  retryExtraction: (id: string, file: string) => request(documents(id, file) + '/extract', 'POST'),
  review: (id: string, item: AnalyzedFile, state: AnalyzedFile['review'], note: string) =>
    request<AnalyzedFile>(documents(id, item.id) + '/reading-review', 'PUT', { revision: item.revision, state, note }),
  upload(id: string, file: File, progress: (sent: number) => void) {
    return new Promise<void>((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', '/api' + documents(id) + '?' + new URLSearchParams({ name: file.name }))
      xhr.setRequestHeader('X-LegalCase-Request', '1')
      xhr.setRequestHeader('Content-Type', file.type || 'application/octet-stream')
      xhr.responseType = 'json'
      xhr.upload.onprogress = (event) => { if (event.lengthComputable) progress(event.loaded / event.total) }
      xhr.upload.onload = () => progress(1)
      xhr.onerror = () => reject(new Error('The service could not be reached. Retry this file.'))
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve()
          return
        }
        if (xhr.status === 401) window.dispatchEvent(new Event('legalcase:session-ended'))
        const detail: unknown = xhr.response?.detail
        reject(new ApiError(xhr.status, typeof detail === 'string' ? detail : 'The upload could not be saved. Check the file and try again.'))
      }
      xhr.send(file)
    })
  },
}
