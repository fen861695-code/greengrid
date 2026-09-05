import {
  Activity,
  Brain,
  ClipboardList,
  CloudSun,
  FilePlus2,
  Gauge,
  Leaf,
  Menu,
  Settings,
  ShieldCheck,
  Sparkles,
  X,
  Zap,
} from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'

const navItems = [
  { to: '/', label: '工作台', icon: Gauge, end: true },
  { to: '/electricity', label: '电力交易', icon: Zap, end: false },
  { to: '/chat', label: '智能管家', icon: Sparkles, end: false },
  { to: '/preview', label: '模型试跑', icon: Activity, end: false },
  { to: '/carbon', label: '碳信号', icon: CloudSun, end: false },
  { to: '/orders/new', label: '批量下单', icon: FilePlus2, end: false },
  { to: '/orders', label: '订单', icon: ClipboardList, end: true },
  { to: '/rl-router', label: 'RL 路由器', icon: Brain, end: false },
  { to: '/compliance', label: '合规报告', icon: ShieldCheck, end: false },
  { to: '/settings', label: '设置', icon: Settings, end: false },
]

export function AppLayout() {
  const [open, setOpen] = useState(false)
  return (
    <div className="app-shell">
      <aside className={open ? 'sidebar open' : 'sidebar'}>
        <div className="brand-row">
          <NavLink to="/" className="brand" onClick={() => setOpen(false)}>
            <span className="brand-mark"><Leaf aria-hidden="true" /></span>
            <span><strong>GreenGrid</strong><small>绿色算力电力协同平台</small></span>
          </NavLink>
          <button className="icon-button mobile-only" onClick={() => setOpen(false)} title="关闭菜单">
            <X aria-hidden="true" />
          </button>
        </div>
        <nav aria-label="主导航">
          {navItems.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} onClick={() => setOpen(false)}>
              <Icon aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-boundary">
          <span className="status-dot" />
          <span>本地模式</span>
          <small>价格与电力信号为仿真</small>
        </div>
      </aside>
      {open && <button className="scrim" onClick={() => setOpen(false)} aria-label="关闭菜单" />}
      <div className="content">
        <header className="mobile-header mobile-only">
          <button className="icon-button" onClick={() => setOpen(true)} title="打开菜单">
            <Menu aria-hidden="true" />
          </button>
          <span>GreenGrid</span>
          <span className="status-dot" />
        </header>
        <Outlet />
      </div>
    </div>
  )
}
