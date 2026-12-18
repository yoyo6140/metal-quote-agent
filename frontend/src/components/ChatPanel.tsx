import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Textarea } from '@/components/ui/textarea'
import { money, price } from '../api'
import { btnPrimary } from '../ui'

// 後端回傳的報價卡(sales 拿到的資料沒有成本與毛利)與候選
export interface ChatCard {
  id: number; order_no: string; status: string; customer_name: string; total_amount: number; price_date: string; price_stale: boolean
  items: { id: number; product_name: string; qty: number; volume_discount: number | null; final_unit_price: number; line_total: number }[]
}
export interface ChatChoice { kind: 'product' | 'customer'; items: { id: number; name: string }[] }
export interface ChatMsg { role: 'user' | 'assistant'; text: string; cards?: ChatCard[]; choices?: ChatChoice[]; error?: boolean }

function Card({ c }: { c: ChatCard }) {
  return (
    <Link to={`/orders/${c.id}`} className="block rounded-lg border bg-card p-3 text-sm shadow-sm hover:bg-muted/50">
      <div className="flex items-center justify-between gap-2">
        <span className="font-semibold">{c.order_no}</span>
        <span className="rounded bg-muted px-1.5 py-0.5 text-xs">{c.status}</span>
      </div>
      <div className="text-xs text-muted-foreground">{c.customer_name}</div>
      <ul className="my-2 space-y-1">
        {c.items.map(i => (
          <li key={i.id} className="flex justify-between gap-2">
            <span>{i.product_name} × {i.qty.toLocaleString()}<span className="block text-xs text-muted-foreground">單價 {price(i.final_unit_price)}{i.volume_discount ? `(量大折扣 ${(i.volume_discount * 100).toFixed(0)}%)` : ''}</span></span>
            <span className="shrink-0">{money(i.line_total)}</span>
          </li>
        ))}
      </ul>
      <div className="flex justify-between border-t pt-2 font-bold"><span>合計</span><span>{money(c.total_amount)}</span></div>
      <div className="mt-1 text-xs text-muted-foreground">價格日期 {c.price_date}{c.price_stale ? '(價格未更新)' : ''}・點擊開啟單據</div>
    </Link>
  )
}

const SUGGESTIONS = ['幫宏達電子報價:銀銅電接點 500 件', '鎢銅電極 100 件要多少錢?', '今天金價多少?']

export function ChatPanel({ messages, busy, remaining, onSend, onClose }: { messages: ChatMsg[]; busy: boolean; remaining: number | null; onSend: (text: string) => void; onClose: () => void }) {
  const [text, setText] = useState('')
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [messages, busy])

  const send = (t = text) => { const v = t.trim(); if (!v || busy) return; onSend(v); setText('') }

  return (
    <aside className="fixed inset-0 z-30 flex flex-col border-l bg-card text-card-foreground md:static md:z-auto md:w-96 md:shrink-0">
      <div className="flex items-center border-b px-4 py-2.5">
        <div>
          <h2 className="font-bold">AI 報價助理</h2>
          <p className="text-xs text-muted-foreground">金額由系統計算,AI 只負責理解與回覆{remaining != null && `・今日剩餘 ${remaining} 次`}</p>
        </div>
        <button aria-label="隱藏對話視窗" className="ml-auto cursor-pointer rounded-md px-2 py-1 text-lg leading-none text-muted-foreground hover:bg-muted" onClick={onClose}>✕</button>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {messages.length === 0 ? (
          <div className="space-y-3 text-sm">
            <p className="text-muted-foreground">直接用說的就能報價,例如:</p>
            <div className="flex flex-col items-start gap-2">
              {SUGGESTIONS.map(s => (
                <button key={s} className="cursor-pointer rounded-lg border bg-muted/50 px-3 py-1.5 text-left hover:bg-muted" onClick={() => send(s)}>{s}</button>
              ))}
            </div>
          </div>
        ) : messages.map((m, i) => (
          <div key={i} className={`flex flex-col gap-2 ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
            <div className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-3 py-2 text-sm ${m.role === 'user' ? 'rounded-br-sm bg-primary text-primary-foreground' : m.error ? 'rounded-bl-sm bg-destructive/10 text-destructive' : 'rounded-bl-sm bg-muted'}`}>{m.text}</div>
            {m.cards?.map((c, j) => <div key={j} className="w-full max-w-[95%]"><Card c={c} /></div>)}
            {/* 候選按鈕:只有最後一則回覆可點,避免點到過期的選項 */}
            {i === messages.length - 1 && m.choices?.map((g, j) => (
              <div key={j} className="flex flex-wrap gap-2">
                {g.items.map(it => (
                  <button key={it.id} disabled={busy} className="cursor-pointer rounded-full border bg-card px-3 py-1 text-sm hover:bg-muted disabled:opacity-50"
                    onClick={() => send(`選${g.kind === 'product' ? '商品' : '客戶'}:${it.name}(ID ${it.id})`)}>{it.name}</button>
                ))}
              </div>
            ))}
          </div>
        ))}
        {busy && <div className="text-sm text-muted-foreground">思考中…</div>}
        <div ref={end} />
      </div>

      <form className="flex items-end gap-2 border-t p-3" onSubmit={e => { e.preventDefault(); send() }}>
        <Textarea className="max-h-32 min-h-9 flex-1 resize-none" rows={1} placeholder="輸入訊息,Enter 送出、Shift+Enter 換行" value={text}
          onChange={e => setText(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() } }} />
        <button type="submit" className={btnPrimary} disabled={!text.trim() || busy}>送出</button>
      </form>
    </aside>
  )
}
