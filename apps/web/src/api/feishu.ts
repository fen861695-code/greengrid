// Global Feishu (Lark) collaboration API: agents, ask, push and action cards.
// Used by the floating FeishuDock available on every page.

const BASE = '/api/v1/electricity/feishu'

export type FeishuAgent = {
  key: string
  name: string
  role: string
  desc: string
  icon: string
  color: string
}

export type FeishuMessage = {
  id: string
  sender: string
  sender_type: 'user' | 'agent' | 'system' | string
  content: string
  time: string
  agent_key?: string | null
}

export type FeishuStatus = {
  mode: 'live' | 'simulated' | string
  enabled_flag: boolean
  cli_found: boolean
  chat_configured: boolean
  agents_configured: string[]
  reasons: string[]
}

export type FeishuActionKind = 'group' | 'approval' | 'task' | 'doc' | 'base'

export type FeishuCreated = {
  kind: 'task' | 'doc' | 'base' | 'calendar' | string
  id: string | null
  url: string | null
} | null

export type FeishuActionResult = {
  delivered: boolean
  mode: 'live' | 'simulated' | string
  kind: FeishuActionKind | string
  action_label: string
  message_id: string | null
  created?: FeishuCreated
  recorded: FeishuMessage
  note: string
}

export type FeishuRelayRound = {
  agent: FeishuAgent
  reply: string
  source: 'live' | 'simulated' | string
}

export type FeishuGroupMessage = {
  message_id?: string
  sender_type: string
  sender_id?: string
  msg_type?: string
  text: string
  create_time?: string
}

async function jsonFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, init)
  if (!res.ok) throw new Error(`Feishu API error: ${res.status}`)
  return res.json()
}

export const feishuApi = {
  agents: () => jsonFetch<{ agents: FeishuAgent[] }>('/agents'),
  status: () => jsonFetch<FeishuStatus>('/status'),
  messages: () => jsonFetch<{ messages: FeishuMessage[] }>('/messages'),
  ask: (question: string, agentKey: string | null = null) =>
    jsonFetch<{
      agent?: FeishuAgent
      reply: string
      source: 'live' | 'simulated' | string
      latency_ms: number | null
      messages: FeishuMessage[]
    }>('/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, agent_key: agentKey }),
    }),
  push: (text: string) =>
    jsonFetch<FeishuActionResult>('/push', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    }),
  action: (
    kind: FeishuActionKind,
    title: string,
    summary = '',
    fields: Array<[string, string]> = [],
    extra: { due_ms?: number | null; source_page?: string } = {},
  ) =>
    jsonFetch<FeishuActionResult>('/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        kind, title, summary, fields,
        due_ms: extra.due_ms ?? null,
        source_page: extra.source_page ?? '',
      }),
    }),
  createTask: (title: string, description = '', dueMs: number | null = null) =>
    jsonFetch<{ mode: string; created: FeishuCreated }>('/create-task', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, description, due_ms: dueMs }),
    }),
  createDoc: (title: string, markdown: string) =>
    jsonFetch<{ mode: string; created: FeishuCreated }>('/create-doc', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, markdown }),
    }),
  ledger: (action: string, title: string, summary = '', sourcePage = '') =>
    jsonFetch<{ mode: string; created: FeishuCreated }>('/ledger', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action, title, summary, source_page: sourcePage }),
    }),
  calendarEvent: (title: string, startMs: number, endMs: number | null = null, description = '') =>
    jsonFetch<{ mode: string; created: FeishuCreated }>('/calendar-event', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, start_ms: startMs, end_ms: endMs, description }),
    }),
  groupMessages: () =>
    jsonFetch<{ mode: string; messages: FeishuGroupMessage[] }>('/group-messages'),
  relay: (question: string, agentKeys: string[] | null = null) =>
    jsonFetch<{
      rounds: FeishuRelayRound[]
      mode: string
      message_id: string | null
      messages: FeishuMessage[]
    }>('/relay', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, agent_keys: agentKeys }),
    }),
  morningBrief: () =>
    jsonFetch<{ mode: string; message_id: string | null; brief: string; recorded: FeishuMessage }>(
      '/morning-brief',
      { method: 'POST' },
    ),
}

// Quick-action metadata shared by the dock (label, kind, hint).
export const FEISHU_ACTIONS: Array<{
  kind: FeishuActionKind
  label: string
  hint: string
}> = [
  { kind: 'group', label: '推送到群', hint: '把当前页面结论发到飞书团队群' },
  { kind: 'approval', label: '发起审批', hint: '把方案做成审批交互卡片，领导一键批/驳' },
  { kind: 'task', label: '建任务', hint: '生成带负责人和截止时间的飞书任务' },
  { kind: 'doc', label: '生成文档', hint: '把结果整理成飞书云文档草稿推到群里' },
  { kind: 'base', label: '建台账', hint: '把结构化结果写入多维表台账卡片' },
]
