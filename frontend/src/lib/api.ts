// Thin typed client over the FastAPI backend. Every call goes through one place so
// the bearer token and error handling stay consistent.

export const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) || '/api/v1'
const TOKEN_KEY = 'sentinel.token'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}
export function setToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

type Options = { method?: string; body?: unknown; form?: FormData; signal?: AbortSignal }

export async function request<T>(path: string, opts: Options = {}): Promise<T> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  let body: BodyInit | undefined
  if (opts.form) body = opts.form
  else if (opts.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(opts.body)
  }
  const res = await fetch(`${API_BASE}${path}`, {
    method: opts.method || (body ? 'POST' : 'GET'),
    headers,
    body,
    signal: opts.signal,
  })
  if (res.status === 401) {
    setToken(null)
    window.dispatchEvent(new Event('sentinel:unauthorized'))
  }
  if (!res.ok) {
    let detail = res.statusText
    try {
      const data = await res.json()
      detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail ?? data)
    } catch {
      /* non-JSON error body: nginx and other proxies answer with HTML */
      if (res.status === 413) {
        detail = 'The server refused the upload as too large (413). Raise client_max_body_size in the web server and MAX_UPLOAD_MB on the backend.'
      }
    }
    throw new ApiError(res.status, detail)
  }
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

export type User = {
  id: string
  name: string
  email: string
  role: string
  avatar_url: string | null
  created_at: string
}
export type AdminUser = {
  id: string
  name: string
  email: string
  role: string
  joined_at: string
  last_active_at: string | null
  suspended: boolean
  suspended_at: string | null
  is_self: boolean
  counts: { projects: number; scans: number; findings: number }
  last_action: string | null
  last_action_at: string | null
  events: number
}
export type AuditEvent = {
  id: string
  at: string
  action: string
  actor_email: string | null
  actor_role: string | null
  target_type: string | null
  target_id: string | null
  detail: Record<string, unknown>
  ip: string | null
  user_agent: string | null
}
export type AdminUsersOut = {
  users: AdminUser[]
  total: number
  you: { id: string; role: string }
  owner_count: number
  counts: { users: number; admins: number; suspended: number }
}
export type AuditOut = { events: AuditEvent[]; total: number; days: number; by_action: Array<{ action: string; count: number }> }
export type AssistantOut = { answer: string; source: string; lang: string; provider: string | null; model: string | null; note: string | null }
export type AssistantConversation = { id: string; assistant_type: 'system' | 'security_analyst'; title: string; created_at: string; updated_at: string }
export type AssistantMessage = { id: string; role: 'user' | 'assistant'; content: string; provider?: string | null; model?: string | null; created_at?: string }
export type Member = {
  id: string
  name: string
  email: string
  role: string
  joined_at: string
  last_active_at: string | null
  projects_count: number
  scans_count: number
  is_self: boolean
  has_avatar: boolean
}
export type MembersOut = {
  members: Member[]
  total: number
  you: { id: string; role: string }
  can_manage: boolean
  owner_count: number
}
export type ProjectSource = { id: string; source_type: string; source_ref: string; branch: string | null }
export type Project = {
  skipped_secret_files?: string[] | null
  id: string
  name: string
  description: string | null
  created_at: string
  sources: ProjectSource[]
}
export type ToolExecution = {
  tool_name: string
  status: string
  reason: string | null
  findings_count: number
  error_message: string | null
  started_at: string | null
  finished_at: string | null
}
export type Scan = {
  id: string
  project_id: string
  scan_type: string
  status: string
  current_step: string
  progress: number
  selected_tools: string[]
  error_message: string | null
  created_at: string
  started_at: string | null
  completed_at: string | null
  tool_executions: ToolExecution[]
  findings_count: number
  report_id: string | null
}
export type Finding = {
  id: string
  scan_id: string
  project_id: string
  title: string
  severity: string
  status: string
  source_tool: string
  category: string
  cwe: string | null
  cve: string | null
  cvss: string | null
  file_path: string | null
  line_start: number | null
  line_end: number | null
  description: string | null
  evidence: string | null
  recommendation: string | null
  references: string[] | null
}
export type Page<T> = { items: T[]; total: number; page: number; page_size: number }
export type Report = {
  id: string
  scan_id: string
  project_id: string
  generated_at: string
  executive_summary: string
  summary: Record<string, number>
  tool_coverage: { ran: Array<Record<string, unknown>>; found_nothing: Array<Record<string, unknown>>; skipped: Array<Record<string, unknown>>; failed: Array<Record<string, unknown>>; summary: string }
  findings: Array<Record<string, unknown>>
  tool_executions: Array<Record<string, unknown>>
  limitations: string
}
export type LlmModel = { id: string; label: string; tier: 'recommended' | 'fast' | 'best' | 'other'; note: string }
export type LlmModels = { models: LlmModel[]; default: string; live: boolean; message: string | null }
export type LlmKey = {
  configured: boolean
  provider: string | null
  masked: string | null
  model: string | null
  updated_at: string | null
  available_providers: string[]
}
export type SystemStatus = {
  status: string
  checked_at: string
  health?: { percent: number; operational: number; total: number; optional: string[] }
  components: Array<{
    key: string
    label: string
    detail: string
    status: string
    optional?: boolean
    latency_ms: number | null
  }>
  agent: { url: string | null; reachable: boolean; latency_ms: number | null; detail: string }
  llm: { configured: boolean; provider: string | null; masked: string | null }
  stats: {
    projects: number
    scans_total: number
    scans_30d: number
    findings_open: number
    last_scan_at: string | null
  }
}


async function streamAssistantMessage(
  id: string,
  payload: { content: string; lang: string; scan_id?: string | null },
  onDelta?: (delta: string) => void,
): Promise<AssistantMessage> {
  const response = await fetch(`${API_BASE}/assistant/conversations/${id}/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}) },
    body: JSON.stringify(payload),
  })
  if (response.status === 401) {
    setToken(null)
    window.dispatchEvent(new Event('sentinel:unauthorized'))
  }
  if (!response.ok || !response.body) {
    const detail = await response.json().then((b) => b?.detail).catch(() => null)
    throw new ApiError(response.status, typeof detail === 'string' ? detail : 'Assistant streaming request failed')
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let content = ''
  let metadata: { id?: string; provider?: string | null; model?: string | null } = {}
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const events = buffer.split('\n\n')
    buffer = events.pop() || ''
    for (const event of events) {
      const line = event.split('\n').find((x) => x.startsWith('data:'))
      if (!line) continue
      const data = JSON.parse(line.slice(5).trim()) as { delta?: string; done?: boolean; error?: string; id?: string; provider?: string | null; model?: string | null }
      if (data.error) throw new Error(data.error)
      if (data.delta) { content += data.delta; onDelta?.(data.delta) }
      if (data.done) metadata = data
    }
  }
  return { id: metadata.id || `stream-${Date.now()}`, role: 'assistant', content,
    provider: metadata.provider || null, model: metadata.model || null, created_at: new Date().toISOString() }
}

export const api = {
  register: (body: { name: string; email: string; password: string }) =>
    request<User>('/auth/register', { body }),
  login: (body: { email: string; password: string }) =>
    request<{ access_token: string; token_type: string }>('/auth/login', { body }),
  me: () => request<User>('/auth/me'),
  googleStatus: () => request<{ enabled: boolean; reason: string | null; redirect_uri: string }>('/auth/google/status'),

  members: {
    list: () => request<MembersOut>('/members'),
    remove: (id: string) => request<void>(`/members/${id}`, { method: 'DELETE' }),
  },

  projects: {
    list: () => request<Project[]>('/projects'),
    get: (id: string) => request<Project>(`/projects/${id}`),
    delete: (id: string) => request<void>(`/projects/${id}`, { method: 'DELETE' }),
    upload: (form: FormData) => request<{ project_id: string; files_extracted: number }>('/projects/upload', { form }),
  },

  scans: {
    list: (params: { project_id?: string; limit?: number } = {}) => {
      const q = new URLSearchParams()
      if (params.project_id) q.set('project_id', params.project_id)
      if (params.limit) q.set('limit', String(params.limit))
      return request<Scan[]>(`/scans${q.toString() ? `?${q}` : ''}`)
    },
    start: (body: { project_id: string; scan_type: string }) =>
      request<{ scan_id: string; status: string }>('/scans', { body }),
    get: (id: string) => request<Scan>(`/scans/${id}`),
    cancel: (id: string) => request<{ scan_id: string; status: string; detail: string }>(`/scans/${id}/cancel`, { method: 'POST' }),
    delete: (id: string) => request<void>(`/scans/${id}`, { method: 'DELETE' }),
    severityCounts: (id: string) => request<Record<string, number>>(`/scans/${id}/severity-counts`),
    findings: (id: string, params: { page?: number; page_size?: number; severity?: string } = {}) => {
      const q = new URLSearchParams()
      q.set('page', String(params.page ?? 1))
      q.set('page_size', String(params.page_size ?? 50))
      if (params.severity) q.set('severity', params.severity)
      return request<Page<Finding>>(`/scans/${id}/findings?${q}`)
    },
  },

  findings: {
    summary: (projectId?: string) =>
      request<{ total: number; by_severity: Record<string, number>; by_project: Record<string, Record<string, number>> }>(
        `/findings/summary${projectId ? `?project_id=${projectId}` : ''}`,
      ),
    list: (params: Record<string, string | number | undefined> = {}) => {
      const q = new URLSearchParams()
      for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') q.set(k, String(v))
      return request<Page<Finding>>(`/findings${q.toString() ? `?${q}` : ''}`)
    },
    get: (id: string) => request<Finding>(`/findings/${id}`),
    setStatus: (id: string, status: string) => request<Finding>(`/findings/${id}`, { method: 'PATCH', body: { status } }),
  },

  reports: {
    byScan: (scanId: string) => request<Report>(`/reports/by-scan/${scanId}`),
    download: async (reportId: string, format: 'pdf' | 'json' | 'docx' | 'csv' | 'html', lang?: string) => {
      const q = lang ? `&lang=${encodeURIComponent(lang)}` : ''
      const res = await fetch(`${API_BASE}/reports/${reportId}/export?format=${format}${q}`, {
        headers: getToken() ? { Authorization: `Bearer ${getToken()}` } : {},
      })
      if (!res.ok) throw new ApiError(res.status, 'Export failed')
      return res.blob()
    },
  },

  settings: {
    getKey: () => request<LlmKey>('/settings/llm-key'),
    setKey: (body: { provider: string; api_key: string; model?: string | null }) =>
      request<LlmKey>('/settings/llm-key', { method: 'PUT', body }),
    deleteKey: () => request<LlmKey>('/settings/llm-key', { method: 'DELETE' }),
    defaults: () =>
      request<{ default_models: Record<string, string>; models: Record<string, LlmModel[]>; providers: string[] }>(
        '/settings/llm-key/defaults',
      ),
    models: (body: { provider: string; api_key: string }) =>
      request<LlmModels>('/settings/llm-key/models', { body }),
    testKey: (body: { provider: string; api_key: string; model?: string | null }) =>
      request<{ ok: boolean; message: string; latency_ms: number | null }>('/settings/llm-key/test', { body }),
  },

  admin: {
    users: () => request<AdminUsersOut>('/admin/users'),
    user: (id: string) => request<{ user: AdminUser; timeline: AuditEvent[]; recent_scans: Array<{ id: string; status: string; scan_type: string; created_at: string; findings_count: number }> }>(`/admin/users/${id}`),
    audit: (params: { action?: string; actor_id?: string; days?: number; limit?: number } = {}) => {
      const q = new URLSearchParams()
      if (params.action) q.set('action', params.action)
      if (params.actor_id) q.set('actor_id', params.actor_id)
      if (params.days) q.set('days', String(params.days))
      if (params.limit) q.set('limit', String(params.limit))
      return request<AuditOut>(`/admin/audit${q.toString() ? `?${q}` : ''}`)
    },
    setRole: (id: string, role: 'admin' | 'member') =>
      request<AdminUser>(`/admin/users/${id}/role`, { body: { role } }),
    suspend: (id: string) => request<AdminUser>(`/admin/users/${id}/suspend`, { method: 'POST' }),
    unsuspend: (id: string) => request<AdminUser>(`/admin/users/${id}/unsuspend`, { method: 'POST' }),
  },

  assistant: {
    ask: (question: string, lang: string) => request<AssistantOut>('/assistant/ask', { body: { question, lang } }),
    suggestions: (lang: string) => request<{ questions: string[] }>(`/assistant/suggestions?lang=${lang}`),
    listConversations: (type?: 'system' | 'security_analyst') =>
      request<AssistantConversation[]>(`/assistant/conversations${type ? `?assistant_type=${type}` : ''}`),
    createConversation: (type: 'system' | 'security_analyst') =>
      request<AssistantConversation>('/assistant/conversations', { body: { assistant_type: type } }),
    getMessages: (id: string) =>
      request<{ conversation: AssistantConversation; messages: AssistantMessage[] }>(`/assistant/conversations/${id}/messages`),
    deleteConversation: (id: string) =>
      request<{ deleted: boolean }>(`/assistant/conversations/${id}`, { method: 'DELETE' }),
    sendMessage: (id: string, body: { content: string; lang: string; scan_id?: string | null },
                  onDelta?: (delta: string) => void) =>
      streamAssistantMessage(id, body, onDelta),
  },

  system: {
    status: () => request<SystemStatus>('/system/status'),
  },
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}
