import { useQuery } from '@tanstack/react-query'
import {
  AlertTriangle, ArrowDownRight, ArrowUpRight, Battery, Bolt, CalendarClock,
  CheckCircle2, CircleDollarSign, Clock, FileText, Gauge, Leaf,
  LineChart as LineIcon, MessageSquare, PieChart as PieIcon, PlugZap, Radio,
  BatteryCharging, BookOpenCheck, FileDown, Network, Receipt, RotateCcw, Send, ShieldAlert, ShieldCheck, ListChecks, Timer, TrendingDown, TrendingUp, Workflow,
  ScrollText, Award, Upload, Users, Zap, DownloadCloud,
} from 'lucide-react'
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend,
  Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { useState, useEffect, type CSSProperties } from 'react'
import { useSearchParams } from 'react-router-dom'

import { PageHeader } from '../components/PageHeader'
import {
  electricityApi, templateUrl,
  type DataSourceStatus, type GreenCurve, type ImportOutcome,
  type CapabilityProfile, type JointForecast, type OptimizeResult, type SafetyReview,
  type CarbonBill, type DrCase, type EnergyCheck, type GreenCertLedger, type SafetyRules, type SglsResult, type SettlementReview, type StoragePlan, type WorkloadFlex,
  type RollingReplay,
  type AutoRun, type SpotFile, type MengxiDoc,
} from '../api/electricity'

const TABS = [
  { key: 'workbench', label: '交易工作台', icon: Gauge, desc: '交易员工作台：申报待办、中长期合约与执行进度一屏掌握。' },
  { key: 'autopilot', label: '自动驾驶', icon: Workflow, desc: '一键自动跑完：数据盘点→联合预测→日前优化→储能→安全校验→生成执行指令并推飞书。' },
  { key: 'market', label: '市场总览', icon: Radio, desc: '蒙西工商业峰谷分时/现货背景、各省电价与绿证价格横向对照（蒙西为主地区）。' },
  { key: 'price', label: '电价分析', icon: TrendingUp, desc: '96 点电价曲线、峰谷价差分析，并可接入国内官方峰谷电价表。' },
  { key: 'load', label: '负荷调度', icon: Battery, desc: '机房负荷曲线、算力任务时移潜力与可调能力画像。' },
  { key: 'coordination', label: '协同优化', icon: Zap, desc: '负荷×电价×绿电联合寻优：真实数据回测、联合预测、储能策略与日内滚动。' },
  { key: 'strategy', label: '交易策略', icon: LineIcon, desc: '中长期 + 现货 + 绿电组合交易策略与收益测算。' },
  { key: 'green', label: '绿电合规', icon: Leaf, desc: '绿电消纳、多租户碳账单、绿证台账与节能审查合规闭环。' },
  { key: 'dr', label: '需求响应', icon: PlugZap, desc: '需求响应与虚拟电厂：可调能力、申报、执行与补偿复盘。' },
  { key: 'settlement', label: '结算对账', icon: Receipt, desc: '结算对账：偏差考核、系统事前账与企业真实电费单复盘。' },
  { key: 'feishu', label: '飞书联动', icon: MessageSquare, desc: '七大飞书智能体团队：问答、推群、审批、任务、文档、台账协同。' },
] as const

type TabKey = typeof TABS[number]['key']

function fmt(n: number, d = 0) {
  return n.toLocaleString('zh-CN', { minimumFractionDigits: d, maximumFractionDigits: d })
}
function fmtWan(n: number) {
  return n >= 10000 ? `${(n / 10000).toFixed(1)}万` : fmt(n)
}

function Card({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return <section className={`el-card ${className}`}>{children}</section>
}

function StatCard({ icon: Icon, label, value, sub, color = '#00d4ff' }: {
  icon: React.ElementType; label: string; value: string; sub?: string; color?: string
}) {
  return (
    <div className="el-stat">
      <div className="el-stat-icon" style={{ background: `${color}1a`, color }}><Icon size={18} /></div>
      <div className="el-stat-body">
        <span className="el-stat-label">{label}</span>
        <span className="el-stat-value">{value}</span>
        {sub && <span className="el-stat-sub">{sub}</span>}
      </div>
    </div>
  )
}

function Loading() {
  return <div className="el-loading"><span className="spinner" /> 加载电力市场数据...</div>
}

/* ============================ Workbench ============================ */
function WorkbenchTab() {
  const { data, isLoading } = useQuery({ queryKey: ['el-workbench'], queryFn: electricityApi.workbench })
  if (isLoading || !data) return <Loading />
  const s = data.summary
  const ms = data.market_status
  return (
    <div className="el-tab">
      <div className="el-stat-grid">
        <StatCard icon={CircleDollarSign} label="今日电费" value={`¥${fmtWan(s.today_cost)}`} sub={`${fmt(s.today_volume / 10000, 1)}万kWh · ${s.today_unit_cost.toFixed(3)}元/度`} color="#00d4ff" />
        <StatCard icon={TrendingDown} label="本月优化收益" value={`¥${fmtWan(s.month_saving)}`} sub="峰谷套利+需求响应+合约对冲" color="#10b981" />
        <StatCard icon={Leaf} label="绿电消纳比重" value={`${s.green_ratio}%`} sub="目标30% · 缺口7.5pp" color="#8b5cf6" />
        <StatCard icon={Bolt} label="需求响应月收益" value={`¥${fmtWan(s.dr_revenue_month)}`} sub="今年已参与5次" color="#f59e0b" />
      </div>

      <div className="el-grid-2">
        <Card>
          <h3><Clock size={16} /> 实时市场状态</h3>
          <div className="el-market-status">
            <div className="el-status-row"><span>当前时段</span><b>{ms.current_hour}:00</b></div>
            <div className="el-status-row"><span>实时电价</span><b className="price-up">{ms.current_price.toFixed(3)} 元/kWh</b></div>
            <div className="el-status-row"><span>当前负荷</span><b>{ms.current_load} MW</b></div>
            <div className="el-status-row"><span>新能源占比</span><b>{ms.renewable_share}%</b></div>
            <div className="el-status-row"><span>日前出清</span><b className="ok">{ms.day_ahead_published ? '已发布' : '未发布'}</b></div>
            <div className="el-status-row"><span>实时市场</span><b className="ok">{ms.realtime_running ? '运行中' : '已收盘'}</b></div>
          </div>
        </Card>
        <Card>
          <h3><AlertTriangle size={16} /> 告警与待办</h3>
          <div className="el-alert-list">
            {data.alerts.map((a, i) => (
              <div key={i} className={`el-alert el-alert-${a.level}`}>
                <div className="el-alert-head">
                  {a.level === 'danger' ? <ShieldAlert size={14} /> : a.level === 'warning' ? <AlertTriangle size={14} /> : <Radio size={14} />}
                  <b>{a.title}</b><span>{a.time}</span>
                </div>
                <p>{a.message}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card>
        <h3><FileText size={16} /> 今日待办任务</h3>
        <div className="el-task-list">
          {data.tasks.map(t => (
            <div key={t.id} className={`el-task el-task-${t.priority}`}>
              <div className="el-task-head">
                <span className="el-task-cat">{t.category}</span>
                <b>{t.title}</b>
                <span className={`el-task-badge el-task-badge-${t.status}`}>{t.status === 'urgent' ? '紧急' : '待处理'}</span>
              </div>
              <p>{t.description}</p>
              <div className="el-task-meta">
                <span><CalendarClock size={12} /> {t.deadline}</span>
                <span>负责人：{t.assignee}</span>
                <span>进度 {t.progress}%</span>
              </div>
              <div className="el-progress"><div style={{ width: `${t.progress}%` }} /></div>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <h3><Receipt size={16} /> 昨日交易日报（{data.daily_report.date}）</h3>
        <div className="el-report">
          <p className="el-report-summary">{data.daily_report.summary}</p>
          <div className="el-report-grid">
            <div><span>日前均价</span><b>{data.daily_report.day_ahead_avg} 元</b></div>
            <div><span>峰/谷</span><b>{data.daily_report.peak_price} / {data.daily_report.valley_price}</b></div>
            <div><span>用电量</span><b>{fmt(data.daily_report.total_volume / 10000, 1)}万kWh</b></div>
            <div><span>套利收益</span><b className="ok">+¥{fmt(data.daily_report.arbitrage_gain)}</b></div>
            <div><span>偏差费用</span><b className="price-down">-¥{fmt(data.daily_report.deviation_cost)}</b></div>
            <div><span>净收益</span><b className="ok">+¥{fmt(data.daily_report.net_benefit)}</b></div>
          </div>
        </div>
      </Card>
    </div>
  )
}

/* ============================ Market ============================ */
function MarketTab() {
  const { data, isLoading } = useQuery({ queryKey: ['el-overview'], queryFn: electricityApi.overview })
  if (isLoading || !data) return <Loading />
  const o = data.overview
  return (
    <div className="el-tab">
      <div className="el-stat-grid">
        <StatCard icon={TrendingUp} label="分时均价" value={`${o.day_ahead_avg} 元/kWh`} sub="工商业代理购电·220kV" color="#00d4ff" />
        <StatCard icon={ArrowUpRight} label="最高电价" value={`${o.peak_price} 元`} sub="18:00 晚高峰" color="#ef4444" />
        <StatCard icon={ArrowDownRight} label="最低电价" value={`${o.valley_price} 元`} sub="00-03 / 11-15 谷段" color="#10b981" />
        <StatCard icon={Leaf} label="绿证价格" value={`${o.green_cert_price} 元/张`} sub={`环境溢价 ${o.green_premium} 元/度`} color="#8b5cf6" />
      </div>

      <Card>
        <h3><Radio size={16} /> 各省电价对比（蒙西为官方峰谷分时，其余为现货区间对照，元/kWh）</h3>
        <ResponsiveContainer width="100%" height={320}>
          <BarChart data={data.provinces.map(p => ({ name: p.name, 最高: p.da_max, 最低: p.da_min, 均价: p.avg }))}>
            <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
            <XAxis dataKey="name" stroke="var(--muted)" fontSize={12} />
            <YAxis stroke="var(--muted)" fontSize={12} />
            <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 8 }} />
            <Legend />
            <Bar dataKey="最高" fill="#ef4444" radius={[4, 4, 0, 0]} />
            <Bar dataKey="均价" fill="#00d4ff" radius={[4, 4, 0, 0]} />
            <Bar dataKey="最低" fill="#10b981" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </Card>

      <Card>
        <h3><FileText size={16} /> 政策动态</h3>
        <div className="el-policy-list">
          {data.policies.map((p, i) => (
            <div key={i} className="el-policy">
              <span className="el-policy-tag" style={{ background: `${p.tag_color}20`, color: p.tag_color }}>{p.tag}</span>
              <div>
                <b>{p.title}</b>
                <p>{p.desc}</p>
                <span className="el-policy-date">{p.date}</span>
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  )
}

/* ============================ Price ============================ */
function PriceTab() {
  const { data, isLoading } = useQuery({ queryKey: ['el-price'], queryFn: electricityApi.price })
  if (isLoading || !data) return <Loading />
  const st = data.stats
  const chartData = data.daily.hours.map((h, i) => ({
    hour: h, 电价: data.daily.price[i], 合约价: data.daily.contract_price,
  }))
  const weeklyData = data.weekly.dates.map((d, i) => ({
    date: d, 均价: data.weekly.avg_price[i], 最高: data.weekly.peak_price[i], 最低: data.weekly.valley_price[i],
  }))
  return (
    <div className="el-tab">
      <div className="el-stat-grid">
        <StatCard icon={TrendingUp} label="日均电价" value={`${st.avg} 元`} sub={`峰谷价差 ${st.spread} 元`} color="#00d4ff" />
        <StatCard icon={ArrowUpRight} label="最高" value={`${st.max} 元`} sub={st.max_time} color="#ef4444" />
        <StatCard icon={ArrowDownRight} label="最低" value={`${st.min} 元`} sub={st.min_time} color="#10b981" />
        <StatCard icon={PieIcon} label="峰谷价差率" value={`${st.spread_rate}%`} sub={`负电价概率 ${st.negative_prob}%`} color="#f59e0b" />
      </div>

      <Card>
        <h3><LineIcon size={16} /> 24小时日前现货价格曲线</h3>
        <ResponsiveContainer width="100%" height={320}>
          <AreaChart data={chartData}>
            <defs>
              <linearGradient id="priceGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#00d4ff" stopOpacity={0.4} />
                <stop offset="100%" stopColor="#00d4ff" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
            <XAxis dataKey="hour" stroke="var(--muted)" fontSize={11} />
            <YAxis stroke="var(--muted)" fontSize={12} domain={[0, 1]} />
            <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 8 }} formatter={(v) => `${Number(v).toFixed(3)} 元/kWh`} />
            <Area type="monotone" dataKey="电价" stroke="#00d4ff" strokeWidth={2} fill="url(#priceGrad)" />
            <Line type="monotone" dataKey="合约价" stroke="#f59e0b" strokeWidth={1.5} strokeDasharray="5 5" dot={false} />
          </AreaChart>
        </ResponsiveContainer>
      </Card>

      <Card>
        <h3><LineIcon size={16} /> 近7天电价走势</h3>
        <ResponsiveContainer width="100%" height={280}>
          <LineChart data={weeklyData}>
            <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
            <XAxis dataKey="date" stroke="var(--muted)" fontSize={12} />
            <YAxis stroke="var(--muted)" fontSize={12} />
            <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 8 }} />
            <Legend />
            <Line type="monotone" dataKey="最高" stroke="#ef4444" strokeWidth={2} dot={{ r: 3 }} />
            <Line type="monotone" dataKey="均价" stroke="#00d4ff" strokeWidth={2} dot={{ r: 3 }} />
            <Line type="monotone" dataKey="最低" stroke="#10b981" strokeWidth={2} dot={{ r: 3 }} />
          </LineChart>
        </ResponsiveContainer>
      </Card>
    </div>
  )
}

/* ============================ Load ============================ */
function LoadTab() {
  const { data, isLoading } = useQuery({ queryKey: ['el-load'], queryFn: electricityApi.load })
  if (isLoading || !data) return <Loading />
  const curveData = data.curves.hours.map((h, i) => ({
    hour: h, 原始负荷: data.curves.original[i], 优化负荷: data.curves.optimized[i], 电价: data.curves.price[i],
  }))
  return (
    <div className="el-tab">
      <div className="el-stat-grid">
        <StatCard icon={Battery} label="总额定容量" value="100 MW" sub="AI数据中心" color="#00d4ff" />
        <StatCard icon={TrendingDown} label="最大可压减" value={`${data.capacity.max_reduction} MW`} sub={`响应${data.capacity.response_speed}`} color="#ef4444" />
        <StatCard icon={TrendingUp} label="填谷可增" value={`${data.capacity.fill_increase} MW`} sub="光伏低谷时段" color="#10b981" />
        <StatCard icon={Gauge} label="弹性占比" value={`${data.capacity.flexible_ratio}%`} sub="训练+批处理+制冷调节" color="#8b5cf6" />
      </div>

      <div className="el-grid-2">
        <Card>
          <h3><PieIcon size={16} /> 负荷结构</h3>
          <ResponsiveContainer width="100%" height={260}>
            <PieChart>
              <Pie data={data.structure} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={90} label={(e) => `${String(e.name ?? '')} ${String(e.value ?? '')}MW`}>
                {data.structure.map((s, i) => <Cell key={i} fill={s.color} />)}
              </Pie>
              <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 8 }} />
            </PieChart>
          </ResponsiveContainer>
        </Card>
        <Card>
          <h3><Timer size={16} /> 分时段调度建议</h3>
          <div className="el-schedule-list">
            {data.schedule.map((s, i) => (
              <div key={i} className="el-schedule" style={{ borderLeftColor: s.color }}>
                <div className="el-schedule-head">
                  <b>{s.period}</b><span style={{ color: s.color }}>{s.price} 元</span>
                </div>
                <p>{s.action}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card>
        <h3><LineIcon size={16} /> 算电协同优化前后负荷对比</h3>
        <ResponsiveContainer width="100%" height={320}>
          <AreaChart data={curveData}>
            <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
            <XAxis dataKey="hour" stroke="var(--muted)" fontSize={11} />
            <YAxis yAxisId="left" stroke="var(--muted)" fontSize={12} domain={[50, 115]} />
            <YAxis yAxisId="right" orientation="right" stroke="var(--muted)" fontSize={12} domain={[0, 1]} />
            <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 8 }} />
            <Legend />
            <Area yAxisId="left" type="monotone" dataKey="原始负荷" stroke="var(--muted)" fill="#64748b30" strokeWidth={2} />
            <Area yAxisId="left" type="monotone" dataKey="优化负荷" stroke="#00d4ff" fill="#00d4ff20" strokeWidth={2} />
            <Line yAxisId="right" type="monotone" dataKey="电价" stroke="#f59e0b" strokeWidth={1.5} dot={false} />
          </AreaChart>
        </ResponsiveContainer>
      </Card>
    </div>
  )
}

/* ============================ Strategy ============================ */
function StrategyTab() {
  const { data, isLoading } = useQuery({ queryKey: ['el-strategy'], queryFn: electricityApi.strategy })
  if (isLoading || !data) return <Loading />
  const r = data.revenue
  const bidData = data.bidding.hours.map((h, i) => ({
    hour: h, 刚性: data.bidding.rigid[i], 弹性: data.bidding.flexible[i], 电价: data.bidding.price[i],
  }))
  return (
    <div className="el-tab">
      <div className="el-stat-grid">
        <StatCard icon={CircleDollarSign} label="综合度电成本" value={`${r.total_cost_per_kwh} 元`} sub={`基准 ${r.baseline_cost_per_kwh} 元`} color="#00d4ff" />
        <StatCard icon={TrendingDown} label="节省比例" value={`${r.saving_rate}%`} sub={`月省 ¥${fmtWan(r.monthly_saving)}`} color="#10b981" />
        <StatCard icon={Bolt} label="日峰谷套利" value={`¥${fmtWan(r.arbitrage_daily)}`} sub={r.arbitrage_desc} color="#f59e0b" />
        <StatCard icon={PlugZap} label="月需求响应" value={`¥${fmtWan(r.dr_monthly)}`} sub={r.dr_desc} color="#8b5cf6" />
      </div>

      <div className="el-grid-2">
        <Card>
          <h3><PieIcon size={16} /> 购电结构</h3>
          <ResponsiveContainer width="100%" height={260}>
            <PieChart>
              <Pie data={data.mix} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={90} label={(e) => `${String(e.name ?? '')} ${String(e.value ?? '')}%`}>
                {data.mix.map((m, i) => <Cell key={i} fill={m.color} />)}
              </Pie>
              <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 8 }} formatter={(v, n) => {
                const item = data.mix.find(m => m.name === String(n))
                return [`${String(v)}% · ${item?.price ?? ''} 元/kWh`, String(n)]
              }} />
            </PieChart>
          </ResponsiveContainer>
        </Card>
        <Card>
          <h3><FileText size={16} /> 各渠道购电详情</h3>
          <div className="el-mix-list">
            {data.mix.map((m, i) => (
              <div key={i} className="el-mix-item">
                <span className="el-mix-dot" style={{ background: m.color }} />
                <b>{m.name}</b>
                <span>{m.value}%</span>
                <span>{m.price} 元/度</span>
                <small>{m.desc}</small>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card>
        <h3><LineIcon size={16} /> 日前申报策略（96点负荷曲线）</h3>
        <ResponsiveContainer width="100%" height={320}>
          <BarChart data={bidData}>
            <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
            <XAxis dataKey="hour" stroke="var(--muted)" fontSize={11} />
            <YAxis yAxisId="left" stroke="var(--muted)" fontSize={12} />
            <YAxis yAxisId="right" orientation="right" stroke="var(--muted)" fontSize={12} domain={[0, 1]} />
            <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 8 }} />
            <Legend />
            <Bar yAxisId="left" dataKey="刚性" stackId="a" fill="#00d4ff" />
            <Bar yAxisId="left" dataKey="弹性" stackId="a" fill="#ff6b35" />
            <Line yAxisId="right" type="monotone" dataKey="电价" stroke="#f59e0b" strokeWidth={2} dot={false} />
          </BarChart>
        </ResponsiveContainer>
      </Card>
    </div>
  )
}

/* ============================ Green ============================ */
type CarbonEditorRow = { name: string; wanKwh: number; greenPct: number; certified: boolean }

function CarbonBillCard() {
  const { data: fac } = useQuery({ queryKey: ['cb-factors'], queryFn: electricityApi.carbonFactors, staleTime: 600000 })
  const [province, setProvince] = useState('内蒙古')
  const [price, setPrice] = useState(90)
  const [rows, setRows] = useState<CarbonEditorRow[]>([
    { name: '租户A·在线推理', wanKwh: 2342, greenPct: 44, certified: true },
    { name: '租户B·离线训练', wanKwh: 1405, greenPct: 44, certified: true },
    { name: '租户C·渲染批处理', wanKwh: 937, greenPct: 44, certified: false },
  ])
  const [res, setRes] = useState<CarbonBill | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const setRow = (i: number, patch: Partial<CarbonEditorRow>) =>
    setRows(rs => rs.map((r, k) => (k === i ? { ...r, ...patch } : r)))
  const run = async (demo: boolean) => {
    setBusy(true); setErr(null)
    try {
      if (demo) { setRes(await electricityApi.carbonBillDemo()); return }
      if (!rows.length) throw new Error('至少填一个租户')
      const tenants = rows.map(r => ({
        name: r.name, energy_kwh: r.wanKwh * 10000,
        green_kwh: (r.wanKwh * 10000 * r.greenPct) / 100, certified: r.certified,
      }))
      setRes(await electricityApi.carbonBillBuild({
        province: province || null, carbon_price_yuan_per_t: price, tenants,
      }))
    } catch (e) { setErr(String(e)) } finally { setBusy(false) }
  }
  const t = res?.totals
  const chartData = res?.tenants.map(b => ({
    name: b.name.length > 8 ? b.name.slice(0, 8) : b.name,
    位置法t: Number((b.location_based_kg / 1000).toFixed(1)),
    市场法t: Number((b.market_based_kg / 1000).toFixed(1)),
  }))

  return (
    <Card>
      <h3><Users size={16} /> 多租户碳账单 · 按租户分电量算碳排（官方年度因子，绿电无凭证不抵扣）
        <span style={{ fontSize: 11, color: 'var(--muted)', fontWeight: 400, marginLeft: 8 }}>
          位置法=全部用电×因子；市场法=凭证绿电零碳、其余×因子
        </span>
      </h3>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'flex-end', marginBottom: 8 }}>
        <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 2 }}>
          机房所在省（取省级因子）
          <select value={province} onChange={e => setProvince(e.target.value)} style={{ padding: '4px 6px', minWidth: 120 }}>
            {fac?.provinces.map(p => <option key={p.name} value={p.name}>{p.name}（{p.factor_kgco2_per_kwh}）</option>)}
          </select>
        </label>
        <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 2 }}>
          碳价情景(元/t，仅测算)
          <input type="number" value={price} onChange={e => setPrice(Number(e.target.value))} style={{ width: 90, padding: '4px 6px' }} />
        </label>
        <button className="el-quick-btn" disabled={busy} onClick={() => run(false)}><Leaf size={14} /> 生成碳账单</button>
        <button className="el-quick-btn" disabled={busy} onClick={() => run(true)}><Users size={14} /> 公开数据模拟演练</button>
      </div>

      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5, marginBottom: 8 }}>
        <thead><tr style={{ textAlign: 'left', color: 'var(--muted)' }}>
          <th style={{ padding: 4 }}>租户</th><th style={{ padding: 4 }}>月用电(万kWh)</th>
          <th style={{ padding: 4 }}>绿电占比%</th><th style={{ padding: 4 }}>有绿证/合同</th>
        </tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} style={{ borderTop: '1px solid var(--border)' }}>
              <td style={{ padding: 4 }}><input value={r.name} onChange={e => setRow(i, { name: e.target.value })} style={{ width: 150, padding: 3 }} /></td>
              <td style={{ padding: 4 }}><input type="number" value={r.wanKwh} onChange={e => setRow(i, { wanKwh: Number(e.target.value) })} style={{ width: 100, padding: 3 }} /></td>
              <td style={{ padding: 4 }}><input type="number" value={r.greenPct} onChange={e => setRow(i, { greenPct: Number(e.target.value) })} style={{ width: 70, padding: 3 }} /></td>
              <td style={{ padding: 4 }}><input type="checkbox" checked={r.certified} onChange={e => setRow(i, { certified: e.target.checked })} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      {err && <div style={{ color: 'var(--bad-fg)', fontSize: 12 }}>{err}</div>}

      {res && t && (
        <>
          <div style={{ fontSize: 11.5, color: 'var(--muted)', marginBottom: 6 }}>
            因子 {res.factor_kgco2_per_kwh} kgCO₂/kWh · {res.factor_lineage} · {res.factor_source}
            {res.lineage === 'simulated_demo' && <span style={{ color: 'var(--warn-fg)' }}> · ◐ {res.demo_note}</span>}
          </div>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 8 }}>
            {[['总用电(万kWh)', (t.energy_kwh / 10000).toFixed(1)],
              ['绿电占比', `${t.green_share_pct}%`],
              ['位置法排放(t)', t.location_based_t.toFixed(1)],
              ['市场法排放(t)', t.market_based_t.toFixed(1)],
              ['绿电减排(t)', (t.green_avoided_kg / 1000).toFixed(1)],
              ['市场强度(kg/kWh)', t.market_intensity_kg_per_kwh]].map(([l, v]) => (
              <div key={l} style={{ minWidth: 120, padding: '8px 10px', borderRadius: 10,
                background: 'rgba(0,0,0,.03)', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: 11, color: 'var(--muted)' }}>{l}</div>
                <div style={{ fontSize: 16, fontWeight: 600 }}>{v}</div>
              </div>
            ))}
            {res.carbon_price_scenario && (
              <div style={{ minWidth: 140, padding: '8px 10px', borderRadius: 10, background: 'rgba(34,197,94,.1)' }}>
                <div style={{ fontSize: 11, color: 'var(--muted)' }}>市场法碳成本情景(元)</div>
                <div style={{ fontSize: 16, fontWeight: 600, color: 'var(--ok-fg)' }}>
                  {res.carbon_price_scenario.market_cost_yuan.toLocaleString('zh-CN', { maximumFractionDigits: 0 })}
                </div>
              </div>
            )}
          </div>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={chartData} margin={{ top: 6, right: 16, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(0,0,0,.08)" />
              <XAxis dataKey="name" fontSize={11} />
              <YAxis fontSize={11} unit="t" />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="位置法t" fill="var(--muted)" radius={[4, 4, 0, 0]} />
              <Bar dataKey="市场法t" fill="#22c55e" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5, marginTop: 6 }}>
            <thead><tr style={{ textAlign: 'left', color: 'var(--muted)' }}>
              <th style={{ padding: 4 }}>租户</th><th style={{ padding: 4 }}>用电占比</th>
              <th style={{ padding: 4 }}>市场法排放(t)</th><th style={{ padding: 4 }}>排放占比</th>
              <th style={{ padding: 4 }}>凭证</th>
            </tr></thead>
            <tbody>
              {[...res.tenants].sort((a, b) => b.market_based_kg - a.market_based_kg).map(b => (
                <tr key={b.name} style={{ borderTop: '1px solid var(--border)' }}>
                  <td style={{ padding: 4 }}>{b.name}</td>
                  <td style={{ padding: 4 }}>{b.share_of_energy_pct}%</td>
                  <td style={{ padding: 4 }}>{(b.market_based_kg / 1000).toFixed(2)}</td>
                  <td style={{ padding: 4 }}>{b.share_of_market_emission_pct}%</td>
                  <td style={{ padding: 4, color: b.green_certified ? 'var(--ok-fg)' : 'var(--warn-fg)' }}>
                    {b.green_certified ? '✓已抵扣' : '无凭证不抵扣'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p style={{ fontSize: 11, color: 'var(--muted)', margin: '6px 0 0' }}>{res.factor_note}</p>
        </>
      )}
    </Card>
  )
}

function EnergyReviewCard() {
  const [wanKwh, setWanKwh] = useState(80000)   // 万kWh/年，8亿kWh
  const [pue, setPue] = useState(1.22)
  const [green, setGreen] = useState(85)
  const [hub, setHub] = useState(true)
  const [rack, setRack] = useState(65)
  const [res, setRes] = useState<EnergyCheck | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const verdictColor: Record<string, string> = { pass: 'var(--ok-fg)', warn: 'var(--warn-fg)', fail: 'var(--bad-fg)' }
  const verdictZh: Record<string, string> = { pass: '✓ 达标', warn: '⚠ 弱项', fail: '✗ 不达标' }
  const run = async () => {
    setBusy(true); setErr(null)
    try {
      setRes(await electricityApi.energyCheck({
        annual_electricity_kwh: wanKwh * 10000, pue, green_share_pct: green,
        in_national_hub: hub, rack_rate_pct: rack,
      }))
    } catch (e) { setErr(String(e)) } finally { setBusy(false) }
  }
  const banner: Record<string, string> = {
    pass: 'rgba(34,197,94,.12)', warn: 'rgba(245,158,11,.14)', fail: 'rgba(239,68,68,.12)',
  }
  return (
    <Card>
      <h3><ScrollText size={16} /> 节能审查 + 碳排放评价自查（开工前先看该哪级审、达不达标）
        <span style={{ fontSize: 11, color: 'var(--muted)', fontWeight: 400, marginLeft: 8 }}>
          依据 31号令(2025-09-01施行)、GB 40879-2021、发改环资〔2024〕970号
        </span>
      </h3>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'flex-end', marginBottom: 8 }}>
        <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 2 }}>
          年用电量(万kWh)
          <input type="number" value={wanKwh} onChange={e => setWanKwh(Number(e.target.value))} style={{ width: 110, padding: 4 }} />
        </label>
        <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 2 }}>
          设计/实测 PUE
          <input type="number" step="0.01" value={pue} onChange={e => setPue(Number(e.target.value))} style={{ width: 90, padding: 4 }} />
        </label>
        <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 2 }}>
          绿电占比%
          <input type="number" value={green} onChange={e => setGreen(Number(e.target.value))} style={{ width: 80, padding: 4 }} />
        </label>
        <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 2 }}>
          上架率%
          <input type="number" value={rack} onChange={e => setRack(Number(e.target.value))} style={{ width: 80, padding: 4 }} />
        </label>
        <label style={{ fontSize: 12, display: 'flex', alignItems: 'center', gap: 4 }}>
          <input type="checkbox" checked={hub} onChange={e => setHub(e.target.checked)} /> 国家枢纽节点新建
        </label>
        <button className="el-quick-btn" disabled={busy} onClick={run}><ScrollText size={14} /> 开始自查</button>
      </div>
      {err && <div style={{ color: 'var(--bad-fg)', fontSize: 12 }}>{err}</div>}
      {res && (
        <>
          <div style={{ padding: '8px 12px', borderRadius: 10, background: banner[res.overall],
                        fontWeight: 600, color: verdictColor[res.overall], marginBottom: 8 }}>
            总评：{res.overall_zh} ｜ 年综合能耗 {res.annual_tce.toLocaleString('zh-CN')} 吨标准煤 ｜ {res.authority.level_zh}
            {res.authority.carbon_evaluation_required && <span style={{ marginLeft: 8 }}>· 须同步碳排放评价</span>}
          </div>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }}>
            <tbody>
              {res.checks.map(c => (
                <tr key={c.key} style={{ borderTop: '1px solid var(--border)' }}>
                  <td style={{ padding: 5, width: '34%' }}>{c.name}</td>
                  <td style={{ padding: 5 }}>{c.value}</td>
                  <td style={{ padding: 5, width: 90, color: verdictColor[c.verdict], fontWeight: 600 }}>{verdictZh[c.verdict]}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <details style={{ marginTop: 8 }}>
            <summary style={{ fontSize: 12.5, cursor: 'pointer' }}>申报材料清单（{res.required_materials.length}项）与注意事项</summary>
            <ol style={{ fontSize: 12, paddingLeft: 20, margin: '6px 0' }}>
              {res.required_materials.map((m, i) => <li key={i} style={{ marginBottom: 2 }}>{m}</li>)}
            </ol>
            <ul style={{ fontSize: 12, paddingLeft: 20, color: 'var(--muted)' }}>
              {res.reminders.map((m, i) => <li key={i}>{m}</li>)}
            </ul>
          </details>
        </>
      )}
    </Card>
  )
}

function GreenCertCard() {
  const [buyRows, setBuyRows] = useState([
    { cert_id: 'GEC-WIND-DEMO-01', mwh: 10400 },
    { cert_id: 'GEC-PV-DEMO-02', mwh: 6250 },
  ])
  const [retireRows, setRetireRows] = useState([
    { cert_id: 'GEC-WIND-DEMO-01', tenant: '租户A·在线推理', mwh: 10380 },
    { cert_id: 'GEC-PV-DEMO-02', tenant: '租户B·离线训练', mwh: 6230 },
  ])
  const [claimRows, setClaimRows] = useState([
    { tenant: '租户A·在线推理', wanKwh: 1038 },
    { tenant: '租户B·离线训练', wanKwh: 623 },
    { tenant: '租户C·渲染批处理', wanKwh: 415.2 },
  ])
  const [res, setRes] = useState<GreenCertLedger | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const upd = <T extends Record<string, string | number>>(rows: T[], i: number, k: keyof T, v: string, set: (r: T[]) => void) =>
    set(rows.map((r, j) => (j === i ? { ...r, [k]: k === 'mwh' || k === 'wanKwh' ? Number(v) : v } : r)))
  const run = async (demo: boolean) => {
    setBusy(true); setErr(null)
    try {
      if (demo) { setRes(await electricityApi.greenCertDemo()); return }
      setRes(await electricityApi.greenCertLedger({
        purchases: buyRows.map(r => ({ cert_id: r.cert_id, volume_mwh: r.mwh })),
        retirements: retireRows.map(r => ({ cert_id: r.cert_id, tenant: r.tenant, volume_mwh: r.mwh })),
        claims: Object.fromEntries(claimRows.map(r => [r.tenant, r.wanKwh * 10000])),
      }))
    } catch (e) { setErr(String(e)) } finally { setBusy(false) }
  }
  const t = res?.totals
  const cov = res?.coverage
  return (
    <Card>
      <h3><Award size={16} /> 绿证台账 · 买入→持有→核销，申报绿电必须有已核销证书（1张=1000kWh，一证一核销）
        <span style={{ fontSize: 11, color: 'var(--muted)', fontWeight: 400, marginLeft: 8 }}>发改能源〔2023〕1044号</span>
      </h3>
      <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', fontSize: 12 }}>
        <div>
          <b>买入批次（MWh）</b>
          {buyRows.map((r, i) => (
            <div key={i} style={{ display: 'flex', gap: 4, margin: '3px 0' }}>
              <input value={r.cert_id} onChange={e => upd(buyRows, i, 'cert_id', e.target.value, setBuyRows)} style={{ width: 170, padding: 3 }} />
              <input type="number" value={r.mwh} onChange={e => upd(buyRows, i, 'mwh', e.target.value, setBuyRows)} style={{ width: 90, padding: 3 }} />
            </div>
          ))}
        </div>
        <div>
          <b>核销记录（证书→租户，MWh）</b>
          {retireRows.map((r, i) => (
            <div key={i} style={{ display: 'flex', gap: 4, margin: '3px 0' }}>
              <input value={r.cert_id} onChange={e => upd(retireRows, i, 'cert_id', e.target.value, setRetireRows)} style={{ width: 160, padding: 3 }} />
              <input value={r.tenant} onChange={e => upd(retireRows, i, 'tenant', e.target.value, setRetireRows)} style={{ width: 130, padding: 3 }} />
              <input type="number" value={r.mwh} onChange={e => upd(retireRows, i, 'mwh', e.target.value, setRetireRows)} style={{ width: 80, padding: 3 }} />
            </div>
          ))}
        </div>
        <div>
          <b>租户申报绿电（万kWh）</b>
          {claimRows.map((r, i) => (
            <div key={i} style={{ display: 'flex', gap: 4, margin: '3px 0' }}>
              <input value={r.tenant} onChange={e => upd(claimRows, i, 'tenant', e.target.value, setClaimRows)} style={{ width: 140, padding: 3 }} />
              <input type="number" value={r.wanKwh} onChange={e => upd(claimRows, i, 'wanKwh', e.target.value, setClaimRows)} style={{ width: 90, padding: 3 }} />
            </div>
          ))}
        </div>
      </div>
      <div style={{ display: 'flex', gap: 10, margin: '8px 0' }}>
        <button className="el-quick-btn" disabled={busy} onClick={() => run(false)}><Award size={14} /> 汇总并核查覆盖</button>
        <button className="el-quick-btn" disabled={busy} onClick={() => run(true)}>公开数据模拟演练</button>
      </div>
      {err && <div style={{ color: 'var(--bad-fg)', fontSize: 12 }}>{err}</div>}
      {res && t && (
        <>
          <div style={{ fontSize: 11.5, color: 'var(--muted)', marginBottom: 6 }}>
            {res.policy_ref}{res.lineage === 'simulated_demo' && <span style={{ color: 'var(--warn-fg)' }}> · ◐ {res.demo_note}</span>}
          </div>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 8 }}>
            {[['累计买入(MWh)', t.purchased_mwh], ['已核销(MWh)', t.retired_mwh], ['持有余额(MWh)', t.held_mwh]].map(([l, v]) => (
              <div key={l as string} style={{ minWidth: 120, padding: '8px 10px', borderRadius: 10,
                background: 'rgba(0,0,0,.03)', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: 11, color: 'var(--muted)' }}>{l}</div>
                <div style={{ fontSize: 16, fontWeight: 600 }}>{v}</div>
              </div>
            ))}
            {cov && (
              <div style={{ minWidth: 130, padding: '8px 10px', borderRadius: 10,
                background: cov.all_covered ? 'rgba(34,197,94,.1)' : 'rgba(239,68,68,.1)' }}>
                <div style={{ fontSize: 11, color: 'var(--muted)' }}>凭证覆盖率</div>
                <div style={{ fontSize: 16, fontWeight: 600, color: cov.all_covered ? 'var(--ok-fg)' : 'var(--bad-fg)' }}>{cov.totals.coverage_pct}%</div>
              </div>
            )}
          </div>
          {cov && (
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }}>
              <thead><tr style={{ textAlign: 'left', color: 'var(--muted)' }}>
                <th style={{ padding: 4 }}>租户</th><th style={{ padding: 4 }}>申报绿电(万kWh)</th>
                <th style={{ padding: 4 }}>已核销证书(万kWh)</th><th style={{ padding: 4 }}>缺口(万kWh)</th>
                <th style={{ padding: 4 }}>覆盖率</th><th style={{ padding: 4 }}>结论</th>
              </tr></thead>
              <tbody>
                {cov.tenants.map(x => (
                  <tr key={x.tenant} style={{ borderTop: '1px solid var(--border)' }}>
                    <td style={{ padding: 4 }}>{x.tenant}</td>
                    <td style={{ padding: 4 }}>{(x.claimed_green_kwh / 10000).toFixed(2)}</td>
                    <td style={{ padding: 4 }}>{(x.retired_cert_kwh / 10000).toFixed(2)}</td>
                    <td style={{ padding: 4 }}>{(x.shortfall_kwh / 10000).toFixed(2)}</td>
                    <td style={{ padding: 4 }}>{x.coverage_pct}%</td>
                    <td style={{ padding: 4, color: x.verdict === 'covered' ? 'var(--ok-fg)' : 'var(--bad-fg)' }}>
                      {x.verdict === 'covered' ? '✓ 可抵扣' : '✗ 缺口不抵扣'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </Card>
  )
}

function GreenTab() {
  const { data, isLoading } = useQuery({ queryKey: ['el-green'], queryFn: electricityApi.green })
  if (isLoading || !data) return <Loading />
  const c = data.compliance
  const holdingData = data.holdings.months.map((m, i) => ({
    month: m, 已签约: data.holdings.signed[i], 目标: data.holdings.target[i],
  }))
  const priorityColor: Record<string, string> = { high: '#ef4444', medium: '#f59e0b', low: '#10b981' }
  return (
    <div className="el-tab">
      <EnergyReviewCard />
      <GreenCertCard />
      <CarbonBillCard />
      <div className="el-stat-grid">
        <StatCard icon={Leaf} label="消纳目标" value={`${c.target}%`} sub="42号令要求" color="#10b981" />
        <StatCard icon={Gauge} label="当前进度" value={`${c.current}%`} sub={`缺口 ${c.gap}pp`} color="#00d4ff" />
        <StatCard icon={AlertTriangle} label="合规状态" value={c.status} sub={`距年底 ${c.days_remaining} 天`} color="#ef4444" />
        <StatCard icon={Battery} label="已签约绿电" value={`${fmt(c.green_volume)} 万kWh`} sub={`目标 ${fmt(c.target_volume)} 万kWh`} color="#8b5cf6" />
      </div>

      <Card>
        <h3><LineIcon size={16} /> 月度绿电持仓 vs 目标（万kWh）</h3>
        <ResponsiveContainer width="100%" height={280}>
          <BarChart data={holdingData}>
            <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
            <XAxis dataKey="month" stroke="var(--muted)" fontSize={12} />
            <YAxis stroke="var(--muted)" fontSize={12} />
            <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 8 }} />
            <Legend />
            <Bar dataKey="已签约" fill="#10b981" radius={[4, 4, 0, 0]} />
            <Bar dataKey="目标" fill="var(--muted)" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </Card>

      <div className="el-grid-2">
        <Card>
          <h3><PlugZap size={16} /> 绿电采购渠道对比</h3>
          <div className="el-channel-list">
            {data.channels.map((ch, i) => (
              <div key={i} className="el-channel">
                <div className="el-channel-head">
                  <span className="el-channel-dot" style={{ background: ch.color }} />
                  <b>{ch.name}</b>
                  <span className="el-channel-price">{ch.energy_price ? `${ch.energy_price} 元/度` : `绿证 ${ch.premium} 元/张`}</span>
                </div>
                <div className="el-channel-meta">
                  <span>溢价：{typeof ch.premium === 'number' && ch.energy_price ? `${ch.premium} 元/度` : '—'}</span>
                  <span>绿证：{ch.cert}</span>
                </div>
                <p>{ch.advantage} · 适用：{ch.scenario}</p>
              </div>
            ))}
          </div>
        </Card>
        <Card>
          <h3><ShieldAlert size={16} /> 合规建议</h3>
          <div className="el-advice-list">
            {data.advice.map((a, i) => (
              <div key={i} className="el-advice" style={{ borderLeftColor: priorityColor[a.priority] }}>
                <b>{a.priority === 'high' ? '紧急' : a.priority === 'medium' ? '重要' : '长期'}</b>
                <p>{a.text}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  )
}

/* ============================ Demand Response ============================ */
function DRTab() {
  const { data, isLoading } = useQuery({ queryKey: ['el-dr'], queryFn: electricityApi.demandResponse })
  if (isLoading || !data) return <Loading />
  const cap = data.capability
  const totalRevenue = data.history.reduce((s, h) => s + h.revenue, 0)
  return (
    <div className="el-tab">
      <div className="el-stat-grid">
        <StatCard icon={PlugZap} label="可申报容量" value={`${cap.capacity} MW`} sub={cap.flexible_load} color="#00d4ff" />
        <StatCard icon={Timer} label="响应速度" value={cap.speed} sub={`持续 ${cap.duration}`} color="#f59e0b" />
        <StatCard icon={CircleDollarSign} label="蒙西日前削峰上限" value="1.50 元/kWh" sub="紧急容量最高 3 元/kWh" color="#10b981" />
        <StatCard icon={TrendingUp} label="近期累计收益" value={`¥${fmtWan(totalRevenue)}`} sub={`${data.history.length} 次响应`} color="#8b5cf6" />
      </div>

      <Card>
        <h3><Radio size={16} /> 各省市需求响应补偿对比</h3>
        <div className="el-table-wrap">
          <table className="el-table">
            <thead><tr><th>省市</th><th>削峰补偿（元/kWh）</th><th>填谷补偿</th><th>响应速度</th><th>状态</th></tr></thead>
            <tbody>
              {data.provinces.map((p, i) => (
                <tr key={i}>
                  <td><b>{p.province}</b></td>
                  <td className="price-up">{p.peak_comp} 元</td>
                  <td>{p.valley_comp ? `${p.valley_comp} 元` : '—'}</td>
                  <td>{p.speed}</td>
                  <td><span className="el-dot-ok" />{p.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <h3><Receipt size={16} /> 历史响应记录</h3>
        <div className="el-table-wrap">
          <table className="el-table">
            <thead><tr><th>日期</th><th>类型</th><th>时段</th><th>容量(MW)</th><th>补偿(元/kWh)</th><th>收益</th></tr></thead>
            <tbody>
              {data.history.map((h, i) => (
                <tr key={i}>
                  <td>{h.date}</td>
                  <td><span className={`el-badge ${h.type === '削峰' ? 'el-badge-red' : 'el-badge-green'}`}>{h.type}</span></td>
                  <td>{h.period}</td>
                  <td>{h.capacity}</td>
                  <td>{h.price}</td>
                  <td className="ok">¥{fmt(h.revenue)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}

/* ============================ Settlement ============================ */
const LINE_STATUS_ZH: Record<string, { zh: string; color: string }> = {
  matched: { zh: '✓ 对上', color: 'var(--ok-fg)' },
  watch: { zh: '留意', color: 'var(--warn-fg)' },
  mismatch: { zh: '差异大', color: 'var(--bad-fg)' },
  awaiting_bill: { zh: '待账单', color: 'var(--warn-fg)' },
  unestimated: { zh: '系统漏估', color: 'var(--warn-fg)' },
  empty: { zh: '未发生', color: 'var(--muted)' },
}

function SettlementReviewCard() {
  const [csv, setCsv] = useState('')
  const [res, setRes] = useState<SettlementReview | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const run = async (fn: () => Promise<SettlementReview>) => {
    setBusy(true); setErr(null)
    try { setRes(await fn()) } catch (e) { setErr(String(e)) } finally { setBusy(false) }
  }
  const downloadTemplate = async () => {
    const t = await electricityApi.settlementTemplate()
    const blob = new Blob(['\ufeff' + t.template_csv], { type: 'text/csv;charset=utf-8' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = 'greengrid_settlement_template.csv'
    a.click()
    URL.revokeObjectURL(a.href)
  }
  const reviewCsv = () => {
    const lines = csv.trim().split(/\r?\n/)
    const body = lines.slice(1).map(line => {
      const p = line.split(',')
      const num = (x?: string) => (x && x.trim() ? Number(x.trim()) : null)
      return {
        category: (p[0] ?? '').trim(), item: (p[2] ?? '').trim(),
        system_estimate_yuan: num(p[3]), bill_amount_yuan: num(p[4]),
      }
    }).filter(r => r.category || r.item)
    if (!body.length) { setErr('没解析到科目行：请粘贴含表头 category,item,... 的CSV文本'); return }
    run(() => electricityApi.settlementReview({ statement: body }))
  }
  const money = (v: number | null | undefined) => v == null ? '—' : v.toLocaleString('zh-CN', { maximumFractionDigits: 0 })
  const verdictColor = res?.verdict === 'fully_reconciled' ? 'var(--ok-fg)'
    : res?.verdict === 'mismatch_found' ? 'var(--bad-fg)' : 'var(--warn-fg)'
  const opt = res?.optimization_review
  const drv = res?.dr_review

  return (
    <Card>
      <h3><BookOpenCheck size={16} /> 真实结算复盘 · 系统事前账 vs 企业电费结算单（缺账单不编金额）
        <span style={{ fontSize: 11, color: 'var(--muted)', fontWeight: 400, marginLeft: 8 }}>
          逐科目对账 + 优化兑现率 + DR到账核对
        </span>
      </h3>
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 8 }}>
        <button className="el-quick-btn" onClick={downloadTemplate}><FileDown size={14} /> 下载账单模板CSV</button>
        <button className="el-quick-btn" disabled={busy} onClick={() => run(electricityApi.settlementDemo)}>
          <BookOpenCheck size={14} /> {busy ? '复盘中...' : '用公开数据模拟演练'}
        </button>
      </div>
      <textarea value={csv} onChange={e => setCsv(e.target.value)} rows={4}
        placeholder="把企业按模板填好的CSV整段粘贴到这里（含表头），再点下方按钮按真实账单复盘"
        style={{ width: '100%', fontFamily: 'monospace', fontSize: 12, padding: 8, boxSizing: 'border-box' }} />
      <div style={{ marginTop: 6 }}>
        <button className="el-quick-btn" disabled={busy || !csv.trim()} onClick={reviewCsv}>
          <Receipt size={14} /> 按粘贴的企业账单复盘
        </button>
      </div>
      {err && <div style={{ color: 'var(--bad-fg)', fontSize: 12, marginTop: 8 }}>{err}</div>}

      {res && (
        <>
          <div style={{ padding: '8px 12px', borderRadius: 10, margin: '10px 0', fontSize: 13,
            background: 'rgba(0,0,0,.03)', borderLeft: `4px solid ${verdictColor}` }}>
            <b style={{ color: verdictColor }}>复盘结论：{res.verdict_zh}</b>
            <span style={{ marginLeft: 8, fontSize: 12 }}>{res.period ?? ''}</span>
            <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 2 }}>
              {res.lineage === 'simulated_demo' ? '◐ ' : '● '}{res.data_note}
            </div>
          </div>

          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 8 }}>
            {[['系统预估合计(元)', res.statement.totals.system_estimate_yuan],
              ['账单实收合计(元)', res.statement.totals.bill_amount_yuan],
              ['共同科目净差(元)', res.statement.totals.common_diff_yuan]].map(([l, v]) => (
              <div key={l as string} style={{ minWidth: 150, padding: '8px 10px', borderRadius: 10,
                background: 'rgba(0,0,0,.03)', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: 11, color: 'var(--muted)' }}>{l}</div>
                <div style={{ fontSize: 16, fontWeight: 600 }}>{money(v as number)}</div>
              </div>
            ))}
          </div>

          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }}>
            <thead>
              <tr style={{ textAlign: 'left', color: 'var(--muted)' }}>
                <th style={{ padding: 4 }}>科目</th><th style={{ padding: 4 }}>系统预估</th>
                <th style={{ padding: 4 }}>账单实收</th><th style={{ padding: 4 }}>差额</th>
                <th style={{ padding: 4 }}>差%</th><th style={{ padding: 4 }}>状态</th>
              </tr>
            </thead>
            <tbody>
              {res.statement.lines.map((l, i) => (
                <tr key={i} style={{ borderTop: '1px solid var(--border)' }}>
                  <td style={{ padding: 4 }}>{l.category_zh} · {l.item}</td>
                  <td style={{ padding: 4 }}>{money(l.system_estimate_yuan)}</td>
                  <td style={{ padding: 4 }}>{money(l.bill_amount_yuan)}</td>
                  <td style={{ padding: 4 }}>{money(l.diff_yuan)}</td>
                  <td style={{ padding: 4 }}>{l.diff_pct == null ? '—' : `${l.diff_pct}%`}</td>
                  <td style={{ padding: 4, color: LINE_STATUS_ZH[l.status]?.color, fontWeight: 600 }}>
                    {LINE_STATUS_ZH[l.status]?.zh ?? l.status}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {opt && (
            <div style={{ marginTop: 8, fontSize: 12.5, padding: 8, borderRadius: 8, background: 'rgba(0,0,0,.025)' }}>
              <b>优化兑现：</b>
              {opt.status === 'awaiting_meter' ? opt.note :
                <>事前预计省 {money(opt.planned_savings_yuan)} 元，计量重算实际省 {money(opt.realized_savings_yuan)} 元，
                  兑现率 <b style={{ color: opt.status === 'realized' ? 'var(--ok-fg)' : 'var(--warn-fg)' }}>{opt.realization_pct}%</b>
                  {opt.energy_check && `；总电量偏差 ${opt.energy_check.diff_pct}%（${opt.energy_check.conserved ? '守恒✓' : '异常，需排查'}）`}
                  <span style={{ color: 'var(--muted)' }}>（{opt.note}）</span></>}
            </div>
          )}
          {drv && (
            <div style={{ marginTop: 6, fontSize: 12.5, padding: 8, borderRadius: 8, background: 'rgba(0,0,0,.025)' }}>
              <b>DR补偿到账：</b>
              {drv.status === 'awaiting_bill' ? drv.note :
                <>核证应得 {money(drv.expected_yuan)} 元，账单到账 {money(drv.bill_yuan)} 元，
                  差 {money(drv.diff_yuan)} 元 · <b>{drv.status === 'matched' ? '一致✓' : '需核查'}</b>
                  <span style={{ color: 'var(--muted)' }}>（{drv.note}）</span></>}
            </div>
          )}
        </>
      )}
    </Card>
  )
}

function SettlementTab() {
  const { data, isLoading } = useQuery({ queryKey: ['el-settlement'], queryFn: electricityApi.settlement })
  if (isLoading || !data) return <Loading />
  const s = data.summary
  const dailyData = data.daily.dates.map((d, i) => ({
    date: d, 电费: data.daily.cost[i], 现货均价: data.daily.spot_price[i],
  }))
  return (
    <div className="el-tab">
      <SettlementReviewCard />
      <div className="el-stat-grid">
        <StatCard icon={CircleDollarSign} label="月度总电费" value={`¥${fmtWan(s.total_cost)}`} sub={`${fmt(s.total_volume / 10000, 0)}万kWh`} color="#00d4ff" />
        <StatCard icon={Gauge} label="度电成本" value={`${s.cost_per_kwh} 元`} sub={`较上月 ${s.change}%`} color="#10b981" />
        <StatCard icon={TrendingDown} label="净优化收益" value={`¥${fmtWan(data.net_benefit)}`} sub="合约对冲+套利+需求响应" color="#8b5cf6" />
        <StatCard icon={AlertTriangle} label="偏差率" value={`${data.deviation.rate}%`} sub={`阈值 ${data.deviation.threshold}%`} color="#f59e0b" />
      </div>

      <div className="el-grid-2">
        <Card>
          <h3><PieIcon size={16} /> 电费构成（万元）</h3>
          <ResponsiveContainer width="100%" height={280}>
            <PieChart>
              <Pie data={data.composition.filter(c => c.value > 0)} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={90} label={(e) => `${String(e.name ?? '').slice(0, 4)} ${String(e.value ?? '')}`}>
                {data.composition.map((c, i) => <Cell key={i} fill={c.color} />)}
              </Pie>
              <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 8 }} />
            </PieChart>
          </ResponsiveContainer>
        </Card>
        <Card>
          <h3><TrendingUp size={16} /> 盈亏归因</h3>
          <div className="el-pnl-list">
            {data.pnl.map((p, i) => (
              <div key={i} className="el-pnl">
                <span>{p.name}</span>
                <b className={p.positive ? 'ok' : 'price-down'}>
                  {p.positive ? '+' : ''}¥{fmtWan(Math.abs(p.value))}
                </b>
                <small>{p.desc}</small>
              </div>
            ))}
            <div className="el-pnl-total">
              <span>净收益合计</span>
              <b className="ok">+¥{fmtWan(data.net_benefit)}</b>
            </div>
          </div>
        </Card>
      </div>

      <Card>
        <h3><LineIcon size={16} /> 8月日清分电费与现货均价</h3>
        <ResponsiveContainer width="100%" height={280}>
          <BarChart data={dailyData}>
            <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
            <XAxis dataKey="date" stroke="var(--muted)" fontSize={11} />
            <YAxis yAxisId="left" stroke="var(--muted)" fontSize={12} />
            <YAxis yAxisId="right" orientation="right" stroke="var(--muted)" fontSize={12} domain={[0.2, 0.6]} />
            <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 8 }} />
            <Legend />
            <Bar yAxisId="left" dataKey="电费" fill="#00d4ff" radius={[4, 4, 0, 0]} />
            <Line yAxisId="right" type="monotone" dataKey="现货均价" stroke="#f59e0b" strokeWidth={2} dot={{ r: 3 }} />
          </BarChart>
        </ResponsiveContainer>
      </Card>

      <Card>
        <h3><AlertTriangle size={16} /> 偏差分析</h3>
        <div className="el-deviation">
          <p><b>原因：</b>{data.deviation.reason}</p>
          <p><b>建议：</b>{data.deviation.suggestion}</p>
          <p><b>最大单日偏差：</b>{data.deviation.max_daily_date} 达 {data.deviation.max_daily_rate}%（偏差费用 ¥{fmt(data.deviation.cost)}）</p>
        </div>
      </Card>
    </div>
  )
}

/* ============================ Feishu ============================ */
type FeishuAgent = {
  key: string; name: string; role: string; icon: string; desc: string; color: string; expertise: string[]
}
type FeishuMessage = {
  id: string; sender: string; sender_type: string; content: string; time: string; agent_key: string | null
}

/* ---- Feishu operations center: real task/doc/ledger/calendar/relay/brief ---- */
type FeishuCreated = { kind: string; id: string | null; url: string | null } | null
type RelayRound = { agent: FeishuAgent; reply: string; source: string }

function FeishuOpsBar() {
  const [busy, setBusy] = useState<string | null>(null)
  const [brief, setBrief] = useState<string | null>(null)
  const [briefMode, setBriefMode] = useState<string>('')
  const [topic, setTopic] = useState('明天日前市场怎么报价，绿电怎么配合？')
  const [picked, setPicked] = useState<string[]>(['trading', 'green'])
  const [rounds, setRounds] = useState<RelayRound[]>([])
  const [groupMsgs, setGroupMsgs] = useState<Array<{ sender_type: string; text: string }>>([])
  const [evTitle, setEvTitle] = useState('日前现货申报截止')
  const [evAt, setEvAt] = useState('')
  const [receipts, setReceipts] = useState<string[]>([])
  const [agents, setAgents] = useState<FeishuAgent[]>([])

  useQuery({
    queryKey: ['ops-agents'],
    queryFn: async () => {
      const r = await fetch('/api/v1/electricity/feishu/agents')
      const d = await r.json()
      setAgents(d.agents ?? [])
      return d
    },
  })

  const note = (mode: string, label: string, created: FeishuCreated) => {
    const tag = mode === 'live' ? '● 真实' : '○ 离线演示'
    const link = created?.url ? `（${label}链接：${created.url}）` : ''
    setReceipts((rs) => [`${tag} ${label}${link}`, ...rs].slice(0, 6))
  }

  const postJson = async (key: string, url: string, body?: unknown) => {
    setBusy(key)
    try {
      const r = await fetch(url, body ? {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      } : { method: 'POST' })
      return await r.json()
    } finally { setBusy(null) }
  }

  const sendBrief = async () => {
    const d = await postJson('brief', '/api/v1/electricity/feishu/morning-brief')
    setBrief(d.brief ?? ''); setBriefMode(d.mode ?? '')
  }
  const sendRelay = async () => {
    if (!topic.trim()) return
    const d = await postJson('relay', '/api/v1/electricity/feishu/relay', {
      question: topic.trim(), agent_keys: picked,
    })
    setRounds(d.rounds ?? [])
  }
  const syncGroup = async () => {
    setBusy('group')
    try {
      const r = await fetch('/api/v1/electricity/feishu/group-messages')
      const d = await r.json()
      setGroupMsgs(d.messages ?? [])
      if (!d.messages?.length) setReceipts((rs) => ['○ 离线演示或群内暂无新消息', ...rs].slice(0, 6))
    } finally { setBusy(null) }
  }
  const sendEvent = async () => {
    if (!evTitle.trim() || !evAt) return
    const startMs = new Date(evAt).getTime()
    const d = await postJson('event', '/api/v1/electricity/feishu/calendar-event', {
      title: evTitle.trim(), start_ms: startMs,
      end_ms: startMs + 30 * 60 * 1000,
      description: 'GreenGrid 算电协同平台自动创建的交易日程',
    })
    note(d.mode ?? 'simulated', '日历日程', d.created ?? null)
  }
  const toggleAgent = (k: string) => setPicked((ps) =>
    ps.includes(k) ? ps.filter((x) => x !== k) : [...ps, k].slice(-3))

  return (
    <Card>
      <h3><Users size={16} /> 飞书协同中心（真实创建，不只是发卡片）</h3>
      <p style={{ fontSize: 12, color: 'var(--muted)', margin: '0 0 12px' }}>
        接通真实飞书后：晨报推到团队群、多位智能体会商汇总、交易截止进飞书日历、结果进多维表台账；未接通时全部自动回退为离线演示，不会报错。
      </p>
      <div className="fs-ops-grid">
        <div className="fs-ops-box">
          <b><Zap size={14} /> 经营晨报</b>
          <small>聚合真实行情/待办/数据接入状态，一键推群</small>
          <button className="btn btn-primary" disabled={busy === 'brief'} onClick={sendBrief}>
            {busy === 'brief' ? '生成中…' : '生成并推送晨报'}
          </button>
          {brief && (
            <pre className="fs-brief">{brief.replace(/\*\*/g, '')}
<span className={briefMode === 'live' ? 'prov-tag prov-tag-public' : 'prov-tag prov-tag-simulated'}>
{briefMode === 'live' ? '● 已推送到真实飞书群' : '○ 离线演示（未推群）'}</span></pre>
          )}
        </div>

        <div className="fs-ops-box">
          <b><Users size={14} /> 多智能体会商</b>
          <small>最多选 3 位专家依次发言，汇总成会商卡片推群</small>
          <div className="fs-agent-pick">
            {agents.map((a) => (
              <button
                key={a.key}
                type="button"
                className={picked.includes(a.key) ? 'on' : ''}
                onClick={() => toggleAgent(a.key)}
                title={a.desc}
              >{a.icon} {a.name}</button>
            ))}
          </div>
          <input value={topic} onChange={(e) => setTopic(e.target.value)} className="fs-ops-input" />
          <button className="btn btn-primary" disabled={busy === 'relay'} onClick={sendRelay}>
            {busy === 'relay' ? '会商中（真实应答约需 30-90 秒）…' : '发起会商'}
          </button>
          {rounds.map((r, i) => (
            <div key={i} className="fs-round">
              <b>{r.agent.icon} {r.agent.name}
                <span className={r.source === 'live' ? 'prov-tag prov-tag-public' : 'prov-tag prov-tag-simulated'}>
                  {r.source === 'live' ? '真实应答' : '内置话术'}</span>
              </b>
              <p>{r.reply}</p>
            </div>
          ))}
        </div>

        <div className="fs-ops-box">
          <b><CalendarClock size={14} /> 交易日程进飞书日历</b>
          <small>把申报截止/交易窗口变成飞书日历提醒</small>
          <input value={evTitle} onChange={(e) => setEvTitle(e.target.value)} className="fs-ops-input" placeholder="日程标题" />
          <input type="datetime-local" value={evAt} onChange={(e) => setEvAt(e.target.value)} className="fs-ops-input" />
          <button className="btn" disabled={busy === 'event'} onClick={sendEvent}>创建日历日程</button>
        </div>

        <div className="fs-ops-box">
          <b><MessageSquare size={14} /> 同步真实群消息</b>
          <small>把飞书团队群最近的消息拉回到系统里</small>
          <button className="btn" disabled={busy === 'group'} onClick={syncGroup}>
            {busy === 'group' ? '拉取中…' : '拉取群内最新消息'}
          </button>
          {groupMsgs.map((m, i) => (
            <div key={i} className="fs-round"><b>{m.sender_type}</b><p>{m.text}</p></div>
          ))}
        </div>
      </div>
      {receipts.length > 0 && (
        <div className="fs-receipts">
          {receipts.map((r, i) => <div key={i} className="fs-receipt"><CheckCircle2 size={13} /> {r}</div>)}
        </div>
      )}
    </Card>
  )
}

const STAGE_DOT: Record<string, string> = {
  ok: '#10b981', warn: '#f59e0b', skipped: '#64748b', fail: '#ef4444', error: '#ef4444',
}
const STAGE_ZH: Record<string, string> = { ok: '完成', warn: '告警', skipped: '跳过', fail: '不通过', error: '错误' }
const METRIC_ZH: Record<string, string> = {
  live_count: '真实数据项', simulated_count: '模拟数据项', domain_count: '数据域',
  load_model: '负荷模型', load_nmae_pct: '负荷归一化误差%', load_day_oos_mae_mw: '当日样本外误差MW',
  green_mode: '绿电模式', green_oos_mae: '绿电样本外误差',
  baseline_cost_yuan: '基准成本元', optimized_cost_yuan: '优化后成本元', savings_yuan: '节省元',
  savings_pct: '节省%', green_share_before_pct: '优化前绿电%', green_share_after_pct: '优化后绿电%',
  shifted_energy_mwh: '迁移电量MWh', points: '点数', period_minutes: '点间隔分钟',
  pass: '通过', warn: '告警', fail: '不通过', verdict: '结论', action_count: '动作数',
}
const ACTION_META_ZH: Record<string, string> = {
  boost_window_text: '放量时段', trim_window_text: '收敛时段', added_flex_mwh: '新增弹性MWh',
  shift_out_text: '错峰移出', shift_in_text: '低价补算', avoided_cost_yuan: '规避成本元',
  price_hi: '高价线', price_lo: '低价线', charge_text: '充电时段', discharge_text: '放电时段',
  charge_avg_price: '充电均价', discharge_avg_price: '放电均价', arbitrage_yuan: '套利元',
  peak_text: '高峰时段', reserve_bid_mw: '预留可调MW', peak_load_mw: '最高负荷MW', power_mw: '储能功率MW',
  green_threshold_hi: '高绿电阈值', green_threshold_lo: '低绿电阈值', avg_green_in_boost: '放量段均绿电',
}

function SpotInboxCard() {
  const [files, setFiles] = useState<SpotFile[]>([])
  const [url, setUrl] = useState('')
  const [cookie, setCookie] = useState('')
  const [showCookie, setShowCookie] = useState(false)
  const [mxKw, setMxKw] = useState('现货')
  const [mxDocs, setMxDocs] = useState<MengxiDoc[]>([])
  const [msg, setMsg] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  async function scan() {
    setBusy(true); setMsg(null)
    try { const r = await electricityApi.spotInbox(); setFiles(r.files) }
    catch (e) { setMsg(String(e)) } finally { setBusy(false) }
  }
  async function fetchUrl() {
    if (!url.trim()) return
    setBusy(true); setMsg(null)
    try {
      const r = await electricityApi.spotFetch(url.trim(), undefined, cookie.trim() || undefined)
      setFiles(r.files); setMsg('已下载并解析')
    }
    catch (e) { setMsg('下载失败：可能被反爬拦截，可展开“带登录态”粘贴本账号 Cookie 再试，或改用文件投放 ' + String(e)) }
    finally { setBusy(false) }
  }
  async function apply(name: string) {
    setBusy(true); setMsg(null)
    try { await electricityApi.spotApply(name); setMsg(`已把 ${name} 载入为当前日前电价（协同优化/自动驾驶选“已载入数据”即用）`) }
    catch (e) { setMsg(String(e)) } finally { setBusy(false) }
  }
  async function mxSearch() {
    setBusy(true); setMsg(null)
    try { const r = await electricityApi.mengxiSearch(mxKw.trim()); setMxDocs(r.documents) }
    catch (e) { setMsg('蒙西公开接口访问失败：' + String(e)) } finally { setBusy(false) }
  }
  async function mxPull(id: string) {
    setBusy(true); setMsg(null)
    try {
      const r = await electricityApi.mengxiPull(id)
      setFiles(r.files); setMsg(`已抓取《${r.title}》${r.saved.length} 个附件，表格已进收件箱`)
    } catch (e) { setMsg('抓取失败（该附件可能需要市场主体登录）：' + String(e)) } finally { setBusy(false) }
  }
  return (
    <Card>
      <h3><DownloadCloud size={16} /> 国内现货日报自动接入（收件箱）</h3>
      <p className="el-hint">
        把交易中心/市场主体账户导出的日报 CSV/Excel 放进 <code>public_data/prices/spot_inbox/</code>，
        点扫描即可自动识别省份、日期、96/24 点并换算单位；也可粘贴文件直链下载。官方网页若有反爬拦截，直链会失败，属正常，改用文件投放。
      </p>
      <div className="ap-controls">
        <button className="el-btn" disabled={busy} onClick={scan}>扫描收件箱</button>
        <input style={{ flex: 1, minWidth: 220 }} placeholder="粘贴日报文件直链 http(s)://…" value={url} onChange={e => setUrl(e.target.value)} />
        <button className="el-btn" disabled={busy || !url.trim()} onClick={fetchUrl}>下载并解析</button>
        <button className="el-btn" onClick={() => setShowCookie(v => !v)}>带登录态(可选)</button>
      </div>
      {showCookie && (
        <input style={{ marginTop: 8 }} placeholder="粘贴本账号登录该网站后的 Cookie 串（只用于访问你有权看的内容，不破解验证码）" value={cookie} onChange={e => setCookie(e.target.value)} />
      )}
      {msg && <div className="ap-pushed">{msg}</div>}
      <div className="spot-list">
        {files.length === 0 && <span className="el-hint">收件箱暂无文件，点“扫描”刷新。</span>}
        {files.map(f => (
          <div key={f.filename} className={'spot-row ' + (f.ok ? 'ok' : 'bad')}>
            <div className="spot-meta">
              <b>{f.filename}</b>
              {f.ok
                ? <span>{f.province ?? '省份未知'} · {f.date ?? '日期未知'} · {f.points}点 · 均{f.avg}元/kWh（{f.min}~{f.max}）· {f.size_kb}KB</span>
                : <span className="spot-err">无法解析：{f.error}</span>}
            </div>
            {f.ok && <button className="el-btn primary" disabled={busy} onClick={() => apply(f.filename)}>载入为电价</button>}
          </div>
        ))}
      </div>
      <div className="mx-public">
        <div className="mx-public-head">
          <b>蒙西官网公开披露（www.imptc.com，免登录自动搜）</b>
          <span className="el-hint">公开区为通知/规则/汇总；每日96点出清曲线需市场主体账号，账号导出后走上面收件箱。</span>
        </div>
        <div className="ap-controls">
          <input style={{ flex: 1, minWidth: 180 }} placeholder="标题关键词，如 现货/日前/披露" value={mxKw} onChange={e => setMxKw(e.target.value)} />
          <button className="el-btn" disabled={busy} onClick={mxSearch}>搜索蒙西公开文件</button>
        </div>
        {mxDocs.map(d => (
          <div key={d.document_id} className="spot-row ok">
            <div className="spot-meta">
              <b>{d.title}</b>
              <span>{d.channel_name} · {d.create_time ?? '时间未知'} · {d.attachments.length}个附件{d.has_spreadsheet ? '（含表格，可直接解析）' : ''}</span>
            </div>
            {d.attachments.length > 0 && <button className="el-btn" disabled={busy} onClick={() => mxPull(d.document_id)}>抓取附件</button>}
          </div>
        ))}
      </div>
    </Card>
  )
}

function AutoPilotTab() {
  const [run, setRun] = useState<AutoRun | null>(null)
  const [busy, setBusy] = useState(false)
  const [date, setDate] = useState('2025-06-21')
  const [priceSource, setPriceSource] = useState<'mengxi' | 'shandong' | 'inbox' | 'registry'>('mengxi')
  const [notify, setNotify] = useState(false)
  const [pushed, setPushed] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const basisName = Object.fromEntries((run?.policy_basis ?? []).map(b => [b.key, b.name]))

  async function doRun() {
    setBusy(true); setErr(null); setPushed(null)
    try {
      const r = await electricityApi.autoRun({ forecast_date: date || undefined, notify, price_source: priceSource })
      setRun(r)
      if (r.pushed) setPushed(r.pushed.mode === 'live' ? `已推送到真实飞书群（${r.pushed.message_id ?? ''}）` : '离线演示：未连接飞书群')
    } catch (e) { setErr(String(e)) } finally { setBusy(false) }
  }
  async function doNotify() {
    if (!run) return
    setBusy(true)
    try {
      const r = await electricityApi.autoNotify(run.run_id)
      setPushed(r.mode === 'live' ? `已推送到真实飞书群（${r.message_id ?? ''}）` : '离线演示：未连接飞书群')
    } catch (e) { setErr(String(e)) } finally { setBusy(false) }
  }

  const chartData = (run?.periods ?? []).map(p => ({
    label: String(p.label),
    电价: Number(p.price),
    优化后总负荷: Number(p.optimized_total_mw),
    基准总负荷: Number(p.baseline_total_mw),
  }))

  return (
    <div className="el-tab">
      <Card>
        <h3><Workflow size={16} /> 算电协同自动驾驶（AutoPilot）</h3>
        <p className="el-hint">
          把原来要逐个页面手动点的「数据接入 → 负荷/绿电联合预测 → 日前优化 → 储能充放 → 安全边界校验 →
          生成执行指令 → 飞书协同」一键串成闭环。所有数字由真实曲线现算，规则依据国家政策与权威论文。
        </p>
        <div className="ap-controls">
          <label>联合预测日期 <input type="date" value={date} onChange={e => setDate(e.target.value)} /></label>
          <label>电价来源
            <select value={priceSource} onChange={e => setPriceSource(e.target.value as 'mengxi' | 'shandong' | 'inbox' | 'registry')}>
              <option value="mengxi">国内·蒙西峰谷分时（官方表，默认）</option>
              <option value="shandong">国内·山东现货日前出清价（非本地区·算法验证）</option>
              <option value="inbox">国内·现货日报收件箱（最新一份）</option>
              <option value="registry">已载入数据（无则内置模拟）</option>
            </select>
          </label>
          <label className="ap-check"><input type="checkbox" checked={notify} onChange={e => setNotify(e.target.checked)} /> 跑完直接推飞书群</label>
          <button className="el-btn primary" disabled={busy} onClick={doRun}>
            {busy ? '正在自动运行…' : '一键运行全流程'}
          </button>
          {run && <button className="el-btn" disabled={busy} onClick={doNotify}>把本次报告推飞书</button>}
        </div>
        {pushed && <div className="ap-pushed">{pushed}</div>}
        {err && <div className="ap-err">{err}</div>}
        {run?.price_source_zh && (
          <div className={'ap-prov ' + (run.price_source === 'registry' ? 'is-sim' : 'is-cn')}>
            本次优化电价来源：{run.price_source_zh}
            {run.price_source === 'registry' && '（模拟曲线仅验证流程，不可作为实际收益）'}
          </div>
        )}
      </Card>
      <SpotInboxCard />

      {run && (
        <>
          <div className="el-stat-grid">
            <StatCard icon={CircleDollarSign} label="优化日省" value={`¥${Number(run.kpis.savings_yuan).toLocaleString()}`} sub={`${run.kpis.savings_pct}%`} color="#10b981" />
            <StatCard icon={Leaf} label="优化后绿电消纳" value={`${run.kpis.green_share_after_pct}%`} sub={`+${run.kpis.green_share_lift_pp} 个百分点`} color="#00d4ff" />
            <StatCard icon={Timer} label="跨时迁移电量" value={`${run.kpis.shifted_energy_mwh} MWh`} sub="可延迟算力挪到低价/高绿电时段" color="#f59e0b" />
            <StatCard icon={ListChecks} label="自动指令" value={`${run.kpis.action_count} 条`} sub={`安全结论：${String(run.kpis.safety_verdict)}`} color="#8b5cf6" />
          </div>

          <Card>
            <h3><ShieldCheck size={16} /> 自动化流水线（逐阶段真实结果）</h3>
            <div className="ap-stages">
              {run.stages.map(st => (
                <div key={st.key} className="ap-stage">
                  <span className="ap-dot" style={{ background: STAGE_DOT[st.status] ?? '#64748b' }} />
                  <div className="ap-stage-body">
                    <b>{st.label}</b>
                    <em>{STAGE_ZH[st.status] ?? st.status}</em>
                    <div className="ap-metrics">
                      {Object.entries(st.metrics ?? {}).map(([k, v]) => (
                        <span key={k}>{METRIC_ZH[k] ?? k}: <b>{v === null || v === undefined || v === '' ? '—' : String(v)}</b></span>
                      ))}
                    </div>
                    {st.detail && <small>{st.detail}</small>}
                  </div>
                </div>
              ))}
            </div>
          </Card>

          <Card>
            <h3><Zap size={16} /> 24 小时自动调度曲线</h3>
            <ResponsiveContainer width="100%" height={280}>
              <AreaChart data={chartData}>
                <defs>
                  <linearGradient id="apLoad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#00d4ff" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#00d4ff" stopOpacity={0.04} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
                <XAxis dataKey="label" stroke="var(--muted)" fontSize={11} interval={2} />
                <YAxis yAxisId="left" stroke="var(--muted)" fontSize={12} />
                <YAxis yAxisId="right" orientation="right" stroke="var(--muted)" fontSize={12} domain={[0, 1]} />
                <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 8 }} />
                <Legend />
                <Area yAxisId="left" type="monotone" dataKey="优化后总负荷" stroke="#00d4ff" fill="url(#apLoad)" strokeWidth={2} />
                <Line yAxisId="left" type="monotone" dataKey="基准总负荷" stroke="#64748b" strokeDasharray="4 4" dot={false} />
                <Line yAxisId="right" type="monotone" dataKey="电价" stroke="#f59e0b" strokeWidth={2} dot={false} />
              </AreaChart>
            </ResponsiveContainer>
          </Card>

          <Card>
            <h3><ListChecks size={16} /> 规则引擎生成的自动执行指令</h3>
            <div className="ap-actions">
              {run.actions.map(a => (
                <div key={a.rule} className="ap-action">
                  <b>{a.title}</b>
                  <p>{a.instruction}</p>
                  <div className="ap-action-meta">
                    {Object.entries(a).filter(([k]) =>
                      !['rule', 'title', 'basis', 'instruction'].includes(k) &&
                      (k.endsWith('_text') || k.endsWith('_mwh') || k.endsWith('_mw') || k.endsWith('_yuan') || k.startsWith('price_') || k.startsWith('green_threshold') || k === 'avg_green_in_boost'))
                      .map(([k, v]) => <span key={k}>{ACTION_META_ZH[k] ?? k}: {String(v)}</span>)}
                  </div>
                  <small>依据：{a.basis.map(b => basisName[b] ?? b).join('；')}</small>
                </div>
              ))}
            </div>
          </Card>

          <Card>
            <h3><BookOpenCheck size={16} /> 为什么这样自动决策（政策与权威论文依据）</h3>
            <div className="ap-basis">
              {run.policy_basis.map(b => (
                <div key={b.key}><b>{b.name}</b><span>{b.point}</span></div>
              ))}
            </div>
          </Card>
        </>
      )}
    </div>
  )
}

function FeishuTab() {
  const [messages, setMessages] = useState<FeishuMessage[]>([])
  const [agents, setAgents] = useState<FeishuAgent[]>([])
  const [input, setInput] = useState('')
  const [activeAgent, setActiveAgent] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [liveMode, setLiveMode] = useState<boolean | null>(null)

  const loadMessages = async () => {
    try {
      const res = await fetch('/api/v1/electricity/feishu/messages')
      const data = await res.json()
      setMessages(data.messages ?? [])
    } catch { /* ignore */ }
  }

  useQuery({
    queryKey: ['el-feishu-agents'],
    queryFn: async () => {
      const [agentsRes, statusRes] = await Promise.all([
        fetch('/api/v1/electricity/feishu/agents'),
        fetch('/api/v1/electricity/feishu/status'),
      ])
      const data = await agentsRes.json()
      setAgents(data.agents ?? [])
      try {
        const status = await statusRes.json()
        setLiveMode(status.mode === 'live')
      } catch { /* ignore */ }
      return data
    },
  })

  useState(() => { loadMessages() })

  const sendQuestion = async (question?: string, agentKey?: string | null) => {
    const q = (question ?? input).trim()
    if (!q || loading) return
    setLoading(true)
    setInput('')
    try {
      const res = await fetch('/api/v1/electricity/feishu/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q, agent_key: agentKey ?? null }),
      })
      const data = await res.json()
      if (data.messages) setMessages(data.messages)
      if (data.agent) setActiveAgent(data.agent.key)
      if (data.source) setLiveMode(data.source === 'live')
    } catch { /* ignore */ }
    setLoading(false)
  }

  const quickQuestions = [
    '今天电价多少？', '绿电缺口怎么补？', '需求响应要不要参与？',
    'PUE怎么优化？', '明天申报策略？', '绿证怎么核销？',
  ]

  return (
    <div className="el-tab">
      <FeishuOpsBar />
      <Card>
        <h3><MessageSquare size={16} /> 算电协同智能体团队（7人）
          {liveMode !== null && (
            <span style={{
              marginLeft: 10, fontSize: 11, fontWeight: 500, padding: '2px 8px', borderRadius: 999,
              color: liveMode ? 'var(--ok-fg)' : 'var(--warn-fg)',
              background: liveMode ? 'rgba(34,197,94,0.12)' : 'rgba(245,158,11,0.14)',
              verticalAlign: 'middle',
            }}>
              {liveMode ? '● 已接通真实飞书智能体（ai数据中心团队群）' : '○ 离线演示模式（内置话术）'}
            </span>
          )}
        </h3>
        <p style={{ fontSize: 12, color: 'var(--muted)', margin: '0 0 14px' }}>点击智能体卡片发起提问，或在下方输入框直接提问（系统自动路由到对应专家）{liveMode ? '；真实应答约需 10-30 秒，问答同步出现在飞书群' : ''}</p>
        <div className="el-agent-grid">
          {agents.map(a => (
            <button
              key={a.key}
              className={`el-agent-card ${activeAgent === a.key ? 'active' : ''}`}
              style={{ '--agent-color': a.color } as CSSProperties}
              onClick={() => { setActiveAgent(a.key); sendQuestion('你好，请介绍一下你的职责', a.key) }}
            >
              <span className="el-agent-icon">{a.icon}</span>
              <div>
                <b>{a.name}</b>
                <span className="el-agent-role" style={{ color: a.color }}>{a.role}</span>
                <small>{a.desc}</small>
              </div>
            </button>
          ))}
        </div>
      </Card>

      <div className="el-grid-2">
        <Card>
          <h3><MessageSquare size={16} /> 群消息</h3>
          <div className="el-chat-stream">
            {messages.map(m => (
              <div key={m.id} className={`el-chat-msg el-chat-${m.sender_type}`}>
                <div className="el-chat-meta">
                  <b>{m.sender}</b><span>{m.time}</span>
                </div>
                <div className="el-chat-bubble">{m.content}</div>
              </div>
            ))}
            {loading && <div className="el-chat-msg el-chat-agent"><div className="el-chat-bubble typing">正在调用飞书智能体，真实应答约需 10-30 秒...</div></div>}
          </div>
          <div className="el-chat-input">
            <input
              type="text"
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={e => { if (e.key === 'Enter') sendQuestion() }}
              placeholder={activeAgent ? `@${agents.find(a => a.key === activeAgent)?.name ?? ''} 提问...` : '输入问题，自动路由到对应智能体...'}
            />
            <button onClick={() => sendQuestion()} disabled={loading}><Send size={15} /> 发送</button>
          </div>
        </Card>

        <Card>
          <h3><Zap size={16} /> 快捷提问</h3>
          <div className="el-quick-list">
            {quickQuestions.map((q, i) => (
              <button key={i} className="el-quick-btn" onClick={() => sendQuestion(q)}>{q}</button>
            ))}
          </div>
          <h3 style={{ marginTop: 18 }}><CheckCircle2 size={16} /> 智能体专业领域</h3>
          <div className="el-expertise-list">
            {agents.map(a => (
              <div key={a.key} className="el-expertise">
                <span className="el-expertise-name" style={{ color: a.color }}>{a.icon} {a.name}</span>
                <div className="el-expertise-tags">
                  {a.expertise.map((e, i) => <span key={i} className="el-expertise-tag">{e}</span>)}
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  )
}

/* ===================== Coordination (batch-1) ===================== */
const DOMAIN_LABEL: Record<string, string> = {
  load_curve: '机房负荷曲线',
  price_curve: '市场电价曲线',
  workload: '算力任务清单',
}

type Provenance = 'enterprise' | 'public' | null | undefined

function ModeBadge({ mode, source }: {
  mode: 'live' | 'simulated'; source?: Provenance
}) {
  const isPublic = mode === 'live' && source === 'public'
  const color = mode === 'simulated' ? 'var(--warn-fg)' : isPublic ? 'var(--info-fg)' : 'var(--ok-fg)'
  const bg = mode === 'simulated'
    ? 'rgba(245,158,11,0.14)'
    : isPublic ? 'rgba(14,165,233,0.14)' : 'rgba(34,197,94,0.12)'
  const text = mode === 'simulated' ? '○ 模拟数据' : isPublic ? '◐ 公开数据' : '● 企业真实'
  return (
    <span style={{
      fontSize: 11, fontWeight: 500, padding: '2px 8px', borderRadius: 999, whiteSpace: 'nowrap',
      color, background: bg,
    }}>
      {text}
    </span>
  )
}

function overallProvenance(status?: DataSourceStatus): Provenance {
  if (!status) return undefined
  const live = status.domains.filter(d => d.mode === 'live')
  if (live.length === 0) return undefined
  return live.every(d => d.source === 'public') ? 'public' : 'enterprise'
}

function DataSourceStrip({ status, onReset }: {
  status?: DataSourceStatus; onReset: (d: string) => void
}) {
  if (!status) return null
  return (
    <Card>
      <h3><Upload size={16} /> 数据源状态（真实 / 模拟双模式）
        <span style={{ marginLeft: 10 }}>
          <ModeBadge mode={status.overall} source={overallProvenance(status)} />
        </span>
        <span style={{ marginLeft: 8, fontSize: 12, color: 'var(--muted)' }}>
          真实 {status.live_count} 项 · 模拟 {status.simulated_count} 项
        </span>
      </h3>
      <div className="el-schedule-list">
        {status.domains.map(d => (
          <div key={d.key} className="el-schedule" style={{ borderLeftColor: d.mode === 'live' ? '#22c55e' : '#f59e0b' }}>
            <div className="el-schedule-head">
              <b>{d.label}</b>
              <span style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                <ModeBadge mode={d.mode} source={d.source} />
                {d.mode === 'live' && (
                  <button className="el-quick-btn" style={{ padding: '2px 8px' }}
                    onClick={() => onReset(d.key)} title="清除导入的数据，恢复模拟">
                    <RotateCcw size={12} /> 恢复模拟
                  </button>
                )}
              </span>
            </div>
            <p>
              {d.mode === 'live'
                ? `已载入 ${d.rows} 行 · ${d.source_file ?? '-'}${d.note ? ` · ${d.note}` : ''} · ${d.updated_at ?? '-'}`
                : '尚未载入，当前使用内置模拟数据；可一键载入公开数据或上传企业 CSV'}
            </p>
          </div>
        ))}
      </div>
    </Card>
  )
}

function ImportRow({ domain, onUploaded }: {
  domain: string; onUploaded: () => void
}) {
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [outcome, setOutcome] = useState<ImportOutcome | null>(null)
  const [error, setError] = useState('')

  const doUpload = async () => {
    if (!file) return
    setBusy(true); setError(''); setOutcome(null)
    try {
      const res = await electricityApi.importCsv(domain, file)
      setOutcome(res)
      if (res.ok) { setFile(null); onUploaded() }
    } catch (e) { setError(e instanceof Error ? e.message : '上传失败') }
    setBusy(false)
  }

  return (
    <div style={{ padding: '10px 0', borderBottom: '1px solid #ffffff10' }}>
      <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <b style={{ minWidth: 96 }}>{DOMAIN_LABEL[domain] ?? domain}</b>
        <a href={templateUrl(domain)} download
          style={{ fontSize: 12, color: '#00d4ff' }}>下载CSV模板</a>
        <input type="file" accept=".csv,text/csv"
          onChange={e => setFile(e.target.files?.[0] ?? null)} />
        <button className="el-quick-btn" disabled={!file || busy} onClick={doUpload}>
          <Upload size={13} /> {busy ? '解析中...' : '上传并切换真实数据'}
        </button>
      </div>
      {outcome && (
        <p style={{ fontSize: 12, margin: '6px 0 0',
          color: outcome.ok ? '#22c55e' : '#f59e0b' }}>
          {outcome.ok
            ? `导入成功：接受 ${outcome.accepted} 行${outcome.skipped ? `，跳过 ${outcome.skipped} 行` : ''}`
            : `导入失败：${outcome.errors.join('；')}`}
          {outcome.warnings.length > 0 && `（提示：${outcome.warnings.join('；')}）`}
        </p>
      )}
      {error && <p style={{ fontSize: 12, color: '#ef4444', margin: '6px 0 0' }}>{error}</p>}
    </div>
  )
}

function WorkloadFlexCard({ data, provenance }: {
  data?: WorkloadFlex; provenance?: Provenance
}) {
  if (!data) return null
  const colors: Record<string, string> = {
    rigid: 'var(--muted)', deferrable_short: '#00d4ff',
    continuous_long: '#8b5cf6', interruptible_long: '#22c55e',
  }
  return (
    <Card>
      <h3><Battery size={16} /> 算力任务柔性画像{' '}
        <ModeBadge mode={data.source} source={provenance} />
      </h3>
      <div className="el-stat-grid">
        <StatCard icon={Zap} label="任务总功率" value={`${fmt(data.total_mw, 2)} MW`} color="#00d4ff" />
        <StatCard icon={TrendingDown} label="可错峰功率" value={`${fmt(data.flexible_mw, 2)} MW`}
          sub={`占比 ${data.flexible_pct}%`} color="#22c55e" />
        <StatCard icon={ShieldAlert} label="刚性功率" value={`${fmt(data.rigid_mw, 2)} MW`} color="var(--muted)" />
        <StatCard icon={MessageSquare} label="任务数量" value={`${data.task_count}`} color="#8b5cf6" />
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 10 }}>
        {data.breakdown.map(b => (
          <div key={b.flex_class}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
              <span>{b.label_zh}（{b.task_count} 个）</span><span>{fmt(b.power_mw, 2)} MW</span>
            </div>
            <div style={{ height: 8, borderRadius: 6, background: '#ffffff10', overflow: 'hidden' }}>
              <div style={{
                height: '100%', width: `${data.total_mw ? 100 * b.power_mw / data.total_mw : 0}%`,
                background: colors[b.flex_class] ?? '#00d4ff',
              }} />
            </div>
          </div>
        ))}
      </div>
      <p style={{ fontSize: 12, color: 'var(--muted)', marginTop: 10 }}>{data.assumption}</p>
    </Card>
  )
}

const numberInput: CSSProperties = {
  width: 64, background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 6,
  color: 'var(--ink)', padding: '3px 6px', fontSize: 12,
}

function PublicDataCard({ onApplied, onGreen }: {
  onApplied: () => void
  onGreen: (curve: GreenCurve | null) => void
}) {
  const { data: manifest } = useQuery({
    queryKey: ['el-public-manifest'], queryFn: electricityApi.publicManifest,
  })
  const { data: tariffOpts } = useQuery({
    queryKey: ['el-tariff-opts'], queryFn: electricityApi.tariffOptions,
  })
  const [voltage, setVoltage] = useState('')
  const [month, setMonth] = useState(4)
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState('')
  const [greenDate, setGreenDate] = useState('2025-06-21')
  const [pvMw, setPvMw] = useState(60)
  const [windMw, setWindMw] = useState(120)
  const [loadMw, setLoadMw] = useState(200)
  const [green, setGreen] = useState<GreenCurve | null>(null)
  const [wlSource, setWlSource] = useState('alibaba_1')
  const [wlDay, setWlDay] = useState(0)
  const [wlMw, setWlMw] = useState(100)
  const [sdDate, setSdDate] = useState('2025-06-21')
  const effVoltage = voltage || tariffOpts?.default_voltage || 'two_220kv'
  const wlOptions = manifest ? Object.entries(manifest.workloads) : []

  const wrap = async (key: string, fn: () => Promise<string>) => {
    setBusy(key); setMsg('')
    try { setMsg(await fn()); onApplied() } catch (e) {
      setMsg('操作失败：' + (e instanceof Error ? e.message : ''))
    }
    setBusy('')
  }

  const blockStyle: CSSProperties = {
    padding: 10, borderRadius: 10, background: 'rgba(14,165,233,0.07)',
    border: '1px solid rgba(14,165,233,0.25)', display: 'flex',
    flexDirection: 'column', gap: 8, flex: '1 1 280px',
  }

  return (
    <Card>
      <h3><PlugZap size={16} /> 一键载入公开数据（不需要企业数据、不需要 API Key）</h3>
      <p style={{ fontSize: 12, color: 'var(--muted)', margin: '0 0 8px' }}>
        数据来自项目 public_data 本地缓存（山东真实现货日前价 / 蒙西官方峰谷电价表 /
        乌兰察布 Open-Meteo 气象 / 阿里·Google 真实集群轨迹），载入后徽标显示「◐ 公开数据」，与企业实测数据明确区分。
      </p>
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
        <div style={blockStyle}>
          <b style={{ fontSize: 13 }}>① 蒙西真实峰谷电价（国内数据）</b>
          <span style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', fontSize: 12 }}>
            电压等级
            <select value={effVoltage} onChange={e => setVoltage(e.target.value)}
              style={{ ...numberInput, width: 150 }}>
              {(tariffOpts?.options ?? []).map(o => (
                <option key={o.key} value={o.key}>{o.label}</option>
              ))}
            </select>
            月份
            <input type="number" min={1} max={12} value={month}
              onChange={e => setMonth(Number(e.target.value))} style={numberInput} />
            <button className="el-quick-btn" disabled={busy === 'tariff'}
              onClick={() => wrap('tariff', async () => {
                const r = await electricityApi.applyTariff(effVoltage, month, 24)
                const prices = r.curve.price_yuan_kwh
                return `已载入蒙西${month}月${r.curve.season}电价（${r.curve.voltage_label}）：`
                  + `峰 ${Math.max(...prices).toFixed(3)}、谷 ${Math.min(...prices).toFixed(3)} 元/kWh`
              })}>
              {busy === 'tariff' ? '载入中...' : '载入电价曲线'}
            </button>
          </span>
          <span style={{ fontSize: 11, color: 'var(--muted)' }}>
            {tariffOpts?.season_rule}
          </span>
        </div>

        <div style={blockStyle}>
          <b style={{ fontSize: 13 }}>①+ 山东现货日前电价（真实出清·非本地区算法验证）</b>
          <span style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', fontSize: 12 }}>
            日期
            <input type="date"
              min={manifest?.shandong_spot_dates?.[0] ?? '2024-01-01'}
              max={manifest?.shandong_spot_dates?.slice(-1)[0] ?? '2026-01-14'}
              value={sdDate}
              onChange={e => setSdDate(e.target.value)} style={{ ...numberInput, width: 140 }} />
            <button className="el-quick-btn" disabled={busy === 'sd'}
              onClick={() => wrap('sd', async () => {
                const r = await electricityApi.applyShandongSpot(sdDate)
                const d = r.day
                return `已载入山东现货 ${sdDate} 日前曲线：日均 ${d.daily_avg_yuan_mwh.toFixed(1)} 元/MWh，`
                  + `峰 ${d.peak_hour}:00=${d.peak_price_yuan_mwh.toFixed(1)}、`
                  + `谷 ${d.trough_hour}:00=${d.trough_price_yuan_mwh.toFixed(1)}`
                  + (d.negative_hours.length ? `，负电价 ${d.negative_hours.length} 小时` : '')
              })}>
              {busy === 'sd' ? '载入中...' : '载入现货日前曲线'}
            </button>
          </span>
          <span style={{ fontSize: 11, color: 'var(--muted)' }}>
            国网山东现货日前出清真实曲线（2024-01~2026-01 共 {manifest?.shandong_spot_dates?.length ?? 0} 天，元/MWh 自动换算元/kWh）；
            午间光伏大发常现负价。属非本地区（蒙西）数据，与蒙西绿电/碳因子搭配仅作算法验证，非企业结算价。
          </span>
        </div>

        <div style={blockStyle}>
          <b style={{ fontSize: 13 }}>② 乌兰察布绿电曲线（风光气象）</b>
          <span style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', fontSize: 12 }}>
            日期
            <input type="date" min="2025-01-01" max="2025-12-31" value={greenDate}
              onChange={e => setGreenDate(e.target.value)} style={{ ...numberInput, width: 130 }} />
            光伏MW
            <input type="number" value={pvMw} min={1}
              onChange={e => setPvMw(Number(e.target.value))} style={numberInput} />
            风电MW
            <input type="number" value={windMw} min={1}
              onChange={e => setWindMw(Number(e.target.value))} style={numberInput} />
            负荷MW
            <input type="number" value={loadMw} min={1}
              onChange={e => setLoadMw(Number(e.target.value))} style={numberInput} />
            <button className="el-quick-btn" disabled={busy === 'green'}
              onClick={() => wrap('green', async () => {
                const c = await electricityApi.greenCurve(greenDate, pvMw, windMw, loadMw)
                setGreen(c); onGreen(c)
                return `乌兰察布 ${greenDate} 日均绿电占比 ${c.avg_green_share_pct}%，已作为优化器绿电输入`
              })}>
              {busy === 'green' ? '计算中...' : '生成绿电曲线'}
            </button>
            {green && (
              <button className="el-quick-btn" onClick={() => { setGreen(null); onGreen(null) }}>
                <RotateCcw size={12} /> 取消绿电
              </button>
            )}
          </span>
          <span style={{ fontSize: 11, color: 'var(--muted)' }}>
            {green ? green.assumptions : '历史再分析数据范围 2025-01-01~2025-12-31；装机为可调假设参数。'}
          </span>
        </div>

        <div style={blockStyle}>
          <b style={{ fontSize: 13 }}>③ 真实集群任务负荷回放</b>
          <span style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', fontSize: 12 }}>
            轨迹
            <select value={wlSource} onChange={e => setWlSource(e.target.value)}
              style={{ ...numberInput, width: 170 }}>
              {wlOptions.map(([key, w]) => (
                <option key={key} value={key} disabled={!w.available}>
                  {w.label}{w.available ? `（${w.days}天）` : '（未下载）'}
                </option>
              ))}
            </select>
            第几天
            <input type="number" value={wlDay} min={0}
              onChange={e => setWlDay(Number(e.target.value))} style={numberInput} />
            满载MW
            <input type="number" value={wlMw} min={1}
              onChange={e => setWlMw(Number(e.target.value))} style={numberInput} />
            <button className="el-quick-btn" disabled={busy === 'wl'}
              onClick={() => wrap('wl', async () => {
                const r = await electricityApi.applyPublicWorkload(wlSource, wlDay, wlMw)
                return `已回放 ${r.day.source_label} 第${wlDay + 1}天负荷（折算 ${wlMw}MW 满载）`
              })}>
              {busy === 'wl' ? '载入中...' : '回放为负荷曲线'}
            </button>
          </span>
          <span style={{ fontSize: 11, color: 'var(--muted)' }}>
            {manifest?.note}
          </span>
        </div>
      </div>
      {msg && <p style={{ fontSize: 12, margin: '8px 0 0', color: '#7dd3fc' }}>{msg}</p>}
    </Card>
  )
}

const MODEL_ZH: Record<string, string> = {
  hour_climatology: '小时气候态（历史同时段均值）',
  blend_lag24_25: '昨日同时25%+气候态75%',
  blend_lag24_50: '昨日同时50%+气候态50%',
  blend_lag24_75: '昨日同时75%+气候态25%',
  lag24_yesterday: '昨日同时',
  lag168_last_week: '上周同时（周周期）',
}

function ForecastCard({ onApplied, onGreen }: {
  onApplied: () => void
  onGreen: (curve: number[] | null, label: string) => void
}) {
  const [date, setDate] = useState('2025-06-21')
  const [source, setSource] = useState('google')
  const [dayIndex, setDayIndex] = useState(200)
  const [clusterMw, setClusterMw] = useState(100)
  const [pvMw, setPvMw] = useState(60)
  const [windMw, setWindMw] = useState(120)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [fc, setFc] = useState<JointForecast | null>(null)

  const run = async () => {
    setBusy(true); setErr('')
    try {
      setFc(await electricityApi.jointForecast(
        { date, source, dayIndex, pvMw, windMw, clusterMw }))
    } catch (e) { setErr('预测失败：' + (e instanceof Error ? e.message : '')) }
    setBusy(false)
  }
  const feed = async () => {
    if (!fc) return
    setBusy(true); setErr('')
    try {
      await electricityApi.applyForecastLoad(source, dayIndex, clusterMw)
      onGreen(fc.green_forecast, `预测绿电·${fc.date}`)
      onApplied()
    } catch (e) { setErr('送入优化器失败：' + (e instanceof Error ? e.message : '')) }
    setBusy(false)
  }

  const chartData = fc?.hours.map((h, i) => ({
    hour: h.slice(0, 2),
    load: fc.load_forecast_mw[i],
    bandLo: fc.load_p10_mw[i] ?? 0,
    band: Math.max(0, (fc.load_p90_mw[i] ?? 0) - (fc.load_p10_mw[i] ?? 0)),
    actual: fc.load_realized_mw?.[i] ?? null,
    green: fc.green_forecast[i],
    gActual: fc.green_realized?.[i] ?? null,
  }))
  const inp: CSSProperties = {
    width: 72, background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 6,
    color: 'var(--ink)', padding: '3px 6px', fontSize: 12,
  }

  return (
    <Card>
      <h3><TrendingUp size={16} /> 日前负荷-绿电联合预测（模型由真实数据回测自动选择）</h3>
      <p style={{ fontSize: 12, color: 'var(--muted)', margin: '0 0 8px' }}>
        不预设模型：系统在目标日之前的真实数据上滚动回测 6 种基线，选误差最小的；
        历史日期同时返回真实值（虚线）当场对照，未来 14 天自动切换数值天气预报。
      </p>
      <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap', fontSize: 12 }}>
        日期<input type="date" value={date} onChange={e => setDate(e.target.value)}
          style={{ ...inp, width: 130 }} />
        轨迹
        <select value={source} onChange={e => setSource(e.target.value)} style={{ ...inp, width: 170 }}>
          <option value="google">Google Borg集群（365天）</option>
          <option value="alibaba_1">阿里集群样本1（371天）</option>
          <option value="alibaba_2">阿里集群样本2（371天）</option>
        </select>
        第几天<input type="number" value={dayIndex} min={7}
          onChange={e => setDayIndex(Number(e.target.value))} style={inp} />
        满载MW<input type="number" value={clusterMw} min={1}
          onChange={e => setClusterMw(Number(e.target.value))} style={inp} />
        光伏MW<input type="number" value={pvMw} min={0}
          onChange={e => setPvMw(Number(e.target.value))} style={inp} />
        风电MW<input type="number" value={windMw} min={0}
          onChange={e => setWindMw(Number(e.target.value))} style={inp} />
        <button className="el-quick-btn" disabled={busy} onClick={run}>
          {busy ? '计算中...' : '生成24小时预测'}
        </button>
        {fc && <button className="el-quick-btn" disabled={busy} onClick={feed}>
          把预测送入优化器
        </button>}
      </div>

      {err && <p style={{ color: '#f87171', fontSize: 12 }}>{err}</p>}

      {fc && (
        <>
          <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', margin: '10px 0', fontSize: 12 }}>
            <span style={{ padding: '4px 10px', borderRadius: 8, background: 'rgba(14,165,233,0.1)' }}>
              负荷模型：<b>{MODEL_ZH[fc.load_model] ?? fc.load_model}</b>，
              回测 nMAE {fc.load_backtest.nmae_pct}%（{fc.load_backtest.eval_points} 个评估点）
              {fc.load_day_oos_mae_mw != null && `；当日样本外 MAE ${fc.load_day_oos_mae_mw}MW`}
            </span>
            <span style={{ padding: '4px 10px', borderRadius: 8, background: 'rgba(52,211,153,0.1)' }}>
              绿电：{fc.green_mode === 'nwp_openmeteo_14d'
                ? '数值天气预报物理转换（准确率上线后滚动校验，不提供未经测算的数字）'
                : `统计模型「${MODEL_ZH[fc.green_model] ?? fc.green_model}」，`
                  + `回测 MAE ${fc.green_backtest?.mae}`
                  + (fc.green_day_oos_mae != null ? `；当日样本外 MAE ${fc.green_day_oos_mae}` : '')}
            </span>
          </div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginBottom: 6 }}>
            负荷预测（MW，浅色带为 P10-P90 经验区间，橙色虚线为当日真实值）
          </div>
          <ResponsiveContainer width="100%" height={210}>
            <AreaChart data={chartData} margin={{ top: 6, right: 16, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.15)" />
              <XAxis dataKey="hour" tick={{ fontSize: 10, fill: 'var(--muted)' }} interval={2} />
              <YAxis tick={{ fontSize: 10, fill: 'var(--muted)' }} width={48} />
              <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', fontSize: 11 }} />
              <Area type="monotone" dataKey="bandLo" stackId="b" stroke="none" fill="transparent"
                isAnimationActive={false} />
              <Area type="monotone" dataKey="band" stackId="b" stroke="none"
                fill="rgba(14,165,233,0.18)" isAnimationActive={false} name="P10-P90区间" />
              <Line type="monotone" dataKey="load" stroke="#0ea5e9" dot={false} name="预测负荷" />
              <Line type="monotone" dataKey="actual" stroke="#f59e0b" dot={false}
                strokeDasharray="4 3" name="真实值" />
            </AreaChart>
          </ResponsiveContainer>
          <div style={{ fontSize: 12, color: 'var(--muted)', margin: '8px 0 6px' }}>
            绿电占比预测（0-1，橙色虚线为当日真实值）
          </div>
          <ResponsiveContainer width="100%" height={190}>
            <LineChart data={chartData} margin={{ top: 6, right: 16, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.15)" />
              <XAxis dataKey="hour" tick={{ fontSize: 10, fill: 'var(--muted)' }} interval={2} />
              <YAxis domain={[0, 1]} tick={{ fontSize: 10, fill: 'var(--muted)' }} width={40} />
              <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', fontSize: 11 }} />
              <Line type="monotone" dataKey="green" stroke="#34d399" dot={false} name="预测绿电占比" />
              <Line type="monotone" dataKey="gActual" stroke="#f59e0b" dot={false}
                strokeDasharray="4 3" name="真实值" />
            </LineChart>
          </ResponsiveContainer>
          <p style={{ fontSize: 11, color: 'var(--muted)', marginTop: 6 }}>{fc.data_lineage}</p>
        </>
      )}
    </Card>
  )
}

function BasisTag({ basis }: { basis: 'data' | 'assumption' }) {
  const data = basis === 'data'
  return (
    <span style={{
      fontSize: 10, padding: '1px 6px', borderRadius: 8, whiteSpace: 'nowrap',
      background: data ? 'rgba(14,165,233,.14)' : 'rgba(245,158,11,.14)',
      color: data ? 'var(--info-fg)' : 'var(--warn-fg)',
    }}>{data ? '实测' : '假设'}</span>
  )
}

function CapabilityCard() {
  const [itMw, setItMw] = useState(100)
  const [coolingRatio, setCoolingRatio] = useState(0.35)
  const [securityRatio, setSecurityRatio] = useState(0.15)
  const [storageMw, setStorageMw] = useState(0)
  const [storageMwh, setStorageMwh] = useState(0)
  const [profile, setProfile] = useState<CapabilityProfile | null>(null)
  const [loading, setLoading] = useState(false)

  const build = async () => {
    setLoading(true)
    try {
      setProfile(await electricityApi.buildCapability({
        itMw, coolingRatio, securityRatio,
        storagePowerMw: storageMw, storageCapacityMwh: storageMwh,
      }))
    } finally { setLoading(false) }
  }
  const numInput = (label: string, value: number, set: (v: number) => void, step = 1, hint = '') => (
    <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 2 }}>
      {label}{hint && <span style={{ color: 'var(--muted)', fontSize: 10 }}>{hint}</span>}
      <input type="number" step={step} value={value}
        onChange={e => set(Number(e.target.value))}
        style={{ width: 110, padding: '4px 6px' }} />
    </label>
  )
  const ov = profile?.site_overview

  return (
    <Card>
      <h3><ShieldAlert size={16} /> 可调能力画像 · 需求响应/虚拟电厂准入自检
        <span style={{ fontSize: 11, color: 'var(--muted)', fontWeight: 400, marginLeft: 8 }}>
          对照 GB/T 44260、蒙西需求侧响应细则；算力块自动取已导入任务清单
        </span>
      </h3>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'flex-end', marginBottom: 10 }}>
        {numInput('IT 负荷 MW', itMw, setItMw)}
        {numInput('制冷/IT 比例', coolingRatio, setCoolingRatio, 0.05, 'PUE1.35≈0.35 / PUE1.2≈0.20')}
        {numInput('保安负荷比例', securityRatio, setSecurityRatio, 0.05, '必须保留不可调')}
        {numInput('储能功率 MW', storageMw, setStorageMw, 1, '没配就填0')}
        {numInput('储能容量 MWh', storageMwh, setStorageMwh, 1)}
        <button className="el-quick-btn" disabled={loading} onClick={build}>
          <Gauge size={14} /> {loading ? '计算中...' : '生成可调能力画像'}
        </button>
      </div>

      {profile && ov && (
        <>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 10 }}>
            {[
              ['总负荷', `${fmt(ov.total_load_mw, 1)} MW`],
              ['保安负荷(不可调)', `${fmt(ov.security_load_mw, 1)} MW`],
              ['可调容量', `${fmt(ov.adjustable_mw, 2)} MW`],
              ['调节深度', `${ov.adjustable_depth_pct}%`],
              ['日等效累计', `${ov.equivalent_daily_hours} h`],
              ['任务清单行数', `${profile.workload_rows}`],
            ].map(([k, v]) => (
              <span key={k} style={{
                fontSize: 12, padding: '6px 10px', borderRadius: 8,
                background: 'rgba(0,0,0,.03)', border: '1px solid var(--border)',
              }}>{k}：<b>{v}</b></span>
            ))}
          </div>

          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12, minWidth: 720 }}>
              <thead>
                <tr style={{ textAlign: 'left', color: 'var(--muted)' }}>
                  <th style={{ padding: 4 }}>资源</th><th style={{ padding: 4 }}>可调MW</th>
                  <th style={{ padding: 4 }}>方向</th><th style={{ padding: 4 }}>响应分级</th>
                  <th style={{ padding: 4 }}>最长持续</th><th style={{ padding: 4 }}>爬坡%/min</th>
                  <th style={{ padding: 4 }}>依据</th><th style={{ padding: 4 }}>SLA 风险</th>
                </tr>
              </thead>
              <tbody>
                {profile.resource_blocks.map(b => (
                  <tr key={b.resource} style={{ borderTop: '1px solid var(--border)' }}>
                    <td style={{ padding: 4 }}>{b.resource}</td>
                    <td style={{ padding: 4 }}><b>{fmt(Number(b.capacity_mw), 2)}</b></td>
                    <td style={{ padding: 4 }}>{b.direction}</td>
                    <td style={{ padding: 4 }}>{b.response_label}</td>
                    <td style={{ padding: 4 }}>{b.max_continuous_hours} h</td>
                    <td style={{ padding: 4 }}>{b.ramp_pct_per_min}</td>
                    <td style={{ padding: 4 }}><BasisTag basis={b.basis} /></td>
                    <td style={{ padding: 4, color: 'var(--muted)' }}>{b.sla_risk}</td>
                  </tr>
                ))}
                {profile.excluded_resources.map(b => (
                  <tr key={b.resource} style={{ borderTop: '1px solid var(--border)', color: 'var(--muted)' }}>
                    <td style={{ padding: 4 }}>{b.resource}</td>
                    <td style={{ padding: 4 }}>—</td>
                    <td style={{ padding: 4 }} colSpan={5}>{b.decision}：{b.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p style={{ fontSize: 11, color: 'var(--muted)', margin: '6px 0' }}>
            响应分级 T1-T6 来自 T/CES 负荷资源排查导则（提前通知执行时间）；
            {profile.resource_blocks.filter(b => b.basis === 'assumption').map(b => b.basis_note).join('；')}
          </p>

          <h4 style={{ margin: '12px 0 6px' }}><CheckCircle2 size={14} /> 真实准入门槛对照</h4>
          {profile.access_checklist.map(c => (
            <div key={c.key} style={{
              display: 'flex', gap: 8, alignItems: 'baseline', fontSize: 12,
              padding: '6px 8px', marginBottom: 4, borderRadius: 8,
              background: c.passed ? 'rgba(34,197,94,.10)' : 'rgba(245,158,11,.12)',
            }}>
              <span style={{ color: c.passed ? 'var(--ok-fg)' : 'var(--warn-fg)' }}>
                {c.passed ? '✓ 达标' : '✗ 暂不达标'}
              </span>
              <b>{c.scene}</b>
              <span style={{ color: 'var(--muted)' }}>门槛：{c.threshold}；你现在：{c.actual}</span>
              <span style={{ color: 'var(--muted)', fontSize: 10 }}>（{c.source}）</span>
              {!c.passed && c.hint && <span style={{ color: 'var(--warn-fg)' }}>{c.hint}</span>}
            </div>
          ))}

          <h4 style={{ margin: '12px 0 6px' }}><FileText size={14} /> 日前邀约申报建议（蒙西流程）</h4>
          <div style={{ fontSize: 12, display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 6 }}>
            <span style={{ padding: '4px 10px', background: 'rgba(0,0,0,.03)', borderRadius: 8 }}>
              日前可报容量：<b>{fmt(profile.bid_suggestion.bid_capacity_mw, 2)} MW</b></span>
            <span style={{ padding: '4px 10px', background: 'rgba(0,0,0,.03)', borderRadius: 8 }}>
              分钟级可响应：<b>{fmt(profile.bid_suggestion.fast_response_mw, 2)} MW</b>（含储能）</span>
            <span style={{ padding: '4px 10px', background: 'rgba(0,0,0,.03)', borderRadius: 8 }}>
              建议单次时长：{profile.bid_suggestion.bid_duration_hours} h</span>
          </div>
          <ol style={{ fontSize: 12, paddingLeft: 18, margin: '4px 0' }}>
            {profile.bid_suggestion.timeline.map(t => <li key={t}>{t}</li>)}
          </ol>
          <p style={{ fontSize: 11, color: 'var(--muted)', margin: '4px 0' }}>
            响应量核算：{profile.bid_suggestion.baseline_method}<br />
            {profile.bid_suggestion.price_band_note}；{profile.bid_suggestion.target_deviation_note}
          </p>

          <h4 style={{ margin: '12px 0 6px' }}><ShieldAlert size={14} /> SLA 安全护栏（真实执行红线）</h4>
          <ul style={{ fontSize: 12, paddingLeft: 18, margin: '4px 0' }}>
            {profile.sla_safeguards.map(x => <li key={x}>{x}</li>)}
          </ul>
          <p style={{ fontSize: 10, color: 'var(--muted)', marginTop: 8 }}>
            依据：{profile.policy_refs.join('；')}。{profile.data_lineage}
          </p>
        </>
      )}
    </Card>
  )
}

const AGENT_ZH: Record<string, string> = {
  policy: '政策研究', green: '绿电开发', efficiency: '能效液冷', trading: '电力交易',
  finance: '融资', compute: '算力调度', compliance: '合规ESG',
}

function SafetyCard() {
  const [sp, setSp] = useState(28)
  const [driftH, setDriftH] = useState(3)
  const [socLo, setSocLo] = useState(10)
  const [socHi, setSocHi] = useState(92)
  const [disMw, setDisMw] = useState(12)
  const [loadMw, setLoadMw] = useState(8)
  const [ratedMw, setRatedMw] = useState(10)
  const [renMw, setRenMw] = useState(50)
  const [gridLoad, setGridLoad] = useState(30)
  const [scPct, setScPct] = useState(55)
  const [drDecl, setDrDecl] = useState(10)
  const [drAct, setDrAct] = useState(10.7)
  const [review, setReview] = useState<SafetyReview | null>(null)
  const [loading, setLoading] = useState(false)

  const fillPreset = (safe: boolean) => {
    if (safe) {
      setSp(24); setDriftH(1.5); setSocLo(40); setSocHi(60); setDisMw(4); setLoadMw(20)
      setRatedMw(10); setRenMw(5); setGridLoad(30); setScPct(75); setDrDecl(10); setDrAct(10.2)
    } else {
      setSp(28); setDriftH(3); setSocLo(10); setSocHi(92); setDisMw(12); setLoadMw(8)
      setRatedMw(10); setRenMw(50); setGridLoad(30); setScPct(55); setDrDecl(10); setDrAct(10.7)
    }
  }

  const run = async () => {
    setLoading(true)
    try {
      const plan = {
        cooling: { setpoint_c: sp, drift_hours: driftH, step_c: sp > 27 ? 0.6 : 0.4 },
        storage: {
          soc_series_pct: [socLo, 50, socHi], charge_mw: [0], discharge_mw: [disMw],
          rated_power_mw: ratedMw, local_load_mw: [loadMw],
        },
        grid: {
          renewable_mw: [renMw], load_mw: [gridLoad], storage_discharge_mw: [0],
          spot_market_continuous: false, annual_self_consumption_pct: scPct,
        },
        electrical: {
          total_load_mw: [100, 120], supply_capacity_mw: 135,
          post_action_load_mw: [25, 24], security_load_mw: 20,
        },
        sla: { baseline_flex_mw: [3, 3, 3], optimized_flex_mw: [2, 4, 3] },
        dr: { declared_mw: drDecl, actual_mw: drAct, sustained_minutes: 60, max_minutes: 120 },
      }
      setReview(await electricityApi.safetyReview(plan))
    } finally { setLoading(false) }
  }

  const num = (label: string, value: number, set: (v: number) => void, step = 1) => (
    <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 2 }}>
      {label}
      <input type="number" step={step} value={value}
        onChange={e => set(Number(e.target.value))} style={{ width: 96, padding: '4px 6px' }} />
    </label>
  )

  const lvColor: Record<string, string> = {
    pass: 'rgba(34,197,94,.10)', warn: 'rgba(245,158,11,.12)', block: 'rgba(234,102,104,.12)',
  }
  const lvText: Record<string, string> = { pass: 'var(--ok-fg)', warn: 'var(--warn-fg)', block: 'var(--bad-fg)' }
  const lvIcon: Record<string, string> = { pass: '✓', warn: '!', block: '✗' }
  const alert = review?.feishu_alert
  const rulesQuery = useQuery({
    queryKey: ['safety-rules'], queryFn: electricityApi.safetyRules, staleTime: 60 * 60 * 1000,
  })
  const ruleBook: SafetyRules | undefined = rulesQuery.data

  return (
    <Card>
      <h3><ShieldCheck size={16} /> 安全边界审查门 · 计划执行前的最后一道闸
        <span style={{ fontSize: 11, color: 'var(--muted)', fontWeight: 400, marginLeft: 8 }}>
          制冷温区/储能SOC/防倒送/保安负荷/SLA/DR考核，硬红线拦截、软约束告警
        </span>
      </h3>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'flex-end', marginBottom: 8 }}>
        {num('制冷设定点°C', sp, setSp, 0.5)}
        {num('回调持续h', driftH, setDriftH, 0.5)}
        {num('SOC最低%', socLo, setSocLo)}
        {num('SOC最高%', socHi, setSocHi)}
        {num('储放MW', disMw, setDisMw)}
        {num('本地负荷MW', loadMw, setLoadMw)}
        {num('PCS额定MW', ratedMw, setRatedMw)}
        {num('新能源MW', renMw, setRenMw)}
        {num('直连负荷MW', gridLoad, setGridLoad)}
        {num('自用比%', scPct, setScPct)}
        {num('DR申报MW', drDecl, setDrDecl)}
        {num('DR实际MW', drAct, setDrAct, 0.1)}
        <button className="el-quick-btn" disabled={loading} onClick={run}>
          <ShieldAlert size={14} /> {loading ? '审查中...' : '审查这份计划'}
        </button>
        <button className="el-quick-btn" onClick={() => fillPreset(false)}>填危险示例</button>
        <button className="el-quick-btn" onClick={() => fillPreset(true)}>填安全示例</button>
      </div>
      <p style={{ fontSize: 11, color: 'var(--muted)', margin: '0 0 8px' }}>
        生活类比：优化器负责“怎么省钱”，这道闸负责“别为了省钱把机房搞宕机”。
        每个判定都带国标/政策出处，不拍脑袋。
      </p>

      {review && (
        <>
          <div style={{
            display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap',
            padding: '10px 12px', borderRadius: 10, marginBottom: 8,
            background: lvColor[review.verdict], color: lvText[review.verdict], fontWeight: 600,
          }}>
            <span style={{ fontSize: 18 }}>{lvIcon[review.verdict]}</span>
            结论：{review.verdict_zh}
            <span style={{ fontWeight: 400, fontSize: 12 }}>
              通过 {review.counts.pass} · 告警 {review.counts.warn} · 拦截 {review.counts.block}
            </span>
          </div>

          {alert && (
            <div style={{
              fontSize: 12, padding: '8px 10px', borderRadius: 8, marginBottom: 8,
              border: '1px dashed var(--border)', background: 'rgba(0,0,0,.02)',
            }}>
              <Bolt size={13} /> <b>飞书闭环钩子：</b>{alert.title}
              <div style={{ color: 'var(--muted)', marginTop: 2 }}>
                {alert.needs_approval
                  ? <>将自动在飞书发起<b>紧急审批卡片</b>，审批人：
                    {alert.suggested_agents.map(a => AGENT_ZH[a] || a).join('、')}；{alert.approval_note}</>
                  : <>以消息卡片<b>知会</b>责任人即可，无需审批；{alert.approval_note}</>}
              </div>
            </div>
          )}

          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12, minWidth: 760 }}>
              <thead>
                <tr style={{ textAlign: 'left', color: 'var(--muted)' }}>
                  <th style={{ padding: 4 }}>结果</th><th style={{ padding: 4 }}>类别</th>
                  <th style={{ padding: 4 }}>红线</th><th style={{ padding: 4 }}>实际值</th>
                  <th style={{ padding: 4 }}>限值</th><th style={{ padding: 4 }}>处置建议/出处</th>
                </tr>
              </thead>
              <tbody>
                {review.checks.map((c, i) => (
                  <tr key={i} style={{ borderTop: '1px solid var(--border)', background: lvColor[c.level] }}>
                    <td style={{ padding: 4, color: lvText[c.level], fontWeight: 600 }}>
                      {lvIcon[c.level]} {c.level === 'pass' ? '通过' : c.level === 'warn' ? '告警' : '拦截'}
                    </td>
                    <td style={{ padding: 4 }}>{c.category_zh}</td>
                    <td style={{ padding: 4 }}>{c.name_zh}{c.severity === 'hard' ? '（硬）' : '（软）'}</td>
                    <td style={{ padding: 4 }}>{c.actual}</td>
                    <td style={{ padding: 4 }}>{c.limit}</td>
                    <td style={{ padding: 4, color: 'var(--muted)' }}>
                      {c.advice}{c.advice ? '；' : ''}{c.source}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      <details style={{ marginTop: 10 }}>
        <summary style={{ fontSize: 12, cursor: 'pointer' }}>
          <ListChecks size={13} /> 红线手册（{ruleBook?.rules.length ?? 18} 条，全部带出处）
        </summary>
        <div style={{ overflowX: 'auto', marginTop: 6 }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11, minWidth: 640 }}>
            <tbody>
              {(ruleBook?.rules ?? []).map(r => (
                <tr key={r.key} style={{ borderTop: '1px solid var(--border)' }}>
                  <td style={{ padding: 3, width: 90 }}>{r.category_zh}</td>
                  <td style={{ padding: 3 }}>{r.name_zh}</td>
                  <td style={{ padding: 3 }}>{r.threshold_desc}</td>
                  <td style={{ padding: 3, color: r.severity === 'hard' ? 'var(--bad-fg)' : 'var(--muted)', width: 60 }}>
                    {r.severity === 'hard' ? '硬红线' : '软约束'}
                  </td>
                  <td style={{ padding: 3, color: 'var(--muted)' }}>{r.source}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </Card>
  )
}

function StorageCard() {
  const [source, setSource] = useState('google')
  const [dayIndex, setDayIndex] = useState(200)
  const [clusterMw, setClusterMw] = useState(100)
  const [powerMw, setPowerMw] = useState(10)
  const [capMwh, setCapMwh] = useState(40)
  const [socInit, setSocInit] = useState(50)
  const [rte, setRte] = useState(0.88)
  const [capDemand, setCapDemand] = useState(75)
  const [demandPrice, setDemandPrice] = useState(38)
  const [plan, setPlan] = useState<StoragePlan | null>(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const run = async () => {
    setLoading(true); setErr(null)
    try {
      const body: Record<string, unknown> = {
        workload_source: source, day_index: dayIndex, cluster_it_mw: clusterMw,
        power_mw: powerMw, capacity_mwh: capMwh, soc_init_pct: socInit, rte, month: 4,
      }
      if (capDemand > 0) body.demand_cap_mw = capDemand
      if (demandPrice > 0) body.demand_charge_yuan_per_kw_month = demandPrice
      setPlan(await electricityApi.storagePlan(body))
    } catch (e) { setErr(String(e)) } finally { setLoading(false) }
  }

  const num = (label: string, value: number, set: (v: number) => void, step = 1) => (
    <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 2 }}>
      {label}
      <input type="number" step={step} value={value}
        onChange={e => set(Number(e.target.value))} style={{ width: 88, padding: '4px 6px' }} />
    </label>
  )
  const yuan = (v: number) => v.toLocaleString('zh-CN', { maximumFractionDigits: 0 })
  const chartData = plan
    ? plan.labels.map((t, i) => ({
        t, load: plan.load_mw[i], grid: plan.grid_load_mw[i], soc: plan.soc_pct[i],
        ch: plan.charge_mw[i], dis: plan.discharge_mw[i],
      }))
    : []
  const sc = plan?.safety_self_check
  const safeKeys = ['soc_within_hard_band', 'soc_within_economic_band', 'power_within_pcs', 'no_backfeed']
  const allSafe = sc ? safeKeys.every(k => sc[k] === true) : false

  return (
    <Card>
      <h3><BatteryCharging size={16} /> 储能充放策略 · 低谷充电、高峰放电，一边赚峰谷价差一边削峰
        <span style={{ fontSize: 11, color: 'var(--muted)', fontWeight: 400, marginLeft: 8 }}>
          价格用蒙西真实峰谷表，SOC 红线与安全门同源；需量保障优先于套利
        </span>
      </h3>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'flex-end', marginBottom: 8 }}>
        <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 2 }}>
          负荷轨迹
          <select value={source} onChange={e => setSource(e.target.value)} style={{ width: 150, padding: '4px 6px' }}>
            <option value="google">Google集群轨迹</option>
            <option value="alibaba_1">阿里集群轨迹1</option>
            <option value="alibaba_2">阿里集群轨迹2</option>
          </select>
        </label>
        {num('第几天', dayIndex, setDayIndex)}
        {num('满载MW', clusterMw, setClusterMw)}
        {num('PCS功率MW', powerMw, setPowerMw)}
        {num('容量MWh', capMwh, setCapMwh)}
        {num('初始SOC%', socInit, setSocInit)}
        {num('综合效率', rte, setRte, 0.01)}
        {num('需量上限MW(0=不管)', capDemand, setCapDemand)}
        {num('需量电价元/kW·月', demandPrice, setDemandPrice)}
        <button className="el-quick-btn" disabled={loading} onClick={run}>
          <BatteryCharging size={14} /> {loading ? '计算中...' : '生成充放计划'}
        </button>
      </div>
      <p style={{ fontSize: 11, color: 'var(--muted)', margin: '0 0 8px' }}>
        生活类比：储能像个“大容量充电宝”——电价便宜的深夜/中午充满，贵的早晚高峰放出来自用，
        少买贵电；同时在负荷冲顶时放电把最大功率压下来，降低两部制电价里的基本电费。
      </p>
      {err && <div style={{ color: 'var(--bad-fg)', fontSize: 12, marginBottom: 8 }}>{err}</div>}

      {plan && (
        <>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 8 }}>
            {[
              ['日峰谷套利(元)', yuan(plan.economics.arbitrage_saving_yuan_day), 'var(--ok-fg)'],
              ['峰值MW', `${plan.economics.baseline_peak_mw}→${plan.economics.storage_peak_mw}`, 'var(--info-fg)'],
              ['削峰MW', plan.economics.peak_drop_mw.toFixed(2), 'var(--info-fg)'],
              ['月基本电费省(元)',
                plan.economics.demand_charge_saving_yuan_month == null
                  ? '需填需量电价' : yuan(plan.economics.demand_charge_saving_yuan_month), 'var(--ok-fg)'],
              ['等效循环/日', plan.throughput.equivalent_cycles_day.toFixed(2), 'var(--purple-fg)'],
              ['初/末SOC%', `${plan.throughput.init_soc_pct}→${plan.throughput.final_soc_pct}`, 'var(--purple-fg)'],
            ].map(([label, val, color]) => (
              <div key={label} style={{
                minWidth: 120, padding: '8px 10px', borderRadius: 10,
                background: 'rgba(0,0,0,.03)', border: '1px solid var(--border)',
              }}>
                <div style={{ fontSize: 11, color: 'var(--muted)' }}>{label}</div>
                <div style={{ fontSize: 17, fontWeight: 600, color }}>{val}</div>
              </div>
            ))}
          </div>

          <div style={{ fontSize: 12, marginBottom: 4, fontWeight: 600 }}>负荷 vs 储能后上网负荷（右轴为 SOC%）</div>
          <ResponsiveContainer width="100%" height={230}>
            <AreaChart data={chartData} margin={{ top: 6, right: 16, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(0,0,0,.08)" />
              <XAxis dataKey="t" interval={2} fontSize={10} />
              <YAxis fontSize={10} />
              <YAxis yAxisId="soc" orientation="right" domain={[0, 100]} fontSize={10} unit="%" />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Area yAxisId="" type="monotone" dataKey="load" name="原始负荷MW" stroke="var(--muted)"
                fill="rgba(156,163,175,.18)" strokeWidth={1.5} />
              <Area yAxisId="" type="monotone" dataKey="grid" name="储能后上网MW" stroke="#0ea5e9"
                fill="rgba(14,165,233,.16)" strokeWidth={2} />
              <Line yAxisId="soc" type="monotone" dataKey="soc" name="SOC%" stroke="#8b5cf6"
                strokeWidth={1.6} dot={false} />
            </AreaChart>
          </ResponsiveContainer>

          <div style={{ fontSize: 12, margin: '8px 0 4px', fontWeight: 600 }}>逐时充电（绿）/ 放电（橙）功率 MW</div>
          <ResponsiveContainer width="100%" height={180}>
            <BarChart data={chartData} margin={{ top: 6, right: 16, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(0,0,0,.08)" />
              <XAxis dataKey="t" interval={2} fontSize={10} />
              <YAxis fontSize={10} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="ch" name="充电MW" fill="#22c55e" />
              <Bar dataKey="dis" name="放电MW" fill="#f59e0b" />
            </BarChart>
          </ResponsiveContainer>

          <div style={{
            fontSize: 12, padding: '8px 10px', borderRadius: 8, marginTop: 8,
            background: allSafe ? 'rgba(34,197,94,.10)' : 'rgba(234,102,104,.10)',
            color: allSafe ? 'var(--ok-fg)' : 'var(--bad-fg)', fontWeight: 600,
          }}>
            安全自检：{allSafe ? '全部满足（SOC在带内、功率不超PCS、不向公网反送）' : '存在越限，请检查参数'}
            <span style={{ fontWeight: 400, marginLeft: 8 }}>
              充 {plan.throughput.charge_mwh}MWh / 放 {plan.throughput.discharge_mwh}MWh，
              {plan.throughput.closed_cycle_balanced ? '日末日初SOC平衡' : `动用初始储能${plan.throughput.initial_storage_draw_mwh}MWh（多日运行需夜间补回）`}
            </span>
          </div>
          <p style={{ fontSize: 11, color: 'var(--muted)', margin: '8px 0 0' }}>
            {plan.assumptions}
            <br />数据口径：{plan.load_lineage ?? plan.data_lineage}
            <br />依据：{plan.policy_refs.join('；')}
          </p>
        </>
      )}
    </Card>
  )
}

function SglsCard() {
  const [source, setSource] = useState('google')
  const [dayIndex, setDayIndex] = useState(200)
  const [clusterMw, setClusterMw] = useState(100)
  const [date, setDate] = useState('2025-06-21')
  const [pvMw, setPvMw] = useState(60)
  const [windMw, setWindMw] = useState(120)
  const [powerMw, setPowerMw] = useState(10)
  const [capMwh, setCapMwh] = useState(40)
  const [allowExport, setAllowExport] = useState(false)
  const [carbon, setCarbon] = useState(0.5857)
  const [res, setRes] = useState<SglsResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const run = async () => {
    setLoading(true); setErr(null)
    try {
      setRes(await electricityApi.sglsBalance({
        workload_source: source, day_index: dayIndex, cluster_it_mw: clusterMw,
        date, pv_mw: pvMw, wind_mw: windMw, power_mw: powerMw, capacity_mwh: capMwh,
        soc_init_pct: 50, allow_export: allowExport,
        grid_carbon_factor_kg_per_kwh: carbon > 0 ? carbon : null,
      }))
    } catch (e) { setErr(String(e)) } finally { setLoading(false) }
  }
  const num = (label: string, value: number, set: (v: number) => void, step = 1) => (
    <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 2 }}>
      {label}
      <input type="number" step={step} value={value}
        onChange={e => set(Number(e.target.value))} style={{ width: 84, padding: '4px 6px' }} />
    </label>
  )
  const b = res?.balance
  const chartData = b ? b.load_mw.map((_, i) => ({
    t: `${String(i).padStart(2, '0')}:00`,
    ren: b.renewable_mw[i], grid: b.grid_import_mw[i], load: b.load_mw[i], soc: b.soc_pct[i],
  })) : []
  const fmt = (v: number) => v.toLocaleString('zh-CN', { maximumFractionDigits: 1 })
  const co2t = (kg: number | null) => (kg == null ? '—' : `${(kg / 1000).toFixed(1)} 吨`)

  return (
    <Card>
      <h3><Network size={16} /> 源网荷储看板 · 绿电先用、储能缓冲、电网兜底，一眼看清能量从哪来到哪去
        <span style={{ fontSize: 11, color: 'var(--muted)', fontWeight: 400, marginLeft: 8 }}>
          逐时能量守恒；同口径对比全部网购/自发自用/余电上网三种方案
        </span>
      </h3>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'flex-end', marginBottom: 8 }}>
        <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 2 }}>
          负荷轨迹
          <select value={source} onChange={e => setSource(e.target.value)} style={{ width: 130, padding: '4px 6px' }}>
            <option value="google">Google集群</option>
            <option value="alibaba_1">阿里集群1</option>
            <option value="alibaba_2">阿里集群2</option>
          </select>
        </label>
        {num('第几天', dayIndex, setDayIndex)}
        {num('满载MW', clusterMw, setClusterMw)}
        <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 2 }}>
          气象日期
          <input type="date" value={date} onChange={e => setDate(e.target.value)} style={{ width: 140, padding: '4px 6px' }} />
        </label>
        {num('光伏MW', pvMw, setPvMw)}
        {num('风电MW', windMw, setWindMw)}
        {num('储功率MW', powerMw, setPowerMw)}
        {num('储容量MWh', capMwh, setCapMwh)}
        {num('电网碳因子', carbon, setCarbon, 0.0001)}
        <label style={{ fontSize: 12, display: 'flex', gap: 4, alignItems: 'center' }}>
          <input type="checkbox" checked={allowExport} onChange={e => setAllowExport(e.target.checked)} />
          允许余电上网(S3)
        </label>
        <button className="el-quick-btn" disabled={loading} onClick={run}>
          <Network size={14} /> {loading ? '计算中...' : '生成平衡看板'}
        </button>
      </div>
      <p style={{ fontSize: 11, color: 'var(--muted)', margin: '0 0 8px' }}>
        生活类比：绿电是“自家屋顶发的电”，优先自己用、用不完先充进“充电宝（储能）”，再多余才考虑上网/弃掉；
        不够用先放储能、最后才向电网买。默认碳因子 0.5857 是西北区域官方值（kgCO2/kWh）。
      </p>
      {err && <div style={{ color: 'var(--bad-fg)', fontSize: 12, marginBottom: 8 }}>{err}</div>}

      {b && res && (
        <>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 8 }}>
            {[
              ['绿电供能占比%', `${b.green_share_of_load_pct}`, 'var(--ok-fg)'],
              ['绿电自发自用率%', `${b.renewable_self_consumption_pct}`, 'var(--ok-fg)'],
              ['网购电量MWh', fmt(b.energy_mwh.grid_import), 'var(--warn-fg)'],
              ['网购峰值MW', b.grid_import_peak_mw.toFixed(1), 'var(--warn-fg)'],
              [allowExport ? '余电外送MWh' : '弃电MWh', fmt(b.energy_mwh.export_or_curtail), 'var(--purple-fg)'],
              ['网购碳排放', co2t(b.grid_co2_kg), 'var(--ink)'],
            ].map(([label, val, color]) => (
              <div key={label} style={{
                minWidth: 118, padding: '8px 10px', borderRadius: 10,
                background: 'rgba(0,0,0,.03)', border: '1px solid var(--border)',
              }}>
                <div style={{ fontSize: 11, color: 'var(--muted)' }}>{label}</div>
                <div style={{ fontSize: 17, fontWeight: 600, color }}>{val}</div>
              </div>
            ))}
            <div style={{
              padding: '8px 10px', borderRadius: 10, fontSize: 12, alignSelf: 'center', fontWeight: 600,
              background: b.conservation_check.balanced ? 'rgba(34,197,94,.10)' : 'rgba(234,102,104,.10)',
              color: b.conservation_check.balanced ? 'var(--ok-fg)' : 'var(--bad-fg)',
            }}>
              能量守恒校验：{b.conservation_check.balanced ? '✓ 两条电量账都对平' : '✗ 未对平'}
            </div>
          </div>

          <div style={{ fontSize: 12, marginBottom: 4, fontWeight: 600 }}>24h 能量流：绿电出力 / 网购 / 负荷（右轴 SOC%）</div>
          <ResponsiveContainer width="100%" height={240}>
            <AreaChart data={chartData} margin={{ top: 6, right: 16, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(0,0,0,.08)" />
              <XAxis dataKey="t" interval={2} fontSize={10} />
              <YAxis fontSize={10} />
              <YAxis yAxisId="soc" orientation="right" domain={[0, 100]} fontSize={10} unit="%" />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Area yAxisId="" type="monotone" dataKey="ren" name="绿电出力MW" stroke="#22c55e"
                fill="rgba(34,197,94,.18)" strokeWidth={1.6} />
              <Area yAxisId="" type="monotone" dataKey="grid" name="电网购买MW" stroke="#f59e0b"
                fill="rgba(245,158,11,.16)" strokeWidth={1.6} />
              <Line yAxisId="" type="monotone" dataKey="load" name="负荷MW" stroke="var(--muted)" strokeWidth={2} dot={false} />
              <Line yAxisId="soc" type="monotone" dataKey="soc" name="储能SOC%" stroke="#8b5cf6" dot={false} strokeWidth={1.4} />
            </AreaChart>
          </ResponsiveContainer>

          <div style={{ fontSize: 12, margin: '10px 0 4px', fontWeight: 600 }}>三种供电方案同口径对比（负荷与风光资源完全相同）</div>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
            <thead>
              <tr style={{ background: 'rgba(0,0,0,.04)', textAlign: 'right' }}>
                <th style={{ textAlign: 'left', padding: '6px 8px' }}>方案</th>
                <th style={{ padding: '6px 8px' }}>网购MWh</th>
                <th style={{ padding: '6px 8px' }}>网购峰值MW</th>
                <th style={{ padding: '6px 8px' }}>绿电占比%</th>
                <th style={{ padding: '6px 8px' }}>自用率%</th>
                <th style={{ padding: '6px 8px' }}>弃/外送MWh</th>
                <th style={{ padding: '6px 8px' }}>网购碳排</th>
              </tr>
            </thead>
            <tbody>
              {res.scenarios.map(sc => (
                <tr key={sc.key} style={{ borderBottom: '1px solid var(--border)', textAlign: 'right' }}>
                  <td style={{ textAlign: 'left', padding: '6px 8px' }}>{sc.label}</td>
                  <td style={{ padding: '6px 8px' }}>{fmt(sc.grid_import_mwh)}</td>
                  <td style={{ padding: '6px 8px' }}>{sc.grid_import_peak_mw.toFixed(1)}</td>
                  <td style={{ padding: '6px 8px', color: 'var(--ok-fg)', fontWeight: 600 }}>{sc.green_share_of_load_pct}</td>
                  <td style={{ padding: '6px 8px' }}>{sc.renewable_self_consumption_pct}</td>
                  <td style={{ padding: '6px 8px' }}>{fmt(sc.export_or_curtail_mwh)}</td>
                  <td style={{ padding: '6px 8px' }}>{co2t(sc.grid_co2_kg)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p style={{ fontSize: 11, color: 'var(--muted)', margin: '8px 0 0' }}>{res.scenario_note}</p>
        </>
      )}
    </Card>
  )
}

function DrWorkbenchCard() {
  const [startH, setStartH] = useState(18)
  const [endH, setEndH] = useState(20)
  const [requested, setRequested] = useState(5)
  const [fast, setFast] = useState(false)
  const [dayIndex, setDayIndex] = useState(200)
  const [baseDays, setBaseDays] = useState(5)
  const [itMw, setItMw] = useState(100)
  const [price, setPrice] = useState(300)
  const [simPct, setSimPct] = useState(95)
  const [useSim, setUseSim] = useState(true)
  const [res, setRes] = useState<DrCase | null>(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const run = async () => {
    setLoading(true); setErr(null)
    try {
      setRes(await electricityApi.drRun({
        start_hour: startH, end_hour: endH, requested_mw: requested, fast,
        event_day_index: dayIndex, baseline_days: baseDays, it_mw: itMw,
        bid_price_yuan_mwh: price,
        simulated_delivery_pct: useSim ? simPct : null,
      }))
    } catch (e) { setErr(String(e)) } finally { setLoading(false) }
  }
  const num = (label: string, value: number, set: (v: number) => void, step = 1, w = 76) => (
    <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 2 }}>
      {label}
      <input type="number" step={step} value={value} onChange={e => set(Number(e.target.value))}
        style={{ width: w, padding: '4px 6px' }} />
    </label>
  )
  const STAGE_NAME: Record<string, string> = {
    invitation: '1邀约', capability: '2评估', declaration: '3申报',
    dispatch: '4执行', metering: '5核证', settlement: '6结算',
  }
  const gateColor = (g?: string) => g === 'passed' ? 'var(--ok-fg)'
    : g === 'awaiting_data' ? 'var(--warn-fg)' : g === 'blocked' ? 'var(--bad-fg)' : 'var(--muted)'
  const ev = res?.capability_evaluation
  const vs = res?.verification_settlement
  const hourly = vs?.hourly
  const chartData = hourly ? res!.dispatch.baseline_event_mw.map((b, i) => ({
    t: `${startH + i}:00`, base: b, actual: hourly.actual_mw[i], delivered: hourly.delivered_mw[i],
  })) : []
  const decColor = ev?.decision === 'accept' ? 'var(--ok-fg)' : ev?.decision === 'partial' ? 'var(--warn-fg)' : 'var(--bad-fg)'
  const decZh: Record<string, string> = { accept: '可承接', partial: '建议部分承接', reject: '不能承接' }

  return (
    <Card>
      <h3><Workflow size={16} /> VPP/需求响应全链工作台 · 邀约→评估→申报→执行→核证→结算，一环不过关走不到下一环
        <span style={{ fontSize: 11, color: 'var(--muted)', fontWeight: 400, marginLeft: 8 }}>
          基线=事件日前N日同时段均值；没有企业实测曲线时不编执行率和补偿
        </span>
      </h3>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'flex-end', marginBottom: 8 }}>
        {num('开始时', startH, setStartH)}
        {num('结束时', endH, setEndH)}
        {num('邀约MW', requested, setRequested, 0.5)}
        {num('事件日序号', dayIndex, setDayIndex, 1, 90)}
        {num('基线天数', baseDays, setBaseDays)}
        {num('IT负荷MW', itMw, setItMw)}
        {num('补偿元/MWh', price, setPrice, 10)}
        <label style={{ fontSize: 12, display: 'flex', gap: 4, alignItems: 'center' }}>
          <input type="checkbox" checked={fast} onChange={e => setFast(e.target.checked)} /> 分钟级
        </label>
        <label style={{ fontSize: 12, display: 'flex', gap: 4, alignItems: 'center' }}>
          <input type="checkbox" checked={useSim} onChange={e => setUseSim(e.target.checked)} /> 算法验证(模拟执行%)
        </label>
        {useSim && num('执行%', simPct, setSimPct)}
        <button className="el-quick-btn" disabled={loading} onClick={run}>
          <Workflow size={14} /> {loading ? '跑链中...' : '跑一遍全链'}
        </button>
      </div>
      {err && <div style={{ color: 'var(--bad-fg)', fontSize: 12, marginBottom: 8 }}>{err}</div>}

      {res && (
        <>
          {/* 六环节步骤条 */}
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 10 }}>
            {Object.entries(res.stage_gates).map(([k, g]) => (
              <div key={k} style={{
                fontSize: 12, fontWeight: 600, padding: '5px 10px', borderRadius: 8,
                color: gateColor(g), background: 'rgba(0,0,0,.035)', border: '1px solid var(--border)',
              }}>
                {STAGE_NAME[k]} · {g === 'passed' ? '✓过' : g === 'awaiting_data' ? '待实测' : g === 'blocked' ? '拦截' : g}
              </div>
            ))}
          </div>

          {ev && (
            <div style={{ padding: '8px 12px', borderRadius: 10, marginBottom: 8, fontSize: 13,
              background: 'rgba(0,0,0,.03)', borderLeft: `4px solid ${decColor}` }}>
              <b style={{ color: decColor }}>能力评估：{decZh[ev.decision]}</b>
              <span style={{ marginLeft: 8 }}>邀约 {ev.requested_mw}MW / 可申报 {ev.available_mw}MW /
                建议申报 {ev.recommend_declared_mw}MW / 持续 {ev.duration_hours}h（等效可持续 {ev.equivalent_daily_hours}h）</span>
              <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 2 }}>{ev.reasons.join('；')}</div>
            </div>
          )}

          <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', fontSize: 12.5, marginBottom: 8 }}>
            <div><b>申报：</b>{res.declaration.declared_mw}MW × {res.declaration.duration_hours}h @
              {res.declaration.bid_price_yuan_per_mwh}元/MWh（已冻结）</div>
            <div><b>基线时段均值：</b>{res.baseline.baseline_event_avg_mw}MW（{res.baseline.method}）</div>
            <div><b>安全门：</b>{res.dispatch.safety_review.verdict === 'pass'
              ? <span style={{ color: 'var(--ok-fg)' }}>✓ 通过，未破保安负荷 {res.dispatch.security_load_mw}MW</span>
              : <span style={{ color: 'var(--bad-fg)' }}>{res.dispatch.safety_review.verdict}</span>}</div>
          </div>

          <div style={{ fontSize: 12, marginBottom: 6 }}><b>执行分解（压降量分到资源块）：</b>
            {res.dispatch.per_block.filter(b => b.assigned_mw > 0).map(b =>
              `${b.block} ${b.assigned_mw}MW`).join(' + ') || '无可分资源'}
          </div>

          {vs?.status === 'awaiting_meter_data' ? (
            <div style={{ padding: 10, borderRadius: 10, background: 'rgba(245,158,11,.12)',
              color: 'var(--warn-fg)', fontSize: 13 }}>
              计量核证：{vs.note}
            </div>
          ) : vs && (
            <>
              <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 8 }}>
                {[
                  ['执行率%', `${vs.performance_pct}`, vs.meets_performance_floor ? 'var(--ok-fg)' : 'var(--bad-fg)'],
                  ['响应电量MWh', `${vs.delivered_mwh}`, 'var(--ink)'],
                  ['平均偏差%', `${vs.avg_deviation_pct}`, vs.deviation_warning ? 'var(--warn-fg)' : 'var(--ok-fg)'],
                  ['结算补偿元', `${(vs.settlement?.reward_yuan ?? 0).toLocaleString()}`, 'var(--ok-fg)'],
                ].map(([l, v, c]) => (
                  <div key={l} style={{ minWidth: 110, padding: '8px 10px', borderRadius: 10,
                    background: 'rgba(0,0,0,.03)', border: '1px solid var(--border)' }}>
                    <div style={{ fontSize: 11, color: 'var(--muted)' }}>{l}</div>
                    <div style={{ fontSize: 17, fontWeight: 600, color: c as string }}>{v}</div>
                  </div>
                ))}
                <div style={{ fontSize: 11, alignSelf: 'center', color: 'var(--muted)' }}>
                  数据来源：{vs.data_lineage === 'simulated' ? '模拟执行（算法验证，非计量实测）' : '企业实测'}
                </div>
              </div>
              <ResponsiveContainer width="100%" height={210}>
                <LineChart data={chartData} margin={{ top: 6, right: 16, bottom: 0, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(0,0,0,.08)" />
                  <XAxis dataKey="t" fontSize={10} />
                  <YAxis fontSize={10} unit="MW" />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Line type="monotone" dataKey="base" name="基线负荷" stroke="var(--muted)" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="actual" name="实际负荷" stroke="#f59e0b" strokeWidth={2} strokeDasharray="5 3" dot={false} />
                  <Line type="monotone" dataKey="delivered" name="实际压降" stroke="#22c55e" strokeWidth={1.6} dot={false} />
                </LineChart>
              </ResponsiveContainer>
              <p style={{ fontSize: 11, color: 'var(--muted)', margin: '6px 0 0' }}>{vs.settlement?.rule_note}</p>
            </>
          )}
          <p style={{ fontSize: 11, color: 'var(--muted)', margin: '6px 0 0' }}>
            基线来源：{res.baseline_lineage}；依据 {res.policy_refs.join('；')}
          </p>
        </>
      )}
    </Card>
  )
}

// 把后端触发原因键（price:200.0% / load:-7.00MW）翻译成中文人话
function rollingTriggerZh(t: string): string {
  const m = t.match(/^(price|load):?(-?[\d.]+%?|.*)$/)
  if (!m) return t
  const val = m[2]
  if (m[1] === 'price') return `电价偏离${val}`
  return `负荷偏离${val}`
}

function RollingCard() {
  const [res, setRes] = useState<RollingReplay | null>(null)
  const [busy, setBusy] = useState(false)
  const run = async () => {
    setBusy(true)
    try { setRes(await electricityApi.rollingDemo()) } finally { setBusy(false) }
  }
  const c = res?.costs_yuan
  const sv = res?.savings_yuan
  const chartData = res?.series.hours.map((h, i) => ({
    h: `${Math.round(h)}时`,
    自然基线: res.series.flex_baseline_mw[i],
    死守日前: res.series.flex_dayahead_mw[i],
    滚动执行: res.series.flex_rolling_mw[i],
    最新电价: res.series.prices_now[i],
  })) ?? []
  return (
    <Card>
      <h3><RotateCcw size={16} /> 日内滚动优化（触发式：无新信息不折腾）</h3>
      <p style={{ fontSize: 12, color: 'var(--muted)', margin: '4px 0 8px' }}>
        日前计划排好后，当天每 4 小时看一次：只有最新电价/实际负荷出现超阈变化才重算剩余时段，
        已执行时段冻结，每轮过电气安全门。回测 41 天证明：固定分时电价下盲目定时重排 0 胜率，
        所以默认“无触发就持有日前计划”。
      </p>
      <button className="el-quick-btn" disabled={busy} onClick={run}>
        <RotateCcw size={14} /> {busy ? '回放计算中...' : '公开数据历史回放（含价格反转压力情景）'}
      </button>
      {res && (
        <>
          <div className="el-stat-grid" style={{ marginTop: 10 }}>
            <StatCard icon={CircleDollarSign} label="不优化电费" value={`${fmt(c?.no_optimization ?? 0, 0)} 元`} color="var(--muted)" />
            <StatCard icon={CircleDollarSign} label="死守日前计划" value={`${fmt(c?.day_ahead_only ?? 0, 0)} 元`} color="#f59e0b" />
            <StatCard icon={CircleDollarSign} label="触发式滚动" value={`${fmt(c?.intraday_rolling ?? 0, 0)} 元`} color="#00d4ff" />
            <StatCard icon={TrendingDown} label="滚动比死守省" value={`${fmt(sv?.rolling_beats_dayahead ?? 0, 0)} 元`}
              sub={`重算${res.replan_count}次/持有${res.hold_count}次`} color="#22c55e" />
            <StatCard icon={Gauge} label="计划调整电量" value={`${fmt(res.total_adjustment_mwh, 1)} MWh`}
              sub={`负荷预测MAE ${res.rigid_forecast_mae_mw}MW`} color="#8b5cf6" />
            <StatCard icon={ShieldCheck} label="安全门违规" value={`${res.safety_violation_count} 次`}
              sub={`绿电消纳 ${res.green_share_pct.intraday_rolling}%`}
              color={res.safety_violation_count === 0 ? '#22c55e' : '#ef4444'} />
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', margin: '8px 0' }}>
            {res.roll_log.map((l, i) => (
              <span key={i} style={{
                fontSize: 11, padding: '3px 8px', borderRadius: 8,
                background: l.action === 'replan' ? 'rgba(14,165,233,.14)' : 'rgba(148,163,184,.14)',
                color: l.action === 'replan' ? '#7dd3fc' : 'var(--muted)',
              }}>
                {l.at_hour}时 {l.action === 'replan' ? `重算（${l.triggers.map(rollingTriggerZh).join('、')}）调${fmt(l.adjustment_mwh, 1)}MWh` : '持有'}
                {l.safety_verdict !== 'pass' && ' ·安全拦截'}
              </span>
            ))}
          </div>
          <ResponsiveContainer width="100%" height={300}>
            <AreaChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
              <XAxis dataKey="h" stroke="var(--muted)" fontSize={11} interval={3} />
              <YAxis yAxisId="left" stroke="var(--muted)" fontSize={12} />
              <YAxis yAxisId="right" orientation="right" stroke="var(--muted)" fontSize={12} />
              <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 8 }} />
              <Legend />
              <Area yAxisId="left" type="monotone" dataKey="自然基线" stroke="var(--muted)" fill="#64748b20" strokeWidth={1.5} />
              <Area yAxisId="left" type="monotone" dataKey="死守日前" stroke="#f59e0b" fill="transparent" strokeWidth={2} strokeDasharray="5 4" />
              <Area yAxisId="left" type="monotone" dataKey="滚动执行" stroke="#00d4ff" fill="#00d4ff20" strokeWidth={2} />
              <Line yAxisId="right" type="monotone" dataKey="最新电价" stroke="#34d399" strokeWidth={1.5} dot={false} />
            </AreaChart>
          </ResponsiveContainer>
          <p style={{ fontSize: 11, color: 'var(--muted)', margin: '6px 0 0' }}>
            {res.note}；压力情景为机制演示（非真实行情）：13-15点×3、20-22点×0.3。
            回测证据：{String(res.backtest_evidence.days)}天{String(res.backtest_evidence.conclusion)}
          </p>
        </>
      )}
    </Card>
  )
}

function CoordinationTab() {
  const { data: status, refetch } = useQuery({
    queryKey: ['el-datasources'], queryFn: electricityApi.dataSources,
  })
  const { data: workload } = useQuery({
    queryKey: ['el-workload-flex'], queryFn: electricityApi.workload,
  })
  const [result, setResult] = useState<OptimizeResult | null>(null)
  const [running, setRunning] = useState(false)
  const [greenCurve, setGreenCurve] = useState<GreenCurve | null>(null)
  const [greenOverride, setGreenOverride] = useState<number[] | null>(null)
  const [greenLabel, setGreenLabel] = useState('')
  const provenance = overallProvenance(status)

  const runOptimize = async () => {
    setRunning(true)
    try {
      setResult(await electricityApi.optimize(greenCurve?.green_ratio ?? greenOverride ?? undefined))
    } finally { setRunning(false) }
  }
  const resetDomain = async (d: string) => {
    await electricityApi.resetDomain(d)
    refetch()
  }
  const chartData = result?.periods.map(p => ({
    label: p.label,
    优化前: p.baseline_total_mw, 优化后: p.optimized_total_mw, 电价: p.price,
  })) ?? []
  const m = result?.metrics

  return (
    <div className="el-tab">
      <DataSourceStrip status={status} onReset={resetDomain} />
      <PublicDataCard onApplied={() => refetch()} onGreen={(c) => {
        setGreenCurve(c); setGreenOverride(null); setGreenLabel('')
      }} />
      <ForecastCard onApplied={() => refetch()} onGreen={(c, label) => {
        setGreenOverride(c); setGreenLabel(label); setGreenCurve(null)
      }} />
      <RollingCard />
      <CapabilityCard />
      <SafetyCard />
      <StorageCard />
      <SglsCard />
      <DrWorkbenchCard />
      <Card>
        <h3><Upload size={16} /> 导入企业真实数据（CSV，可选）</h3>
        <p style={{ fontSize: 12, color: 'var(--muted)', margin: '0 0 6px' }}>
          按模板整理后上传，支持中文表头；数据仅保存在本机内存，重启清空、不外传。Excel 请“另存为 CSV UTF-8”。
        </p>
        {(['load_curve', 'price_curve', 'workload'] as const).map(d => (
          <ImportRow key={d} domain={d} onUploaded={() => { refetch() }} />
        ))}
      </Card>

      <WorkloadFlexCard data={workload} provenance={provenance} />

      <Card>
        <h3><Zap size={16} /> 日前 96 时段算电协同优化（第一版：规则贪心时移）
          {result && (
            <span style={{ marginLeft: 10 }}>
              <ModeBadge mode={result.source} source={provenance} />
            </span>
          )}
        </h3>
        <div style={{ marginBottom: 12 }}>
          <button className="el-quick-btn" disabled={running} onClick={runOptimize}>
            <Zap size={14} /> {running ? '优化计算中...' : '运行日前优化'}
          </button>
          {greenCurve && (
            <span style={{ marginLeft: 10, fontSize: 12, color: '#38bdf8' }}>
              <Leaf size={12} /> 已挂公开绿电曲线（{greenCurve.date}，日均 {greenCurve.avg_green_share_pct}%）
            </span>
          )}
          {greenOverride && (
            <span style={{ marginLeft: 10, fontSize: 12, color: '#34d399' }}>
              <TrendingUp size={12} /> 已挂{greenLabel}（24时段）
            </span>
          )}
          <span style={{ marginLeft: 10, fontSize: 12, color: 'var(--muted)' }}>
            把可错峰任务从高价/高碳时段搬到低价绿电时段，刚性负荷不动、总用电量不变
          </span>
        </div>
        {m && (
          <>
            <div className="el-stat-grid">
              <StatCard icon={CircleDollarSign} label="优化前日电费" value={`${fmt(m.baseline_cost_yuan, 0)} 元`} color="var(--muted)" />
              <StatCard icon={CircleDollarSign} label="优化后日电费" value={`${fmt(m.optimized_cost_yuan, 0)} 元`} color="#00d4ff" />
              <StatCard icon={TrendingDown} label="每日节省" value={`${fmt(m.savings_yuan, 0)} 元`}
                sub={`降幅 ${m.savings_pct}%`} color="#22c55e" />
              <StatCard icon={Battery} label="削峰" value={`${fmt(m.peak_shaving_mw, 2)} MW`}
                sub={`${fmt(m.peak_before_mw, 1)}→${fmt(m.peak_after_mw, 1)} MW`} color="#f59e0b" />
              <StatCard icon={Clock} label="时移电量" value={`${fmt(m.shifted_energy_mwh, 1)} MWh`} color="#8b5cf6" />
              <StatCard icon={Leaf} label="绿电消纳" value={`${m.green_share_after_pct}%`}
                sub={`优化前 ${m.green_share_before_pct}%`} color="#10b981" />
            </div>
            <ResponsiveContainer width="100%" height={320}>
              <AreaChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
                <XAxis dataKey="label" stroke="var(--muted)" fontSize={11} interval="preserveStartEnd" />
                <YAxis yAxisId="left" stroke="var(--muted)" fontSize={12} />
                <YAxis yAxisId="right" orientation="right" stroke="var(--muted)" fontSize={12} />
                <Tooltip contentStyle={{ background: 'var(--surface-2)', border: '1px solid var(--line)', borderRadius: 8 }} />
                <Legend />
                <Area yAxisId="left" type="monotone" dataKey="优化前" stroke="var(--muted)" fill="#64748b30" strokeWidth={2} />
                <Area yAxisId="left" type="monotone" dataKey="优化后" stroke="#00d4ff" fill="#00d4ff20" strokeWidth={2} />
                <Line yAxisId="right" type="monotone" dataKey="电价" stroke="#f59e0b" strokeWidth={1.5} dot={false} />
              </AreaChart>
            </ResponsiveContainer>
          </>
        )}
      </Card>
    </div>
  )
}

/* ============================ Main Page ============================ */
export function ElectricityPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const urlTab = searchParams.get('tab') as TabKey | null
  const [tab, setTabState] = useState<TabKey>(
    urlTab && TABS.some(t => t.key === urlTab) ? urlTab : 'workbench',
  )
  // 二级菜单点击（URL 变化）时同步内部 Tab
  useEffect(() => {
    if (urlTab && TABS.some(t => t.key === urlTab)) setTabState(urlTab)
  }, [urlTab])
  const setTab = (key: TabKey) => {
    setTabState(key)
    setSearchParams({ tab: key }, { replace: true })
  }
  const { data: dsStatus } = useQuery({
    queryKey: ['el-datasources-header'], queryFn: electricityApi.dataSources,
  })
  const activeTabMeta = TABS.find((t) => t.key === tab) ?? TABS[0]!
  return (
    <main className="page electricity-page">
      <PageHeader
        eyebrow="电力协同"
        title={activeTabMeta.label}
        description={activeTabMeta.desc}
        actions={
          <span style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
            {dsStatus && (
              <span title="在「协同优化」页可上传企业真实 CSV 数据">
                <ModeBadge mode={dsStatus.overall} source={overallProvenance(dsStatus)} />
              </span>
            )}
            <span className="el-provenance">
              {(() => {
                const src = dsStatus ? overallProvenance(dsStatus) : 'simulated'
                if (src === 'enterprise') return '数据基准：企业真实数据（实测/上传 CSV）'
                if (src === 'public') return '数据基准：公开数据（蒙西电价/乌兰察布气象/集群轨迹），其余为模拟'
                return '数据基准：蒙西官方峰谷分时电价，负荷/绿电为模拟（载入公开数据后切换）'
              })()}
            </span>
          </span>
        }
      />
      <div className="el-tabs">
        {TABS.map(t => (
          <button key={t.key} className={`el-tab-btn ${tab === t.key ? 'active' : ''}`} onClick={() => setTab(t.key)}>
            <t.icon size={15} /> {t.label}
          </button>
        ))}
      </div>
      {tab === 'workbench' && <WorkbenchTab />}
      {tab === 'market' && <MarketTab />}
      {tab === 'price' && <PriceTab />}
      {tab === 'load' && <LoadTab />}
      {tab === 'coordination' && <CoordinationTab />}
      {tab === 'strategy' && <StrategyTab />}
      {tab === 'green' && <GreenTab />}
      {tab === 'dr' && <DRTab />}
      {tab === 'settlement' && <SettlementTab />}
      {tab === 'autopilot' && <AutoPilotTab />}
        {tab === 'feishu' && <FeishuTab />}
    </main>
  )
}
