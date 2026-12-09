import { request } from '../api'
import type { AnswerComponent } from '../conversation-ui'
import type { Draft } from '../workbench/api'

export interface Reference {
  id: string; title: string; section: string; link: string; excerpt: string; version: string;
  context?: string; publisher?: string; jurisdiction?: string; retrieved_on?: string; verification?: string; provision?: string
  document_id?: string | null; passage_id?: string | null
}

export interface ResearchSection { id: string; heading: string; text: string; sources: string[] }
export interface Judgment {
  title: string; citation: string; court: string; date: string; legal_issue: string; facts: string; principle: string;
  reasoning: string; decision: string; similarity: string; difference: string; relevance: string; limitations: string;
  sources: { id: string }[]
  details?: { group: string; label: string; text: string; source_id: string }[]
}
export interface Answer {
  sections: ResearchSection[]; sources: Reference[]; judgments: Judgment[]; method: string; limitations: string
  components?: AnswerComponent[]; handoff?: string
}
export type Mode = 'general' | 'case' | 'judgment'
export interface Turn {
  id: string; request_id: string; question: string; mode: Mode; case_id: string | null; response: Answer; created_at: string
}
export interface Conversation { id: string; title: string; updated_at: string }
export interface SavedFinding {
  id: string; question: string; heading: string; text: string; comments: string; sources: Reference[];
  issue_id: string; issue: string; research_date: string; reconsider: boolean; case_changed: boolean;
  reviews: { state: string; reasoning: string; reviewer: string; at: string }[]
}
const root = '/advocate/research'
const conversation = (id: string) => root + '/conversations/' + id
const findings = (id: string) => root + '/cases/' + id + '/findings'
export const research = {
  list: (query: string, signal?: AbortSignal) => request<Conversation[]>(root + '/conversations?' + new URLSearchParams({ q: query }), 'GET', undefined, signal),
  create: () => request<Conversation>(root + '/conversations', 'POST', {}),
  detail: (id: string, signal?: AbortSignal) => request<Conversation & { turns: Turn[] }>(conversation(id), 'GET', undefined, signal),
  rename: (id: string, title: string) => request<Conversation>(conversation(id), 'PATCH', { title }),
  remove: (id: string) => request<void>(conversation(id), 'DELETE'),
  send: (id: string, body: { request_id: string; question: string; mode: Mode; case_id: string | null }, signal?: AbortSignal) =>
    request<Turn>(conversation(id) + '/turns', 'POST', body, signal),
  findings: (id: string, signal?: AbortSignal) => request<SavedFinding[]>(findings(id), 'GET', undefined, signal),
  save: (id: string, body: object) => request<SavedFinding>(findings(id), 'POST', body),
  review: (id: string, findingId: string, body: object) => request<SavedFinding>(findings(id) + '/' + findingId + '/review', 'PUT', body),
  memo: (body: object) => request<{ id: string }>(root + '/memorandum', 'POST', body),
}

export interface Choice { key: string; name: string; purpose: string; category: string; classification: string; authority: string }
export interface StudioTemplate extends Choice {
  classification: string; jurisdiction: string; authority: string; formatting: string; review: string;
  version: number; official_topic: string; field_labels: Record<string, string>; sources: Reference[]
  optional_sections?: string[]
  research: { basis: string; verified_on: string; signature: string; format_review: string;
    format_sources: { title: string; url: string; version: string }[] }
}
export interface AvailableDocument { id: string; name: string; type?: string; status?: string; date?: string; relevance?: string }
export type Preparation = {
  template: StudioTemplate | null; fields: Record<string, string>;
  recommendations: { key: string; reason: string }[]; documents: AvailableDocument[]
  field_states: Record<string, string>; suggested_title: string; mentioned: string[]; handoff_sources: Reference[];
  assessment?: { calculation: string; forum: string; limitation: string; cause: string; sources: Reference[] }
}
export interface StudioDocument extends Draft {
  body: string; template: StudioTemplate; validation: { item: string; status: string }[];
  stale_sections: { id: string; heading: string; before: string; after: string }[];
  stale_research: boolean; template_changed: boolean; source_basis_changed: boolean; manual_sections: string[];
  available_documents: AvailableDocument[];
  review?: { revision: number; reviewer: string; at: string };
  details: {
    fields: Record<string, string>; memo: boolean; sources: Reference[];
    sections: { id: string; heading: string; text: string }[];
    annexures: { id: string; label: string; name: string; reference: string; passage_id: string | null }[];
  }
}
const studioPath = '/advocate/studio'
const draftPath = (id: string) => studioPath + '/drafts/' + id
export const studio = {
  templates: (signal: AbortSignal) => request<Choice[]>(studioPath + '/templates', 'GET', undefined, signal),
  prepare: (body: object) => request<Preparation>(studioPath + '/prepare', 'POST', body),
  create: (body: object) => request<StudioDocument>(studioPath + '/drafts', 'POST', body),
  detail: (id: string, signal?: AbortSignal) => request<StudioDocument>(draftPath(id), 'GET', undefined, signal),
  save: (id: string, body: object) => request<StudioDocument>(draftPath(id), 'PUT', body),
  regenerate: (id: string, body: object) => request<StudioDocument>(draftPath(id) + '/regenerate', 'POST', body),
  link: (id: string, body: object) => request<StudioDocument>(draftPath(id) + '/link', 'POST', body),
}
