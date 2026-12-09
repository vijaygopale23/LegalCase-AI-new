import { request } from '../api'
import type { Source } from '../workbench/api'
import type { Review, Workspace } from './api'

export interface LegalSource {
  id: string; title: string; section: string; excerpt: string; link: string; version: string;
  publisher: string; jurisdiction: string; effective_on: string | null; retrieved_on: string | null;
  page: number | null; kind: string
}
export interface Target {
  id: string; basis: string; original: string; sources: Source[]; review: (Review & { references: Source[] }) | null
}
interface EvidenceLink { claim_id: string; statement: string; sources: Source[] }
export interface Claim {
  claim: { id: string; description: string; atom: { party: string; attribute: string }; sources: Source[] };
  character: string; status: string; explanation: string; action: string; issue_ids: string[];
  supports: EvidenceLink[]; conflicts: EvidenceLink[]; qualifying: EvidenceLink[]; professional: Target
}
export interface Comparison {
  id: string; title: string; kind: string; first: EvidenceLink; second: EvidenceLink;
  reason: string; significance: string; action: string; professional: Target
}
export interface Event {
  id: string; title: string; date: string; description: string; category: string; status: string;
  parties: string[]; sources: Source[]; professional: Target | null
}
export interface Gap {
  title: string; issue: string; reason: string; priority: string; action: string; target: string;
  claim_id: string | null; sources: Source[]; could_be_questioned: string
}
export interface Requirement {
  topic: string; heading: string; explanation: string; requirement: string; assessment: string; sources: LegalSource[];
  claims: string[]; missing: string[]; support: Source[]; conflict: Source[]
}
export interface Issue {
  id: string; question: string; character: string; assessment: string; claim_ids: string[]; missing: string[];
  supporting: Source[]; opposing: Source[]; requirements: Requirement[]
}
export interface Argument {
  issue_id: string; finding_id: string; proposition: string; party: string; character: string; assessment: string;
  supporting: Source[]; opposing: Source[]; qualifying: Source[]; limitations: string; alternative: string; investigation: string; missing: string[]
}
interface Precedent {
  title: string; citation: string; court: string; date: string; legal_issue: string; facts: string; principle: string;
  reasoning: string; decision: string; similarity: string; difference: string; relevance: string; limitations: string; sources: Source[]
}
export interface GraphNode {
  id: string; kind: string; label: string; description: string; status: string; sources: Source[]; href: string
}
interface GraphEdge { source: string; target: string; kind: string; explanation: string; sources: Source[] }
export interface Graph {
  root: string; branches: { id: string; label: string; children: string[] }[]; nodes: GraphNode[]; edges: GraphEdge[]
}
export interface Inquiry {
  title: string; shared: boolean; summary: string; revision: string; findings: Claim[]; comparisons: Comparison[];
  events: Event[]; gaps: Gap[]; issues: Issue[]; arguments: Argument[];
  procedure: { title: string; assessment: string; sources: LegalSource[] }[];
  strategies: { title: string; objective: string; weakness: string; step: string; issue_id: string; sources: Source[]; law: LegalSource[] }[];
  precedents: Precedent[]; judgment: Record<string, { key: string; label: string; value: string; status: string; source: Source; professional: Target }[]>;
  graph: Graph | null; prior_reviews: Review[]; changes: Workspace['changes']; stale_drafts: Workspace['stale_drafts'];
  coverage: string; notice: string
}

const path = (caseId: string) => '/cases/' + caseId + '/professional/investigation'
export const inquiry = {
  read: (caseId: string, signal?: AbortSignal, graph = false) => request<Inquiry>(path(caseId) + '?graph=' + String(graph), 'GET', undefined, signal),
  review: (caseId: string, id: string, body: object, graph = false) =>
    request<Inquiry>(path(caseId) + '/reviews/' + id + '?graph=' + String(graph), 'PUT', body),
}
