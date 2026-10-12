import { useQuery } from '@tanstack/react-query'
import {
  CalendarClock, MessageCircle, Newspaper, Send, Sparkles, Users, X,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { FEISHU_ACTIONS, feishuApi, type FeishuActionKind, type FeishuMessage } from '../api/feishu'

/**
 * 全局飞书协同坞：任何页面右下角常驻。
 * - 上半：把当前结果一键 推群/审批/任务/文档/台账（交互卡片）
 * - 下半：直接和 7 个飞书智能体对话（真实群接通时问答同步到群）
 */
export function FeishuDock() {
  const [open, setOpen] = useState(false)
  const [live, setLive] = useState<boolean | null>(null)
  const [messages, setMessages] = useState<FeishuMessage[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [toast, setToast] = useState<string | null>(null)
  const [contextTitle, setContextTitle] = useState('')
  const [contextSummary, setContextSummary] = useState('')
  const [showContext, setShowContext] = useState(false)
  const [pendingKind, setPendingKind] = useState<FeishuActionKind | null>(null)
  const streamRef = useRef<HTMLDivElement>(null)

  const { data: agents } = useQuery({
    queryKey: ['fd-agents'],
    queryFn: feishuApi.agents,
    enabled: open,
    staleTime: 5 * 60_000,
  })

  const refresh = async () => {
    try {
      const [status, msgs] = await Promise.all([feishuApi.status(), feishuApi.messages()])
      setLive(status.mode === 'live')
      setMessages(msgs.messages ?? [])
    } catch { /* ignore */ }
  }

  useEffect(() => {
    if (open) void refresh()
  }, [open])

  useEffect(() => {
    streamRef.current?.scrollTo({ top: streamRef.current.scrollHeight })
  }, [messages])

  const flash = (text: string) => {
    setToast(text)
    window.setTimeout(() => setToast(null), 2600)
  }

  const defaultContext = () => {
    // 尝试用当前页面主标题作为默认卡片标题，用户可改
    const h1 = document.querySelector('main h1, .page-header h1, h1')?.textContent?.trim()
    return h1 ? h1.slice(0, 40) : 'GreenGrid 协同结果'
  }

  const doAction = async (kind: FeishuActionKind) => {
    setPendingKind(kind)
    setContextTitle((t) => t || defaultContext())
    setShowContext(true)
    setPendingKind(null)
  }

  const confirmAction = async () => {
    const kind = pendingKind
    if (!kind || busy) return
    setBusy(true)
    try {
      const res = await feishuApi.action(
        kind, contextTitle || defaultContext(), contextSummary, [],
        { source_page: window.location.pathname },
      )
      flash(res.created?.url ? `${res.note}（已在飞书创建）` : res.note)
      if (res.recorded) setMessages((ms) => [...ms, res.recorded])
      const created = res.created
      if (created?.url) {
        setMessages((ms) => [...ms, {
          id: `created-${Date.now()}`, sender: '飞书回执', sender_type: 'system',
          time: new Date().toLocaleTimeString('zh-CN', { hour12: false }),
          content: `已真实创建${created.kind}：${created.url}`,
        }])
      }
      setShowContext(false)
      setContextSummary('')
    } catch {
      flash('动作失败，请检查后端服务')
    }
    setBusy(false)
  }

  const ask = async () => {
    const q = input.trim()
    if (!q || busy) return
    setBusy(true)
    setInput('')
    try {
      const res = await feishuApi.ask(q)
      if (res.messages) setMessages(res.messages)
      setLive(res.source === 'live')
    } catch {
      flash('智能体调用失败')
    }
    setBusy(false)
  }

  const sendBrief = async () => {
    if (busy) return
    setBusy(true)
    try {
      const res = await feishuApi.morningBrief()
      flash(res.mode === 'live' ? '晨报已推送到真实飞书群' : '晨报已生成（离线演示）')
      if (res.recorded) setMessages((ms) => [...ms, res.recorded])
    } catch {
      flash('晨报生成失败')
    }
    setBusy(false)
  }

  const huddle = async () => {
    const q = input.trim()
    if (!q || busy) return
    setBusy(true)
    setInput('')
    try {
      const res = await feishuApi.relay(q)
      setMessages(res.messages ?? [])
      flash(`会商完成，${res.rounds.length} 位专家已发言`)
    } catch {
      flash('会商失败')
    }
    setBusy(false)
  }

  return (
    <>
      <button
        type="button"
        className={`fd-launcher ${open ? 'is-open' : ''}`}
        onClick={() => setOpen((v) => !v)}
        title="飞书智能协同"
        aria-label="飞书智能协同"
      >
        {open ? <X size={20} /> : <MessageCircle size={20} />}
        {!open && <span className="fd-launcher-label">飞书协同</span>}
        <span className={`fd-live-dot ${live === false ? 'sim' : ''} ${live === null ? 'idle' : ''}`} />
      </button>

      {open && (
        <section className="fd-panel" aria-label="飞书协同面板">
          <header className="fd-head">
            <span className="fd-fl">飞</span>
            <div>
              <b>算电协同智能团队</b>
              <small>
                {live === null
                  ? '正在连接…'
                  : live
                    ? '● 已接通真实飞书群，问答与卡片同步到群'
                    : '○ 离线演示模式（配置 lark-cli 后自动接通）'}
              </small>
            </div>
          </header>

          <div className="fd-actions">
            {FEISHU_ACTIONS.map((a) => (
              <button
                key={a.kind}
                type="button"
                className="fd-action-chip"
                title={a.hint}
                onClick={() => doAction(a.kind)}
              >
                {a.label}
              </button>
            ))}
          </div>

          <div className="fd-actions fd-actions-2">
            <button type="button" className="fd-action-chip" title="聚合行情/待办/数据状态推送到群" onClick={() => void sendBrief()}>
              <Newspaper size={12} /> 经营晨报
            </button>
            <button type="button" className="fd-action-chip" title="输入问题后点这里，多位专家会商" onClick={() => void huddle()}>
              <Users size={12} /> 多专家会商
            </button>
            <button type="button" className="fd-action-chip" title="把输入框内容建成飞书任务" onClick={async () => {
              const t = input.trim()
              if (!t) { flash('请先在输入框写任务标题'); return }
              const r = await feishuApi.createTask(t)
              flash(r.mode === 'live' ? '飞书任务已创建' : '离线演示：未创建真实任务')
              setInput('')
            }}>
              <CalendarClock size={12} /> 建任务
            </button>
          </div>

          {showContext && (
            <div className="fd-context">
              <input
                value={contextTitle}
                onChange={(e) => setContextTitle(e.target.value)}
                placeholder="卡片标题"
                className="fd-input"
              />
              <textarea
                value={contextSummary}
                onChange={(e) => setContextSummary(e.target.value)}
                placeholder="把当前页面的关键结论/数字粘贴或概括在这里，将随卡片一起发到飞书群…"
                rows={3}
              />
              <div className="fd-context-btns">
                <button type="button" onClick={() => setShowContext(false)}>取消</button>
                <button type="button" className="primary" disabled={busy} onClick={confirmAction}>
                  {busy ? '发送中…' : '确认发送卡片'}
                </button>
              </div>
            </div>
          )}

          <div className="fd-stream" ref={streamRef}>
            {messages.length === 0 && (
              <div className="fd-empty">
                <Sparkles size={18} />
                <p>在这里直接 @ 任一专家提问，或用上方按钮把当前结果变成飞书审批 / 任务 / 文档 / 台账。</p>
                {agents && (
                  <div className="fd-agent-mini">
                    {agents.agents.map((a) => (
                      <button
                        key={a.key}
                        type="button"
                        onClick={() => {
                          setInput(`@${a.name} `)
                        }}
                      >
                        {a.icon} {a.name}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
            {messages.map((m) => (
              <div key={m.id} className={`fd-msg fd-${m.sender_type}`}>
                <div className="fd-msg-meta"><b>{m.sender}</b><span>{m.time}</span></div>
                <div className="fd-bubble">{m.content.replace(/\*\*/g, '')}</div>
              </div>
            ))}
            {busy && <div className="fd-msg fd-agent"><div className="fd-bubble fd-typing">正在处理…</div></div>}
          </div>

          <div className="fd-inputbar">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter') void ask() }}
              placeholder="提问自动路由专家；点「多专家会商」可多人会签…"
            />
            <button type="button" onClick={() => void ask()} disabled={busy} aria-label="发送">
              <Send size={15} />
            </button>
          </div>

          {toast && <div className="fd-toast">{toast}</div>}
        </section>
      )}
    </>
  )
}
