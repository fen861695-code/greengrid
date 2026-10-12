import { useQuery } from '@tanstack/react-query'
import {
  Activity, ArrowUpRight, Battery, Brain, ClipboardList, CloudSun, Cpu, FilePlus2,
  Gauge, Leaf, MessageSquare, PlugZap, Receipt, Sparkles, TrendingUp, Zap,
} from 'lucide-react'
import type { ComponentType } from 'react'
import { Link } from 'react-router-dom'

import { api } from '../api/client'
import { electricityApi } from '../api/electricity'
import { feishuApi } from '../api/feishu'
import { PageHeader } from '../components/PageHeader'

type QuickItem = { to: string; search?: string; label: string; hint: string; icon: ComponentType<{ size?: number | string }>; tone: string }

const COMPUTE_QUICK: QuickItem[] = [
  { to: '/chat', label: '智能管家', hint: '自然语言选型 · 报价', icon: Sparkles, tone: '#38bdf8' },
  { to: '/preview', label: '模型试跑', hint: '三档模型横向对比', icon: Activity, tone: '#a78bfa' },
  { to: '/orders/new', label: '批量下单', hint: '弹性/立即任务编排', icon: FilePlus2, tone: '#34d399' },
  { to: '/orders', label: '订单中心', hint: '执行队列与凭证', icon: ClipboardList, tone: '#fbbf24' },
]

const POWER_QUICK: QuickItem[] = [
  { to: '/electricity', search: '?tab=coordination', label: '协同优化', hint: '负荷×电价×绿电联合寻优（核心）', icon: Zap, tone: '#2dd4bf' },
  { to: '/electricity', search: '?tab=market', label: '市场总览', hint: '日前现货与各省行情', icon: Gauge, tone: '#38bdf8' },
  { to: '/electricity', search: '?tab=dr', label: '需求响应 / VPP', hint: '削峰填谷申报与收益', icon: PlugZap, tone: '#f59e0b' },
  { to: '/electricity', search: '?tab=settlement', label: '结算对账', hint: '偏差考核与复盘', icon: Receipt, tone: '#a78bfa' },
  { to: '/electricity', search: '?tab=green', label: '绿电合规', hint: '碳账单 · 绿证 · 节能审查', icon: Leaf, tone: '#34d399' },
  { to: '/electricity', search: '?tab=feishu', label: '飞书联动', hint: '七智能体团队协同', icon: MessageSquare, tone: '#60a5fa' },
]

const TASK_STATUS_ZH: Record<string, string> = {
  urgent: '紧急', pending: '待办', done: '完成', progress: '进行中',
}

function KpiCard({
  label, value, sub, icon: Icon, tone,
}: { label: string; value: string; sub?: string; icon: ComponentType<{ size?: number | string }>; tone: string }) {
  return (
    <div className="dash-kpi">
      <div className="dash-kpi-icon" style={{ color: tone, background: `${tone}1f` }}><Icon size={18} /></div>
      <div>
        <div className="dash-kpi-label">{label}</div>
        <div className="dash-kpi-value">{value}</div>
        {sub && <div className="dash-kpi-sub">{sub}</div>}
      </div>
    </div>
  )
}

function QuickCard({ item }: { item: QuickItem }) {
  return (
    <Link className="dash-quick" to={item.search ? { pathname: item.to, search: item.search } : item.to}>
      <span className="dash-quick-ic" style={{ color: item.tone, background: `${item.tone}1a` }}><item.icon size={17} /></span>
      <span className="dash-quick-txt"><b>{item.label}</b><small>{item.hint}</small></span>
      <ArrowUpRight size={15} className="dash-quick-go" />
    </Link>
  )
}

export function DashboardPage() {
  const market = useQuery({ queryKey: ['dash-market'], queryFn: electricityApi.overview })
  const models = useQuery({
    queryKey: ['dash-models'],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/v1/models')
      if (error) throw new Error('models error')
      return data ?? []
    },
  })
  const orders = useQuery({
    queryKey: ['dash-orders'],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/v1/orders')
      if (error) throw new Error('orders error')
      return data ?? []
    },
  })
  const sources = useQuery({ queryKey: ['dash-sources'], queryFn: electricityApi.dataSources })
  const workbench = useQuery({ queryKey: ['dash-tasks'], queryFn: electricityApi.workbench })
  const feishuStatus = useQuery({ queryKey: ['dash-feishu-status'], queryFn: feishuApi.status, refetchInterval: 30_000 })
  const feishuMsgs = useQuery({ queryKey: ['dash-feishu-msgs'], queryFn: feishuApi.messages, refetchInterval: 15_000 })

  const ov = market.data?.overview
  const activeOrders = orders.data?.filter((o) => ['queued', 'scheduled', 'running'].includes(o.status)).length ?? 0
  const tasks = workbench.data?.tasks ?? []
  const msgs = feishuMsgs.data?.messages ?? []
  const live = feishuStatus.data?.mode === 'live'
  const overall = sources.data?.overall as string | undefined
  const isEnterprise = overall === 'live' || overall === 'enterprise'
  const isPublic = overall === 'public'

  return (
    <main className="page dashboard-page">
      <PageHeader
        eyebrow="GREENGRID · 经营总览"
        title="算电协同指挥舱"
        description="一屏掌握算力订单、电力市场、绿电合规与飞书智能团队动态；所有数字均来自系统真实接口。"
        actions={
          <Link className="button primary" to="/electricity?tab=coordination"><Zap size={16} />进入协同优化</Link>
        }
      />

      <div className="dash-kpi-grid">
        <KpiCard label="蒙西分时均价" value={ov ? `${ov.day_ahead_avg.toFixed(3)} 元/kWh` : '—'}
          sub={ov ? `数据基准 ${ov.date} · 环比 ${ov.day_ahead_change}%` : '市场数据加载中'} icon={TrendingUp} tone="#38bdf8" />
        <KpiCard label="峰谷价差" value={ov ? `${ov.spread.toFixed(3)} 元/kWh` : '—'}
          sub={ov ? `峰 ${ov.peak_price.toFixed(3)} / 谷 ${ov.valley_price.toFixed(3)}` : '—'} icon={Battery} tone="#f59e0b" />
        <KpiCard label="绿证价格" value={ov ? `${ov.green_cert_price.toFixed(2)} 元/张` : '—'}
          sub={ov ? `环境溢价 ${ov.green_premium.toFixed(3)} 元/kWh` : '—'} icon={Leaf} tone="#34d399" />
        <KpiCard label="可用模型" value={models.data ? `${models.data.length} 个` : '—'}
          sub="经济 / 标准 / 高质量三档" icon={Cpu} tone="#a78bfa" />
        <KpiCard label="推理订单" value={orders.data ? `${orders.data.length} 个` : '—'}
          sub={`进行中 ${activeOrders} 个`} icon={ClipboardList} tone="#60a5fa" />
        <KpiCard label="数据接入"
          value={sources.data ? `真实 ${sources.data.live_count} · 模拟 ${sources.data.simulated_count}` : '—'}
          sub={isEnterprise ? '已接入企业真实数据' : isPublic ? '公开数据回放中' : '当前为内置仿真数据'}
          icon={Gauge} tone={isEnterprise || isPublic ? '#2dd4bf' : '#f59e0b'} />
      </div>

      <div className="dash-cols">
        <section className="dash-card dash-span-2">
          <div className="dash-card-head">
            <h2><Gauge size={16} /> 今日交易待办</h2>
            <Link className="dash-more" to="/electricity?tab=workbench">交易工作台 <ArrowUpRight size={13} /></Link>
          </div>
          {workbench.isLoading && <div className="dash-empty">待办加载中…</div>}
          {!workbench.isLoading && tasks.length === 0 && <div className="dash-empty">暂无待办</div>}
          <ul className="dash-task-list">
            {tasks.slice(0, 5).map((t) => (
              <li key={t.id}>
                <span className={`dash-task-dot ${t.status}`} title={TASK_STATUS_ZH[t.status] ?? t.status} />
                <div className="dash-task-main">
                  <b>{t.title}</b>
                  <small>{t.category} · 负责人 {t.assignee} · 截止 {t.deadline}</small>
                  <div className="dash-task-bar"><i style={{ width: `${t.progress}%` }} /></div>
                </div>
                <span className={`dash-task-tag ${t.priority}`}>{t.priority === 'high' ? '高优先' : '常规'}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="dash-card">
          <div className="dash-card-head">
            <h2><MessageSquare size={16} /> 飞书智能团队</h2>
            <span className={`dash-live ${live ? 'live' : 'sim'}`}>
              <i />{live ? '已接通真实飞书' : '离线演示模式'}
            </span>
          </div>
          <div className="dash-feishu">
            {msgs.slice(-4).reverse().map((m) => (
              <div key={m.id} className={`dash-msg ${m.sender_type}`}>
                <div className="dash-msg-meta"><b>{m.sender}</b><span>{m.time.slice(11, 16)}</span></div>
                <p>{m.content}</p>
              </div>
            ))}
            {msgs.length === 0 && <div className="dash-empty">暂无团队消息</div>}
          </div>
          <Link className="dash-feishu-go" to="/electricity?tab=feishu">打开飞书联动面板 <ArrowUpRight size={13} /></Link>
        </section>

        <section className="dash-card">
          <div className="dash-card-head"><h2><Brain size={16} /> 算力运营快捷入口</h2></div>
          <div className="dash-quick-grid">{COMPUTE_QUICK.map((i) => <QuickCard key={i.label} item={i} />)}</div>
        </section>

        <section className="dash-card">
          <div className="dash-card-head"><h2><Zap size={16} /> 电力协同快捷入口</h2></div>
          <div className="dash-quick-grid">{POWER_QUICK.map((i) => <QuickCard key={i.label} item={i} />)}</div>
        </section>

        <section className="dash-card">
          <div className="dash-card-head">
            <h2><CloudSun size={16} /> 数据接入状态</h2>
            <Link className="dash-more" to="/electricity?tab=coordination">去接入 <ArrowUpRight size={13} /></Link>
          </div>
          <ul className="dash-source-list">
            {(sources.data?.domains ?? []).map((d0) => {
              const d = d0 as unknown as { mode: string; rows: number; label: string; key: string }
              return (
              <li key={d.key}>
                <span>{d.label}</span>
                <span className={`dash-prov dash-prov-${d.mode}`}>
                  {d.mode === 'enterprise' || d.mode === 'live' ? '● 企业真实' : d.mode === 'public' ? '◐ 公开数据' : '○ 模拟'}
                  {d.rows > 0 && ` · ${d.rows}行`}
                </span>
              </li>
              )
            })}
            {!sources.data && <li className="dash-empty">状态加载中…</li>}
          </ul>
        </section>
      </div>
    </main>
  )
}
