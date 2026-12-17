import { useState } from 'react'
import { BrowserRouter, Navigate, NavLink, Route, Routes } from 'react-router-dom'
import { roleName } from './api'
import { AuthProvider, useAuth } from './auth'
import Admin from './pages/Admin'
import Customers from './pages/Customers'
import Login from './pages/Login'
import OrderDetail from './pages/OrderDetail'
import Orders from './pages/Orders'
import Prices from './pages/Prices'
import QuoteDetail from './pages/QuoteDetail'
import QuoteNew from './pages/QuoteNew'
import Quotes from './pages/Quotes'

function Shell() {
  const { user, loading, logout } = useAuth()
  const [open, setOpen] = useState(false)
  if (loading) return <p className="p-6">載入中…</p>
  if (!user) return <Navigate to="/login" replace />
  const links: [string, string][] = [['/quotes', '報價'], ['/quotes/new', '新增報價'], ['/orders', '訂單'], ['/customers', '客戶'], ['/prices', '金屬價格']]
  if (user.role === 'admin') links.push(['/admin', '系統管理'])
  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-10 border-b-2 border-gold bg-primary text-primary-foreground shadow-sm">
        <div className="mx-auto flex max-w-6xl items-center gap-3 px-4 py-2.5">
          <span className="flex items-center gap-2 font-bold tracking-wide">
            <span className="inline-block size-3 rotate-45 rounded-[2px] bg-gold" />金屬報價系統
          </span>
          <button className="ml-auto rounded border border-white/30 px-2 py-1 text-sm md:hidden" onClick={() => setOpen(!open)}>選單</button>
          <nav className={`${open ? 'flex' : 'hidden'} absolute left-0 right-0 top-full flex-col gap-1 bg-primary p-3 shadow-md md:static md:flex md:flex-1 md:flex-row md:items-center md:bg-transparent md:p-0 md:shadow-none`}>
            {links.map(([to, label]) => (
              <NavLink key={to} to={to} end onClick={() => setOpen(false)}
                className={({ isActive }) => `rounded-md px-2.5 py-1 text-sm transition-colors ${isActive ? 'bg-white/15 font-medium text-gold' : 'text-primary-foreground/80 hover:bg-white/10 hover:text-primary-foreground'}`}>{label}</NavLink>
            ))}
            <span className="text-sm text-primary-foreground/70 md:ml-auto md:pl-4">{user.name}({roleName[user.role]})</span>
            <button className="rounded-md border border-white/30 px-3 py-1 text-sm hover:bg-white/10" onClick={logout}>登出</button>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl p-4">
        <Routes>
          <Route path="/quotes" element={<Quotes />} />
          <Route path="/quotes/new" element={<QuoteNew />} />
          <Route path="/quotes/:id" element={<QuoteDetail />} />
          <Route path="/orders" element={<Orders />} />
          <Route path="/orders/:id" element={<OrderDetail />} />
          <Route path="/customers" element={<Customers />} />
          <Route path="/prices" element={<Prices />} />
          <Route path="/admin" element={user.role === 'admin' ? <Admin /> : <Navigate to="/quotes" />} />
          <Route path="*" element={<Navigate to="/quotes" />} />
        </Routes>
      </main>
    </div>
  )
}

export default function App() {
  return (
    <BrowserRouter><AuthProvider>
      <Routes><Route path="/login" element={<Login />} /><Route path="/*" element={<Shell />} /></Routes>
    </AuthProvider></BrowserRouter>
  )
}
