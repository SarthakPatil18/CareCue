export type AssignedPatient = {
  id: string
  name: string
  description: string
}

export type AssignedCaregiver = {
  id: string
  name: string
  shift_label: string
}

export type Caregiver = {
  id: string
  name: string
  shift_label: string
  languages: string[]
  assigned_patients: AssignedPatient[]
}

export type CareRecipient = {
  id: string
  name: string
  description: string
  assigned_caregivers: AssignedCaregiver[]
}

export type Observation = {
  id: string
  category: string
  record_state: string
  source_wording: string
  extracted_wording: string
  quantity_text: string | null
  item_text: string | null
  canonical_item: string | null
  detail_status: string
  attributes: Record<string, unknown>
  position: number
}

export type Category = {
  category: string
  label: string
  state: string
  summary: string
  observations: Observation[]
}

export type Unclassified = {
  id: string
  position: number
  source_wording: string
  reason: string
}

export type Ambiguity = {
  id: string
  kind: string
  category: string | null
  description: string
  status: string
  observation_ids: string[]
}

export type Clarification = {
  id: string
  kind: string
  category: string | null
  prompt: string
  speak_text: string
  status: string
  response_text: string | null
}

export type Handover = {
  id: string
  care_recipient_id: string
  caregiver_id: string
  care_recipient_name: string
  caregiver_name: string
  status: string
  original_transcript: string
  revision: number
  created_at: string
  updated_at: string
  confirmed_at: string | null
  observations: Observation[]
  categories: Category[]
  unclassified: Unclassified[]
  ambiguities: Ambiguity[]
  clarifications: Clarification[]
  pending_clarification: Clarification | null
  speak_text: string
}

export type Summary = {
  handover_id: string
  revision: number
  status: string
  summary_text: string
  speak_text: string
  categories: Category[]
  unclassified: Unclassified[]
  unresolved_ambiguities: Ambiguity[]
  can_confirm: boolean
  confirm_blockers: string[]
}

export type QuestionAnswer = {
  answer_text: string
  speak_text: string
  handover_id: string
  care_recipient_id: string
  observation_ids: string[]
  information_status: string
  category: string | null
}

export type CorrectionCandidate = {
  id: string
  category: string
  source_wording: string
  quantity_text: string | null
}

type ErrorPayload = {
  error?: {
    code?: string
    message?: string
    speak_text?: string
    details?: Record<string, unknown>
  }
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly speakText: string
  readonly details: Record<string, unknown>

  constructor(
    status: number,
    code: string,
    message: string,
    speakText: string,
    details: Record<string, unknown> = {},
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.speakText = speakText
    this.details = details
  }
}

export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error
  return new ApiError(
    0,
    'network',
    'The service could not be reached.',
    'SaathNote could not reach the service. Try again.',
  )
}

const TIMEOUT_MS = 15000

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      ...init,
      headers: {
        Accept: 'application/json',
        ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
        ...init?.headers,
      },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    })
  } catch (error) {
    const name = error instanceof DOMException ? error.name : ''
    if (name === 'TimeoutError' || name === 'AbortError') {
      throw new ApiError(
        0,
        'timeout',
        'The request timed out.',
        'The service took too long to answer. Try again.',
      )
    }
    throw new ApiError(
      0,
      'network',
      'The service could not be reached.',
      'SaathNote could not reach the service. Try again.',
    )
  }

  const text = await response.text()
  let body: unknown = null
  if (text) {
    try {
      body = JSON.parse(text) as unknown
    } catch {
      throw new ApiError(
        response.status,
        'invalid_response',
        'The service returned an unreadable response.',
        'SaathNote got an unreadable response.',
      )
    }
  }

  if (!response.ok) {
    const payload = body as ErrorPayload | null
    const errorBody = payload?.error
    throw new ApiError(
      response.status,
      errorBody?.code ?? 'http_error',
      errorBody?.message ?? 'The request could not be completed.',
      errorBody?.speak_text ?? 'Something went wrong. Please try again.',
      errorBody?.details ?? {},
    )
  }

  return body as T
}

export function listCaregivers() {
  return request<{ caregivers: Caregiver[]; speak_text: string }>('/api/v1/caregivers')
}

export function listRecipients() {
  return request<{ care_recipients: CareRecipient[]; speak_text: string }>('/api/v1/care-recipients')
}

export function createDraft(input: {
  caregiver_id: string
  care_recipient_id: string
  transcript: string
}) {
  return request<Handover>('/api/v1/handovers/drafts', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function getHandover(id: string) {
  return request<Handover>(`/api/v1/handovers/${id}`)
}

export function appendUtterance(
  id: string,
  input: { transcript: string; expected_revision: number },
) {
  return request<{ duplicate: boolean; handover: Handover; speak_text: string }>(
    `/api/v1/handovers/${id}/utterances`,
    { method: 'POST', body: JSON.stringify(input) },
  )
}

export function discardDraft(id: string) {
  return request<null>(`/api/v1/handovers/${id}`, { method: 'DELETE' })
}

export function getSummary(id: string) {
  return request<Summary>(`/api/v1/handovers/${id}/summary`)
}

export function sendCorrection(
  id: string,
  input: { transcript: string; expected_revision: number; observation_id?: string },
) {
  return request<{ applied: boolean; handover: Handover; speak_text: string }>(
    `/api/v1/handovers/${id}/corrections`,
    { method: 'POST', body: JSON.stringify(input) },
  )
}

export function sendClarification(
  id: string,
  input: { response: string; expected_revision: number; clarification_id?: string },
) {
  return request<Handover>(`/api/v1/handovers/${id}/clarifications`, {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function confirmHandover(id: string, input: { revision: number; confirm: true }) {
  return request<Handover>(`/api/v1/handovers/${id}/confirm`, {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function getLatest(recipientId: string) {
  return request<Handover>(`/api/v1/care-recipients/${recipientId}/handovers/latest`)
}

export function askQuestion(recipientId: string, question: string) {
  return request<QuestionAnswer>(`/api/v1/care-recipients/${recipientId}/questions`, {
    method: 'POST',
    body: JSON.stringify({ question }),
  })
}

export function correctionCandidates(details: Record<string, unknown>): CorrectionCandidate[] {
  const raw = details.candidates
  if (!Array.isArray(raw)) return []
  return raw.flatMap((item) => {
    if (!item || typeof item !== 'object') return []
    const row = item as Record<string, unknown>
    if (typeof row.id !== 'string' || typeof row.source_wording !== 'string') return []
    return [
      {
        id: row.id,
        category: typeof row.category === 'string' ? row.category : 'other',
        source_wording: row.source_wording,
        quantity_text: typeof row.quantity_text === 'string' ? row.quantity_text : null,
      },
    ]
  })
}
