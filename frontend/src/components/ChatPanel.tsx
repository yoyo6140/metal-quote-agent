import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Textarea } from '@/components/ui/textarea'
import { api, money, price } from '../api'
import { btnGhost, btnPrimary } from '../ui'

// 後端回傳的報價卡(sales 拿到的資料沒有成本與毛利)與候選
export interface ChatCard {
  id: number; order_no: string; status: string; customer_name: string; total_amount: number; price_date: string; price_stale: boolean
  items: { id: number; product_name: string; qty: number; volume_discount: number | null; final_unit_price: number; line_total: number }[]
}
export interface ChatChoice { kind: 'product' | 'customer'; items: { id: number; name: string }[] }
// AI 產生的「待確認動作」:AI 不能寫入,按下按鈕才由前端直接呼叫 API(不經過 AI)
interface ActionItem {
  product_name: string; qty: number; unit_price: number; normal_unit_price?: number; volume_discount: number | null; line_total: number; product_id: number
  discount_pct?: number; target_margin_pct?: number; margin_pct?: string  // 讓利參數(建單時一併送出,由後端重算);margin_pct 只有經理、主管有
}
/** 讓利標示:有讓利時顯示「正常價 → 讓利價」 */
function concessionText(normal: number | undefined, final: number) {
  return normal !== undefined && normal !== final ? <>正常價 <s>{price(normal)}</s>,讓利後 </> : null
}
export type ChatAction =
  | { kind: 'create'; customer_id: number; customer_name: string; items: ActionItem[]; total_amount: number; raw_input: string | null }
  | { kind: 'update'; order_id: number; order_no: string; item_id: number; product_name: string; old_qty: number; new_qty: number; old_unit_price: number; normal_unit_price?: number; new_unit_price: number; new_margin_pct?: string; new_line_total: number; new_total_amount: number; patch: { qty?: number; unit_price?: number } }
  | { kind: 'submit'; order_id: number; order_no: string; customer_name: string; total_amount: number }
export interface ChatMsg { role: 'user' | 'assistant'; text: string; cards?: ChatCard[]; choices?: ChatChoice[]; actions?: ChatAction[]; error?: boolean }

const ACTION_LABEL = { create: '確認建立', update: '確認修改', submit: '確認送審' } as const
const DONE_TEXT = { create: '已建立報價單', update: '已修改', submit: '已送審' } as const

function runAction(a: ChatAction): Promise<ChatCard> {
  if (a.kind === 'create') return api('/api/orders', 'POST', { customer_id: a.customer_id, items: a.items.map(i => ({ product_id: i.product_id, qty: i.qty, discount_pct: i.discount_pct, target_margin_pct: i.target_margin_pct })), source: 'ai', raw_input: a.raw_input })
  if (a.kind === 'update') return api(`/api/orders/${a.order_id}/items/${a.item_id}`, 'PATCH', a.patch)
  return api(`/api/orders/${a.order_id}/submit`, 'POST')
}

function ActionCard({ a, onDone }: { a: ChatAction; onDone: (text: string, card: ChatCard) => void }) {
  const [state, setState] = useState<'idle' | 'busy' | 'done' | 'skip'>('idle')
  const [err, setErr] = useState('')
  const confirm = async () => {
    setState('busy'); setErr('')
    try {
      const card = await runAction(a)
      setState('done')
      onDone(`${DONE_TEXT[a.kind]} ${card.order_no}(使用者按下「${ACTION_LABEL[a.kind]}」)`, card)
    } catch (e: any) { setErr(e.message); setState('idle') }
  }
  return (
    <div className={`w-full max-w-[95%] rounded-lg border-2 border-dashed p-3 text-sm ${state === 'skip' ? 'opacity-50' : 'border-primary/40 bg-primary/5'}`}>
      <div className="mb-1 flex items-center justify-between">
        <span className="font-semibold">{a.kind === 'create' ? `新報價單:${a.customer_name}` : a.kind === 'update' ? `修改 ${a.order_no}` : `送審 ${a.order_no}`}</span>
        <span className="rounded bg-muted px-1.5 py-0.5 text-xs">{state === 'done' ? '已完成' : state === 'skip' ? '已略過' : '待確認'}</span>
      </div>
      {a.kind === 'create' && <>
        <ul className="my-2 space-y-1">{a.items.map((i, k) => (
          <li key={k} className="flex justify-between gap-2"><span>{i.product_name} × {i.qty.toLocaleString()}<span className="block text-xs text-muted-foreground">{concessionText(i.normal_unit_price, i.unit_price)}單價 {price(i.unit_price)}{i.volume_discount ? `(量大折扣 ${(i.volume_discount * 100).toFixed(0)}%)` : ''}{i.margin_pct ? `,毛利率 ${i.margin_pct}` : ''}</span></span><span className="shrink-0">{money(i.line_total)}</span></li>
        ))}</ul>
        <div className="flex justify-between border-t pt-2 font-bold"><span>合計</span><span>{money(a.total_amount)}</span></div>
      </>}
      {a.kind === 'update' && <div className="my-2 space-y-1">
        <div>{a.product_name}:數量 {a.old_qty.toLocaleString()} → <b>{a.new_qty.toLocaleString()}</b>,單價 {price(a.old_unit_price)} → <b>{price(a.new_unit_price)}</b></div>
        {(a.normal_unit_price !== undefined && a.normal_unit_price !== a.new_unit_price || a.new_margin_pct) && <div className="text-xs text-muted-foreground">
          {a.normal_unit_price !== undefined && a.normal_unit_price !== a.new_unit_price && `正常價 ${price(a.normal_unit_price)}`}{a.new_margin_pct && `,修改後毛利率 ${a.new_margin_pct}`}
        </div>}
        <div className="flex justify-between border-t pt-2 font-bold"><span>修改後合計</span><span>{money(a.new_total_amount)}</span></div>
      </div>}
      {a.kind === 'submit' && <div className="my-2">{a.customer_name},合計 {money(a.total_amount)}。送審後會通知經理審核。</div>}
      <p className="text-xs text-muted-foreground">金額由系統依當日價格計算;按下按鈕才會寫入。</p>
      {err && <p className="mt-1 text-xs text-destructive">{err}</p>}
      {(state === 'idle' || state === 'busy') && (
        <div className="mt-2 flex justify-end gap-2">
          <button className={btnGhost} disabled={state === 'busy'} onClick={() => setState('skip')}>不用了</button>
          <button className={btnPrimary} disabled={state === 'busy'} onClick={confirm}>{state === 'busy' ? '處理中…' : ACTION_LABEL[a.kind]}</button>
        </div>
      )}
    </div>
  )
}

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

export function ChatPanel({ open, messages, busy, remaining, onSend, onAction, onClose }: { open: boolean; messages: ChatMsg[]; busy: boolean; remaining: number | null; onSend: (text: string) => void; onAction: (text: string, card: ChatCard) => void; onClose: () => void }) {
  const [text, setText] = useState('')
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [messages, busy, open])

  const send = (t = text) => { const v = t.trim(); if (!v || busy) return; onSend(v); setText('') }

  return (
    <aside className={`${open ? 'flex' : 'hidden'} fixed inset-0 z-30 flex-col border-l bg-card text-card-foreground md:static md:z-auto md:w-96 md:shrink-0`}>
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
            {m.actions?.map((a, j) => <ActionCard key={j} a={a} onDone={onAction} />)}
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
        {busy && (
          <div className="flex w-fit items-center gap-2 rounded-lg bg-muted px-3 py-2 text-sm text-muted-foreground" aria-live="polite">
            思考中
            {/* 三個點依序跳動 */}
            <span className="flex gap-1">
              {[0, 150, 300].map(d => <span key={d} className="size-1.5 animate-bounce rounded-full bg-current" style={{ animationDelay: `${d}ms` }} />)}
            </span>
          </div>
        )}
        <div ref={end} />
      </div>

      <form className="flex items-end gap-2 border-t p-3" onSubmit={e => { e.preventDefault(); send() }}>
        <Textarea className="max-h-32 min-h-9 flex-1 resize-none" rows={1} maxLength={2000} placeholder="輸入訊息,Enter 送出、Shift+Enter 換行" value={text}
          onChange={e => setText(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() } }} />
        <button type="submit" className={btnPrimary} disabled={!text.trim() || busy}>送出</button>
      </form>
    </aside>
  )
}
