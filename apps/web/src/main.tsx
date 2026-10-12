import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter } from 'react-router-dom'

import { App } from './App'
import './styles.css'

// 渲染前先恢复用户上次选择的皮肤，避免首屏闪烁
try {
  if (localStorage.getItem('greengrid-theme') === 'dark') {
    document.documentElement.dataset.theme = 'dark'
  }
} catch {
  /* 忽略 */
}

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 10_000 } },
})

const rootElement = document.getElementById('root')
if (rootElement === null) {
  throw new Error('Missing application root')
}

createRoot(rootElement).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
