import { Navigate, Route, Routes } from 'react-router-dom'

import { AppLayout } from './components/AppLayout'
import { BatchOrderPage } from './pages/BatchOrderPage'
import { CarbonSignalPage } from './pages/CarbonSignalPage'
import { ChatPage } from './pages/ChatPage'
import { CompliancePage } from './pages/CompliancePage'
import { DashboardPage } from './pages/DashboardPage'
import { OrderDetailPage } from './pages/OrderDetailPage'
import { OrdersPage } from './pages/OrdersPage'
import { PassportPage } from './pages/PassportPage'
import { PreviewPage } from './pages/PreviewPage'
import { ElectricityPage } from './pages/ElectricityPage'
import { RLRouterPage } from './pages/RLRouterPage'
import { SettingsPage } from './pages/SettingsPage'
import { WorkspacePage } from './pages/WorkspacePage'

export function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<DashboardPage />} />
        <Route path="recommend" element={<WorkspacePage />} />
        <Route path="chat" element={<ChatPage />} />
        <Route path="preview" element={<PreviewPage />} />
        <Route path="electricity" element={<ElectricityPage />} />
        <Route path="carbon" element={<CarbonSignalPage />} />
        <Route path="rl-router" element={<RLRouterPage />} />
        <Route path="compliance" element={<CompliancePage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="orders/new" element={<BatchOrderPage />} />
        <Route path="orders" element={<OrdersPage />} />
        <Route path="orders/:id" element={<OrderDetailPage />} />
        <Route path="passports/:id" element={<PassportPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
