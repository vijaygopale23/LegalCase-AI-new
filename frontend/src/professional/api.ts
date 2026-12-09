import { request } from '../api'
import type { CaseRecord } from '../api'
import type { Draft, Invitation, Source } from '../workbench/api'

export type Extracted = { key: string; group: string; label: string; value: string; status: string; source: Source }
export type Review = { state: string; rationale: string; correction: string; reviewer: string; reviewed_at: string; reconsider: boolean; original: string; source: Source }
export type Finding = Extracted & { basis: string; review?: Review }
export type ProfessionalFile = { id: string; name: string; kind: string; category: string; extraction: string; origin: string
  created_at: string; summary: string; limitation: string; findings: Extracted[]; missing: string[]; warnings: string[] }
export type Comparison = { title: string; status: string; explanation: string; sources: Source[] }
export type Workspace = { title: string; category: string; subtype: string; stage: string; procedural_position: string; client: string
  objective: string; location: string; summary: string; reported_account: string; shared: boolean; files: ProfessionalFile[]; findings: Finding[]; comparisons: Comparison[]
  priorities: string[]; legal: { id: string; title: string; section: string; link: string; excerpt: string }[]
  previous_reviews: Review[]; stale_drafts: { id: string; title: string }[]
  changes: { at: string; changes: { group: string; action: string; title: string; before: string; after: string; sources: Source[] }[] }[] }
type CaseEntry = { id: string; title: string; category: string; subtype: string; client: string; stage: string; shared: boolean; updated_at: string
  issue: string; needs_review: boolean; review_count: number; discrepancy_count: number | null; financial: string[];
  affected_drafts: { id: string; title: string }[]; archived: boolean }
export type Index = { cases: CaseEntry[]; requests: Invitation[]; pending_count: number; drafts: Draft[]
  evidence: { id: string; name: string; case_id: string; case_title: string; at: string }[] }
const path = (id: string) => '/cases/' + id + '/professional'
export const professional = {
  index: (signal?: AbortSignal) => request<Index>('/advocate/workspace', 'GET', undefined, signal),
  read: (id: string, signal?: AbortSignal) => request<Workspace>(path(id), 'GET', undefined, signal),
  create: (data: object) => request<CaseRecord>('/advocate/cases', 'POST', data),
  preview: (data: object) => request<{ title: string; category: string; subtype: string }>('/advocate/cases/preview', 'POST', data),
  identify: (id: string) => request<Workspace>(path(id) + '/identify', 'POST'),
  details: (id: string, data: object) => request<Workspace>(path(id) + '/details', 'PUT', data),
  review: (id: string, key: string, data: object) => request<Workspace>(path(id) + '/reviews/' + key, 'PUT', data),
}
