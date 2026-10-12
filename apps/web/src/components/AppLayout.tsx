import {
  Activity, Battery, BookOpenCheck, ClipboardList, CloudSun, Cpu, Brain,
  FilePlus2, Gauge, LayoutDashboard, Leaf, LineChart as LineIcon, Menu,
  MessageSquare, Moon, Network, PlugZap, Radio, Receipt, Settings as SettingsIcon,
  ShieldCheck, Sparkles, Sun, TrendingUp, Zap,
} from 'lucide-react'
import { useEffect, useState, type ComponentType } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'

import { feishuApi } from '../api/feishu'
import { FeishuDock } from './FeishuDock'

type SubItem = { to: string; search?: string; tab?: string; label: string; icon: ComponentType<{ size?: number | string }>; badge?: string }
type SubGroup = { title: string; items: SubItem[] }
type Module = {
  key: string
  label: string
  to: string
  icon: ComponentType<{ size?: number | string }>
  match: (path: string) => boolean
  groups: SubGroup[]
}

const MODULES: Module[] = [
  {
    key: 'dashboard', label: '驾驶舱', to: '/', icon: LayoutDashboard,
    match: (p) => p === '/',
    groups: [{ title: '总览', items: [{ to: '/', label: '经营总览', icon: Gauge }] }],
  },
  {
    key: 'compute', label: '算力运营', to: '/chat', icon: Cpu,
    match: (p) => ['/chat', '/recommend', '/preview', '/orders', '/carbon', '/rl-router'].some((x) => p === x || p.startsWith(`${x}/`)),
    groups: [
      {
        title: '智能与选型',
        items: [
          { to: '/chat', label: '智能管家', icon: Sparkles },
          { to: '/recommend', label: '智能选型报价', icon: Zap },
          { to: '/preview', label: '模型试跑', icon: Activity },
          { to: '/rl-router', label: 'RL 路由器', icon: Brain },
          { to: '/carbon', label: '碳信号', icon: CloudSun },
        ],
      },
      {
        title: '订单交付',
        items: [
          { to: '/orders/new', label: '批量下单', icon: FilePlus2 },
          { to: '/orders', label: '订单中心', icon: ClipboardList },
        ],
      },
    ],
  },
  {
    key: 'power', label: '电力协同', to: '/electricity', icon: Zap,
    match: (p) => p.startsWith('/electricity'),
    groups: [
      {
        title: '态势感知',
        items: [
          { to: '/electricity', search: '?tab=workbench', tab: 'workbench', label: '交易工作台', icon: Gauge },
          { to: '/electricity', search: '?tab=market', tab: 'market', label: '市场总览', icon: Radio },
          { to: '/electricity', search: '?tab=price', tab: 'price', label: '电价分析', icon: TrendingUp },
        ],
      },
      {
        title: '优化调度（核心）',
        items: [
          { to: '/electricity', search: '?tab=load', tab: 'load', label: '负荷调度', icon: Battery },
          { to: '/electricity', search: '?tab=coordination', tab: 'coordination', label: '协同优化', icon: Zap, badge: '核心' },
          { to: '/electricity', search: '?tab=strategy', tab: 'strategy', label: '交易策略', icon: LineIcon },
        ],
      },
      {
        title: '市场与响应',
        items: [
          { to: '/electricity', search: '?tab=dr', tab: 'dr', label: '需求响应 / VPP', icon: PlugZap },
          { to: '/electricity', search: '?tab=settlement', tab: 'settlement', label: '结算对账', icon: Receipt },
        ],
      },
      {
        title: '绿电与协同',
        items: [
          { to: '/electricity', search: '?tab=green', tab: 'green', label: '绿电合规', icon: Leaf },
          { to: '/electricity', search: '?tab=feishu', tab: 'feishu', label: '飞书联动', icon: MessageSquare },
        ],
      },
    ],
  },
  {
    key: 'compliance', label: '合规治理', to: '/compliance', icon: ShieldCheck,
    match: (p) => p.startsWith('/compliance') || p.startsWith('/passports'),
    groups: [
      {
        title: '对外合规',
        items: [
          { to: '/compliance', label: 'AI 法案合规报告', icon: BookOpenCheck },
          { to: '/orders', label: '内容凭证 C2PA（订单详情进入）', icon: Network },
        ],
      },
    ],
  },
  {
    key: 'settings', label: '系统设置', to: '/settings', icon: SettingsIcon,
    match: (p) => p.startsWith('/settings'),
    groups: [{ title: '配置', items: [{ to: '/settings', label: '云 API 与安全设置', icon: SettingsIcon }] }],
  },
]

function activeModule(path: string): Module {
  return MODULES.find((m) => m.match(path)) ?? MODULES[0]!
}

export function AppLayout() {
  const [mobileOpen, setMobileOpen] = useState(false)
  const location = useLocation()
  const mod = activeModule(location.pathname)
  const currentTab = new URLSearchParams(location.search).get('tab') ?? ''
  const allItems = mod.groups.flatMap((g) => g.items)
  const currentItem =
    allItems.find((it) =>
      it.tab
        ? currentTab === it.tab || (!currentTab && it.tab === 'workbench' && mod.key === 'power')
        : location.pathname === it.to || (it.to !== '/' && location.pathname.startsWith(it.to)),
    ) ?? null
  const feishuStatus = useQuery({ queryKey: ['topbar-feishu'], queryFn: feishuApi.status, refetchInterval: 30_000, retry: false })

  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    try {
      return localStorage.getItem('greengrid-theme') === 'dark' ? 'dark' : 'light'
    } catch {
      return 'light'
    }
  })

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try {
      localStorage.setItem('greengrid-theme', theme)
    } catch {
      /* 隐私模式忽略 */
    }
    const meta = document.querySelector('meta[name="color-scheme"]')
    meta?.setAttribute('content', theme)
  }, [theme])

  useEffect(() => { setMobileOpen(false) }, [location.pathname, location.search])

  return (
    <div className="gg-shell">
      {/* 一级：深色科技图标轨 */}
      <nav className="gg-rail" aria-label="模块导航">
        <NavLink to="/" className="gg-logo" title="GreenGrid">
          <Leaf size={20} />
        </NavLink>
        {MODULES.map((m) => {
          const active = m.key === mod.key
          return (
            <NavLink
              key={m.key}
              to={m.to}
              className={() => `gg-rail-btn${m.key === mod.key ? ' active' : ''}`}
              title={m.label}
            >
              <m.icon size={20} />
              <span>{m.label}</span>
            </NavLink>
          )
        })}
        <div className="gg-rail-sp" />
        <button
          type="button"
          className="gg-theme"
          onClick={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
          title="切换浅色/深色"
        >
          {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
        </button>
      </nav>

      {/* 二级：分组菜单 */}
      <aside className={`gg-sub ${mobileOpen ? 'open' : ''}`}>
        <div className="gg-sub-head">
          <span className="gg-sub-logo-dot" />
          <div>
            <div className="gg-sub-eyebrow">GREENGRID CONSOLE</div>
            <div className="gg-sub-mod">{mod.label}</div>
          </div>
        </div>
        {mod.groups.map((g) => (
          <div className="gg-grp" key={g.title}>
            <div className="gg-grp-title">{g.title}</div>
            {g.items.map((it) => {
              const active = it.tab
                ? currentTab === it.tab || (!currentTab && it.tab === 'workbench' && mod.key === 'power')
                : location.pathname === it.to || (it.to !== '/' && location.pathname.startsWith(it.to))
              return (
                <NavLink
                  key={`${it.to}${it.search ?? ''}-${it.label}`}
                  to={it.search ? { pathname: it.to, search: it.search } : it.to}
                  className={() => `gg-item${active ? ' active' : ''}`}
                  end={it.to === '/'}
                >
                  <it.icon size={16} />
                  <span>{it.label}</span>
                  {it.badge && <em className="gg-item-badge">{it.badge}</em>}
                </NavLink>
              )
            })}
          </div>
        ))}
        <div className="gg-sub-foot">
          <span className="gg-status-dot" />
          <div><b>本地模式</b><small>价格与电力信号为仿真</small></div>
        </div>
      </aside>
      {mobileOpen && <button type="button" className="gg-scrim" onClick={() => setMobileOpen(false)} aria-label="关闭菜单" />}

      {/* 主内容 */}
      <div className="gg-main">
        <div className="gg-topbar">
          <div className="gg-crumb">
            <span className="gg-crumb-mod">{mod.label}</span>
            {currentItem && currentItem.label !== mod.label && (
              <>
                <span className="gg-crumb-sep">/</span>
                <span className="gg-crumb-cur">{currentItem.label}</span>
              </>
            )}
          </div>
          <div className="gg-topbar-right">
            <span className={`gg-fs-state ${feishuStatus.data?.mode === 'live' ? 'live' : 'sim'}`}>
              <i />{feishuStatus.data?.mode === 'live' ? '飞书已接通' : '飞书演示模式'}
            </span>
          </div>
        </div>
        <header className="gg-mobile-bar">
          <button type="button" className="gg-hamburger" onClick={() => setMobileOpen(true)} aria-label="打开菜单">
            <Menu size={19} />
          </button>
          <span className="gg-mobile-title">{mod.label}</span>
        </header>
        <Outlet />
      </div>

      <FeishuDock />
    </div>
  )
}
