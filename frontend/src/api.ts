export type PortalRole = 'citizen' | 'advocate'
export type Role = PortalRole | 'admin'
export type Verification = 'pending' | 'verified' | 'rejected'

export interface Account {
  id: string
  name: string
  email: string
  role: Role
  verification_status: Verification | null
  verification_reason?: string | null
}

export interface Credentials {
  email: string
  password: string
}

export type Registration = Credentials & {
  name: string
  enrolment_number?: string
  bar_council?: string
}

export type CaseStatus = 'open' | 'in_progress' | 'closed'

export interface CaseFields {
  title: string
  category: string
  description: string
  status: CaseStatus
}

export interface CaseRecord extends CaseFields {
  id: string
  created_at: string
  updated_at: string
  can_edit: boolean
}

export interface AdvocateReview {
  id: string
  name: string
  email: string
  enrolment_number: string
  bar_council: string
  verification_status: Verification
  verified_at: string | null
  verification_reason?: string | null
  academic_fixture: boolean
  professional_review: string
  practice_details: { jurisdiction?: string; practice_areas?: string[]; qualifications?: string[] }
  has_verification_material: boolean
}

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

type ValidationIssue = { loc: (string | number)[]; msg: string }
type ErrorResponse = { detail?: string | ValidationIssue[] }

function errorMessage(detail: ErrorResponse['detail'], status: number) {
  if (status >= 500) return 'Could not reach the service. Try again in a moment.'
  if (typeof detail === 'string') return detail
  const issue = detail?.[0]
  if (!issue) return 'The request could not be completed.'
  const field = String(issue.loc.at(-1) ?? 'input').replaceAll('_', ' ')
  return field.charAt(0).toUpperCase() + field.slice(1) + ' — ' + issue.msg
}

export async function request<T>(path: string, method = 'GET', body?: object, signal?: AbortSignal): Promise<T> {
  const headers = new Headers({ Accept: 'application/json' })
  if (method !== 'GET') headers.set('X-LegalCase-Request', '1')
  const isFile = body instanceof Blob
  if (body) headers.set('Content-Type', isFile ? body.type || 'application/octet-stream' : 'application/json')
  const response = await fetch('/api' + path, {
    method, headers, credentials: 'same-origin', signal,
    body: isFile ? body : body ? JSON.stringify(body) : undefined,
  })
  if (!response.ok) {
    const payload: ErrorResponse = await response.json().catch(() => ({}))
    if (response.status === 401 && !path.startsWith('/auth/login/')) {
      window.dispatchEvent(new Event('legalcase:session-ended'))
    }
    throw new ApiError(response.status, errorMessage(payload.detail, response.status))
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const api = {
  me: (signal?: AbortSignal) => request<Account>('/auth/me', 'GET', undefined, signal),
  login: (role: Role, data: Credentials) => request<Account>('/auth/login/' + role, 'POST', data),
  logout: () => request<void>('/auth/logout', 'POST'),
  register: (role: PortalRole, data: Registration) => request<Account>('/auth/register/' + role, 'POST', data),
  cases: (signal?: AbortSignal) => request<CaseRecord[]>('/cases', 'GET', undefined, signal),
  case: (id: string, signal?: AbortSignal) => request<CaseRecord>('/cases/' + id, 'GET', undefined, signal),
  createCase: (data: CaseFields) => request<CaseRecord>('/cases', 'POST', data),
  updateCase: (id: string, data: Partial<CaseFields>) => request<CaseRecord>('/cases/' + id, 'PATCH', data),
  deleteCase: (id: string) => request<void>('/cases/' + id, 'DELETE'),
  advocates: (signal?: AbortSignal) => request<AdvocateReview[]>('/admin/advocates', 'GET', undefined, signal),
  rejectAdvocate: (id: string, reason: string) => request<AdvocateReview>('/admin/advocates/' + id + '/reject', 'POST', { reason }),
  verifyAdvocate: (id: string) => request<AdvocateReview>('/admin/advocates/' + id + '/verify', 'POST'),
  reviewAdvocate: (id: string, action: 'corrections_requested' | 'suspended', reason: string) =>
    request<AdvocateReview>('/admin/advocates/' + id + '/review', 'POST', { action, reason }),
}

export function readableError(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Could not reach the service. Try again in a moment.'
}
