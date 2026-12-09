import { request } from '../api'
import type { Citation, Report } from '../phase2/api'

export interface Source {
  id: string; kind: 'document' | 'interview' | 'case' | 'legal'; title: string; quote: string
  document_id: string | null; passage_id: string | null; locator: string | null; url: string | null
}
export interface Statement {
  id: string; party: string; entity: string; event: string; attribute: string; value: string
  source: Source; status: string; note: string; correction: string
}
export interface Conflict {
  id: string; first: Statement; second: Statement; explanation: string; method: 'rules' | 'gemini'
  status: string; note: string
}
export interface GraphNode { id: string; kind: string; label: string; status: string; sources: Source[]; x: number; y: number }
export interface GraphEdge { id: string; source: string; target: string; kind: string; references: Source[] }
export interface WorkbenchView {
  mode: 'local' | 'local_and_gemini'; notice: string; summary: string; background: string; parties: string[]; documents: Source[]
  claims: Statement[]; conflicts: Conflict[]; legal: Citation[]
  events: { id: string; date: string; precision: string; description: string; party: string; status: string; source: Source }[]
  gaps: { key: string; title: string; status: string; suggestion: string; sources: Source[] }[]
  questions: { key: string; text: string; score: number }[]
  matrix: { claim: Statement; supporting: Source[]; conflicting: Source[]; missing: string[]; status: string }[]
  nodes: GraphNode[]; edges: GraphEdge[]
}
export interface ShareSelection {
  description: boolean; interview: boolean; document_ids: string[]; messages: boolean; evidence_requests: boolean
  summary?: boolean; evidence_analysis?: boolean; timeline?: boolean; resolution?: boolean; artifact_ids?: string[]; conversation_shared?: boolean
}
export interface Invitation {
  id: string; case_id: string; case_title: string; email: string; status: string
  expires_at: string; selection: ShareSelection; token?: string
  created_at?: string; category?: string; purpose?: string; introduction?: string; identity?: string; in_app?: boolean
  document_count?: number; artifact_count?: number; advocate_name?: string; unread?: number
}
export interface Thread { id: string; name: string; messages: boolean; evidence_requests: boolean }
export interface Message { id: string; sender_id: string; body: string; created_at: string; document_id?: string }
export interface ShareChoices {
  drafts: { id: string; title: string }[]
  conversation: { id: string; title: string; turns: { id: string; text: string }[] } | null
}
export interface Observation { id: string; body: string; status: string; correction: boolean; name: string; created_at: string }
export interface SharedContent {
  summary: string; facts: { question: string; answer: string }[]; conversation: string[]; limited: boolean; unread: number
  documents: { title: string; body: string }[]
  resolution: { next_action: string; coverage: string; preference: string; rights: { heading: string; meaning: string; sources: { id: string; title: string; link: string }[] }[] } | null
}
export interface EvidenceRequest { id: string; description: string; status: string; created_at: string; response: string; document_id: string | null }
export interface Draft {
  investigation_changed?: boolean
  studio?: boolean
  studio_review?: { revision: number; reviewer: string; at: string } | null
  id: string; case_id: string | null; title: string; kind: string; revision: number; approved: boolean; updated_at: string
}
export interface DraftDetail extends Draft {
  body: string
  history: { number: number; title: string; body: string; approved: boolean; created_at: string }[]
}
export interface AuditEntry { id: string; action: string; actor_id: string | null; subject_id: string; created_at: string }

const cases = (id: string) => '/cases/' + id
const thread = (id: string, invite: string) => cases(id) + '/threads/' + invite

export const work = {
  analysis: (id: string, signal?: AbortSignal) => request<WorkbenchView>(cases(id) + '/workbench', 'GET', undefined, signal),
  assist: (id: string) => request<WorkbenchView>(cases(id) + '/workbench/assist', 'POST'),
  review: (id: string, item: string, state: string, note: string, correction: string) =>
    request<WorkbenchView>(cases(id) + '/workbench/reviews/' + item, 'PUT', { state, note, correction }),
  note: (id: string, signal?: AbortSignal) => request<{ body: string }>(cases(id) + '/private-note', 'GET', undefined, signal),
  writeNote: (id: string, body: string) => request<{ body: string }>(cases(id) + '/private-note', 'PUT', { body }),
  research: (query: string, explain: boolean) => request<Report>('/research', 'POST', { query, explain }),
  invitations: (id: string, signal?: AbortSignal) => request<Invitation[]>(cases(id) + '/sharing', 'GET', undefined, signal),
  invite: (id: string, data: ShareSelection & { email: string; hours: number; consent?: boolean; purpose?: string; introduction?: string
    share_identity?: boolean; conversation_id?: string; exchange_ids?: string[] }) =>
    request<Invitation>(cases(id) + '/sharing', 'POST', data),
  connections: (signal?: AbortSignal) => request<Invitation[]>('/connections', 'GET', undefined, signal),
  choices: (id: string, signal?: AbortSignal) => request<ShareChoices>(cases(id) + '/sharing/choices', 'GET', undefined, signal),
  documentGrant: (id: string, invitation: string, document_ids: string[]) =>
    request<{ document_ids: string[] }>(cases(id) + '/sharing/' + invitation + '/documents', 'PUT', { document_ids }),
  permissions: (id: string, invitation: string, flags: Record<string, boolean>) =>
    request<Partial<ShareSelection>>(cases(id) + '/sharing/' + invitation + '/permissions', 'PUT', flags),
  inbox: (signal?: AbortSignal) => request<Invitation[]>('/sharing/inbox', 'GET', undefined, signal),
  decision: (token: string, decision: 'accept' | 'decline') => request<Invitation>('/sharing/decision', 'POST', { token, decision }),
  inboxDecision: (id: string, decision: 'accept' | 'decline') => request<{ id: string; status: string }>('/sharing/inbox/' + id + '/decision', 'POST', { decision }),
  revoke: (id: string, invite: string) => request<void>(cases(id) + '/sharing/' + invite, 'DELETE'),
  threads: (id: string, signal?: AbortSignal) => request<Thread[]>(cases(id) + '/threads', 'GET', undefined, signal),
  messages: (id: string, invite: string, signal?: AbortSignal) =>
    request<Message[]>(thread(id, invite) + '/messages', 'GET', undefined, signal),
  send: (id: string, invite: string, body: string, document_id: string | null = null) => request<Message>(thread(id, invite) + '/messages', 'POST', { body, document_id }),
  shared: (id: string, invite: string, signal?: AbortSignal) => request<SharedContent>(thread(id, invite) + '/shared', 'GET', undefined, signal),
  read: (id: string, invite: string, messageId?: string) => request<{ unread: number }>(thread(id, invite) + '/read' + (messageId ? '?through=' + messageId : ''), 'PUT'),
  observations: (id: string, invite: string, signal?: AbortSignal) => request<Observation[]>(thread(id, invite) + '/observations', 'GET', undefined, signal),
  observe: (id: string, invite: string, body: string, correction: boolean) => request<Observation>(thread(id, invite) + '/observations', 'POST', { body, correction }),
  correction: (id: string, invite: string, item: string, decision: 'accept' | 'decline') => request<Observation>(thread(id, invite) + '/observations/' + item, 'PUT', { decision }),
  requests: (id: string, invite: string, signal?: AbortSignal) =>
    request<EvidenceRequest[]>(thread(id, invite) + '/requests', 'GET', undefined, signal),
  ask: (id: string, invite: string, body: string) => request<EvidenceRequest>(thread(id, invite) + '/requests', 'POST', { body }),
  respond: (id: string, invite: string, item: string, body: string, document_id: string | null) =>
    request<EvidenceRequest>(thread(id, invite) + '/requests/' + item + '/response', 'POST', { body, document_id }),
  drafts: (signal?: AbortSignal, caseId?: string) =>
    request<Draft[]>(caseId ? '/drafts?case_id=' + caseId : '/drafts', 'GET', undefined, signal),
  draft: (id: string, signal?: AbortSignal) => request<DraftDetail>('/drafts/' + id, 'GET', undefined, signal),
  generate: (case_id: string, kind: string) => request<DraftDetail>('/drafts', 'POST', { case_id, kind }),
  saveDraft: (id: string, revision: number, title: string, body: string) =>
    request<DraftDetail>('/drafts/' + id, 'PUT', { revision, title, body }),
  approve: (id: string, revision: number) => request<DraftDetail>('/drafts/' + id + '/approve', 'POST', { revision, reviewed: true }),
  exportUrl: (id: string, format: 'pdf' | 'docx') => '/api/drafts/' + id + '/export/' + format,
  audit: (signal?: AbortSignal) => request<AuditEntry[]>('/admin/audit', 'GET', undefined, signal),
}
