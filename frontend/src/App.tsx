import { useState } from 'react'
import { BrowserRouter, Navigate, NavLink, Route, Routes } from 'react-router-dom'
import { api, roleName } from './api'
import { ConfirmProvider } from '@/components/confirm'
import { ChatPanel, type ChatMsg } from '@/components/ChatPanel'
import { NotificationBell } from '@/components/NotificationBell'
import { AuthProvider, useAuth } from './auth'
import Admin from './pages/Admin'
import Customers from './pages/Customers'
import Login from './pages/Login'
import OrderDetail from './pages/OrderDetail'
import OrderNew from './pages/OrderNew'
import Overview from './pages/Overview'
import Orders from './pages/Orders'
import Prices from './pages/Prices'

function recentMessages(all: ChatMsg[]) {
  const recent = all.filter(m => !m.error).slice(-40)
  return recent.slice(recent.findIndex(m => m.role === 'user')).map(m => ({ role: m.role, text: m.text.slice(0, 2000) }))
}

function Shell() {
  const { user, loading, logout } = useAuth()
  const [open, setOpen] = useState(false)
  // 對話視窗:開關存在瀏覽器,訊息放在這一層,換頁不會消失
  const [chatOpen, setChatOpen] = useState(() => localStorage.getItem('mqa_chat_open') === '1')
  const [chat, setChat] = useState<ChatMsg[]>([])
  const toggleChat = (v: boolean) => { setChatOpen(v); localStorage.setItem('mqa_chat_open', v ? '1' : '0') }
  const [chatBusy, setChatBusy] = useState(false)
  const [chatRemaining, setChatRemaining] = useState<number | null>(null) // 今日剩餘次數(後端回傳;null = 不限或還不知道)
  // 後端無狀態:每次帶對話(只送文字,錯誤訊息不算)。後端上限 40 則、每則 2000 字,太長時只帶最近的,並從使用者的話開始
  const sendChat = async (text: string) => {
    const next: ChatMsg[] = [...chat, { role: 'user', text }]
    setChat(next)
    setChatBusy(true)
    try {
      const r = await api<{ reply: string; cards: ChatMsg['cards']; choices: ChatMsg['choices']; actions: ChatMsg['actions']; remaining: number | null }>('/api/chat', 'POST',
        { messages: recentMessages(next) })
      setChat(c => [...c, { role: 'assistant', text: r.reply, cards: r.cards, choices: r.choices, actions: r.actions }])
      setChatRemaining(r.remaining)
    } catch (e) {
      setChat(c => [...c, { role: 'assistant', text: (e as Error).message, error: true }])
    } finally { setChatBusy(false) }
  }
  if (loading) return <p className="p-6">載入中…</p>
  if (!user) return <Navigate to="/login" replace />
  const links: [string, string][] = [['/overview', '總覽'], ['/orders', '報價與訂單'], ['/orders/new', '新增報價單'], ['/customers', '客戶'], ['/prices', '金屬價格']]
  if (user.role === 'admin' || user.role === 'manager') links.push(['/admin', '系統管理'])
  return (
    <div className="flex h-screen flex-col bg-background text-foreground">
      <header className="relative z-10 shrink-0 border-b-2 border-gold bg-primary text-primary-foreground shadow-sm">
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
            <div className="md:ml-auto"><NotificationBell /></div>
            <span className="text-sm text-primary-foreground/70">{user.name}({roleName[user.role]})</span>
            <button className="rounded-md border border-white/30 px-3 py-1 text-sm hover:bg-white/10" onClick={logout}>登出</button>
          </nav>
          <button aria-label={chatOpen ? '隱藏對話視窗' : '顯示對話視窗'} title="AI 報價助理"
            className={`cursor-pointer rounded-md p-1.5 hover:bg-white/10 ${chatOpen ? 'bg-white/15 text-gold' : ''}`} onClick={() => toggleChat(!chatOpen)}>
            <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
            </svg>
          </button>
        </div>
      </header>
      <div className="flex min-h-0 flex-1">
      <main className="min-w-0 flex-1 overflow-y-auto p-4"><div className="mx-auto max-w-6xl">
        <Routes>
          <Route path="/overview" element={<Overview />} />
          <Route path="/orders" element={<Orders />} />
          <Route path="/orders/new" element={<OrderNew />} />
          <Route path="/orders/:id" element={<OrderDetail />} />
          <Route path="/customers" element={<Customers />} />
          <Route path="/prices" element={<Prices />} />
          <Route path="/admin" element={user.role !== 'sales' ? <Admin /> : <Navigate to="/orders" />} />
          <Route path="*" element={<Navigate to="/overview" />} />
        </Routes>
      </div></main>
      {/* 關閉時只隱藏、不卸載:卸載會讓確認卡片忘記已按過,重開後能重複建單 */}
      <ChatPanel open={chatOpen} messages={chat} busy={chatBusy} remaining={chatRemaining} onSend={sendChat} onAction={(text, card) => setChat(c => [...c, { role: 'assistant', text, cards: [card] }])} onClose={() => toggleChat(false)} />
      </div>
    </div>
  )
}

export default function App() {
  return (
    <BrowserRouter><AuthProvider><ConfirmProvider>
      <Routes><Route path="/login" element={<Login />} /><Route path="/*" element={<Shell />} /></Routes>
    </ConfirmProvider></AuthProvider></BrowserRouter>
  )
}
