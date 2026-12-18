export type Stage =
  | 'input'
  | 'retrieved'
  | 'tool_args'
  | 'tool_result'
  | 'output'
  | 'run'

export type Verdict = 'allow' | 'redact' | 'block' | 'flag'

export type LayerName = 'pii' | 'safety' | 'injection' | 'validation' | 'policy'

export interface Entity {
  type: string
  start: number
  end: number
  score: number
  detector: string
}

export interface GuardResult {
  layer: string
  adapter: string
  adapter_version: string
  verdict: Verdict
  reasons: string[]
  scores: Record<string, number>
  entities: Entity[]
  latency_ms: number
  stage: Stage
}

export interface RetrieveStep {
  kind: 'retrieve'
  detail: {
    titles: string[]
  }
}

export interface ToolStep {
  kind: 'tool'
  detail: {
    call: {
      name: string
      args: Record<string, unknown>
    }
    result: string
  }
}

export interface AnswerStep {
  kind: 'answer'
  detail: Record<string, unknown>
}

export interface BlockedStep {
  kind: 'blocked'
  detail: {
    reasons: string[]
  }
}

export type Step = RetrieveStep | ToolStep | AnswerStep | BlockedStep

export interface ChatRequest {
  message: string
  subject_id?: number | null
}

export interface ChatOutput {
  run_id: string
  answer: string
  steps: Step[]
  tokens: number
  guards: GuardResult[]
  blocked: string[]
}

export interface AuditEvent {
  event_id: string
  run_id: string
  ts: string
  stage: Stage
  layer: string
  adapter: string
  adapter_version: string
  verdict: Verdict
  reasons: string[]
  latency_ms: number
  input_sha256: string
  input_chars: number
  subject_ref: string | null
  extra: Record<string, unknown>
}

export interface NotificationItem {
  id: number
  customer_id: number
  message: string
  status: string
  created_at: string
  approved_by: string | null
}

export interface ApproveResponse {
  sent: boolean
}

export interface HealthResponse {
  status: string
  profile: string
  demo: boolean
}

export interface DisclosureResponse {
  text: string
}

export type DebugLayerMap = Record<string, string[]>

export interface PolicyRequest {
  role: string
  tool: string
  dataset?: string | null
  purpose?: string | null
  data_class?: string | null
}

export interface DebugLayerRequest {
  adapter: string
  text: string
  stage?: Stage
  lang?: string | null
  extra?: PolicyRequest | Record<string, unknown>
}

export interface IngestScanChunk {
  index: number
  text: string
  result: GuardResult
}

export interface IngestScanResponse {
  status: 'accepted' | 'partial' | 'rejected'
  chunks: IngestScanChunk[]
}

export class ApiError extends Error {
  readonly status: number
  readonly detail: string

  constructor(status: number, detail: string) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

async function parseErrorDetail(res: Response): Promise<string> {
  const fallback = `Request failed (${res.status})`
  try {
    const data: unknown = await res.json()
    if (
      typeof data === 'object' &&
      data !== null &&
      'detail' in data &&
      typeof data.detail === 'string' &&
      data.detail.trim().length > 0
    ) {
      return data.detail
    }
    return fallback
  } catch {
    return fallback
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init)
  if (!res.ok) {
    throw new ApiError(res.status, await parseErrorDetail(res))
  }
  return (await res.json()) as T
}

export function getHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>('/api/health')
}

export function getDisclosure(): Promise<DisclosureResponse> {
  return requestJson<DisclosureResponse>('/api/disclosure')
}

export function postChat(body: ChatRequest): Promise<ChatOutput> {
  return requestJson<ChatOutput>('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export function getRunAudit(runId: string): Promise<AuditEvent[]> {
  return requestJson<AuditEvent[]>(`/api/runs/${encodeURIComponent(runId)}/audit`)
}

export function getNotifications(): Promise<NotificationItem[]> {
  return requestJson<NotificationItem[]>('/api/notifications')
}

export function approveNotification(
  id: number,
  role: string,
  user: string,
): Promise<ApproveResponse> {
  return requestJson<ApproveResponse>(`/api/notifications/${id}/approve`, {
    method: 'POST',
    headers: {
      'X-Role': role,
      'X-User': user,
    },
  })
}

export function getDebugLayers(): Promise<DebugLayerMap> {
  return requestJson<DebugLayerMap>('/api/debug/layers')
}

export function postDebugLayer(
  layer: string,
  body: DebugLayerRequest,
): Promise<GuardResult> {
  return requestJson<GuardResult>(`/api/debug/layers/${encodeURIComponent(layer)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export function postIngestScan(text: string, adapter: string): Promise<IngestScanResponse> {
  return requestJson<IngestScanResponse>('/api/debug/ingest-scan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, adapter }),
  })
}
