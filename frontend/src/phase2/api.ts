import { request } from '../api'

export type EvidenceKind = 'agreement' | 'payment' | 'statement' | 'communication' | 'handover' | 'deductions' | 'other'
export type EvidenceStatus = 'available' | 'missing' | 'disputed' | 'unreviewed'

export const evidenceKinds: Record<EvidenceKind, string> = {
  agreement: 'Rental agreement', payment: 'Payment record', statement: 'Citizen statement',
  communication: 'Correspondence', handover: 'Key handover or property condition',
  deductions: 'Deductions or invoices', other: 'Other document',
}

export interface DocumentSummary {
  id: string
  original_name: string
  mime_type: string
  byte_size: number
  created_at: string
  evidence_kind: EvidenceKind
  status: string
  warnings: string[]
}

export interface Passage {
  id: string
  kind: string
  position: number
  method: 'native' | 'ocr'
  text: string
}

export interface DocumentDetail extends DocumentSummary {
  passages: Passage[]
  can_use_gemini: boolean
}

export interface DecoderResult {
  mode: 'local' | 'gemini'
  notice: string
  summary: string
  cached: boolean
  findings: {
    kind: 'clause' | 'date' | 'amount' | 'obligation' | 'issue'
    reference_id: string
    quote: string
    explanation: string
  }[]
}

export interface Question { key: string; text: string }
export interface Turn extends Question { answer: string; answer_id: string }
export interface Fact {
  kind: 'party' | 'location' | 'date' | 'amount' | 'claim' | 'legal_issue' | 'event'
  value: string
  source_id: string
  quote: string
  review_status: 'reported' | 'alleged'
}
export interface EvidenceItem {
  key: string
  title: string
  detail: string
  status: EvidenceStatus
  references: { id: string; label: string; source_type: 'document' | 'interview' }[]
  note: string
  reviewed: boolean
}
export interface Citation {
  passage_id: string
  act: string
  section: string
  page: number
  jurisdiction: string
  version: string
  source_url: string
  pdf_url: string
  quote: string
}
export interface Point { title: string; text: string; citations: Citation[] }
export interface Report {
  status: 'ready' | 'support_only' | 'insufficient'
  message: string
  mode: 'hybrid' | 'hybrid_numpy' | 'keyword' | 'unavailable'
  model: string | null
  explanation: Point[]
  roadmap: Point[]
  sources: Citation[]
  cached: boolean
}
export interface Workspace {
  case_id: string
  description: string
  scope: 'maharashtra_rental' | 'clarify' | 'unsupported' | 'urgent'
  guidance: string
  interview: Turn[]
  next_question: Question | null
  missing_information: Question[]
  facts: Fact[]
  evidence: EvidenceItem[]
  roadmap: Point[]
  report: Report | null
  report_stale: boolean
}

function documentPath(caseId: string, id?: string) {
  return '/cases/' + caseId + '/documents' + (id ? '/' + id : '')
}

function intelligencePath(caseId: string) {
  return '/cases/' + caseId + '/intelligence'
}

export const phase2 = {
  documents: (caseId: string, signal?: AbortSignal) => request<DocumentSummary[]>(documentPath(caseId), 'GET', undefined, signal),
  document: (caseId: string, id: string, signal?: AbortSignal) => request<DocumentDetail>(documentPath(caseId, id), 'GET', undefined, signal),
  upload: (caseId: string, file: File, kind: EvidenceKind) =>
    request<DocumentSummary>(documentPath(caseId) + '?' + new URLSearchParams({ name: file.name, kind }), 'POST', file),
  downloadUrl: (caseId: string, id: string) => '/api' + documentPath(caseId, id) + '/download',
  deleteDocument: (caseId: string, id: string) => request<void>(documentPath(caseId, id), 'DELETE'),
  retryExtraction: (caseId: string, id: string) => request<DocumentSummary>(documentPath(caseId, id) + '/extract', 'POST'),
  decode: (caseId: string, id: string, useGemini = false) =>
    request<DecoderResult>(documentPath(caseId, id) + '/decode', 'POST', { use_gemini: useGemini }),
  start: (description: string, requestId: string) =>
    request<Workspace>('/assistant/cases', 'POST', { description, request_id: requestId }),
  workspace: (caseId: string, signal?: AbortSignal) => request<Workspace>(intelligencePath(caseId), 'GET', undefined, signal),
  answer: (caseId: string, key: string, answer: string) =>
    request<Workspace>(intelligencePath(caseId) + '/answers', 'POST', { question_key: key, answer }),
  review: (caseId: string, key: string, status: EvidenceStatus, note: string) =>
    request<Workspace>(intelligencePath(caseId) + '/evidence/' + key, 'PUT', { status, note }),
  analyze: (caseId: string, consent: boolean) =>
    request<Report>(intelligencePath(caseId) + '/analyze', 'POST', { fictional_for_gemini: consent }),
}
