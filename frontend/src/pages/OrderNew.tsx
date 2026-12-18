import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { CheckField, Select } from '@/components/form'
import { Input } from '@/components/ui/input'
import { api, grams, money, pct, price } from '../api'
import { btnGhost, btnPrimary, Card, Err, useLoad } from '../ui'

export default function OrderNew() {
  const nav = useNavigate()
  const { data: products } = useLoad(() => api<any[]>('/api/products'))
  const { data: customers } = useLoad(() => api<any[]>('/api/customers/options'))
  const [cust, setCust] = useState('')
  const [notify, setNotify] = useState(false)
  const [rows, setRows] = useState<{ product_id: string; qty: string }[]>([{ product_id: '', qty: '' }])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  // 即時試算:商品與數量都填好的列,停頓 300ms 後向後端試算(金額只在後端算)
  const valid = rows.map((r, i) => ({ i, product_id: Number(r.product_id), qty: Number(r.qty) })).filter(r => r.product_id && Number.isInteger(r.qty) && r.qty > 0)
  const key = JSON.stringify(valid)
  const [pv, setPv] = useState<any>(null)
  const [pvErr, setPvErr] = useState('')
  useEffect(() => {
    if (!valid.length) { setPv(null); setPvErr(''); return }
    const t = setTimeout(() => {
      api('/api/orders/preview', 'POST', { items: valid.map(v => ({ product_id: v.product_id, qty: v.qty })) }).then(r => { setPv(r); setPvErr('') }).catch(e => { setPv(null); setPvErr(e.message) })
    }, 300)
    return () => clearTimeout(t)
  }, [key]) // eslint-disable-line react-hooks/exhaustive-deps
  const rowPv = (i: number) => { const n = valid.findIndex(v => v.i === i); return n >= 0 ? pv?.items?.[n] : undefined }
  const chosen = customers?.find(c => String(c.id) === cust)
  const upd = (i: number, k: 'product_id' | 'qty', v: string) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)))
  const submit = async () => {
    setError('')
    if (!cust) return setError('請選擇客戶')
    const items = rows.filter(r => r.product_id || r.qty).map(r => ({ product_id: Number(r.product_id), qty: Number(r.qty) }))
    if (!items.length || items.some(i => !i.product_id || !Number.isInteger(i.qty) || i.qty <= 0)) return setError('請為每列選擇商品並填入正整數數量')
    setBusy(true)
    try { const o = await api('/api/orders', 'POST', { customer_id: Number(cust), notify_customer: notify && !!chosen?.email, items, source: 'manual' }); nav(`/orders/${o.id}`) }
    catch (e: any) { setError(e.message) } finally { setBusy(false) }
  }
  return (
    <Card className="mx-auto max-w-2xl space-y-3">
      <h2 className="font-bold">新增報價單</h2>
      <Select value={cust} onChange={setCust} placeholder="選擇客戶" options={(customers ?? []).map(c => ({ value: c.id, label: c.name }))} />
      <p className="text-xs text-muted-foreground">客戶尚未建立?請先到 <Link className="underline" to="/customers">客戶管理</Link> 新增。</p>
      {chosen?.email && <CheckField checked={notify} onChange={setNotify}>訂單狀態通知一併寄給客戶({chosen.email})</CheckField>}
      {rows.map((r, i) => (
        <div key={i} className="space-y-1">
          <div className="flex gap-2">
            <Select value={r.product_id} onChange={v => upd(i, 'product_id', v)} placeholder="選擇商品" options={(products ?? []).map(p => ({ value: p.id, label: p.name }))} />
            <Input className="w-28" type="number" min={1} placeholder="數量" value={r.qty} onChange={e => upd(i, 'qty', e.target.value)} />
            {rows.length > 1 && <button className={btnGhost} onClick={() => setRows(rows.filter((_, j) => j !== i))}>✕</button>}
          </div>
          {rowPv(i) && (
            <p className="pl-1 text-xs text-muted-foreground">
              單價 {price(rowPv(i).final_unit_price)}{rowPv(i).volume_discount > 0 && `(量大折扣 毛利 −${(rowPv(i).volume_discount * 100).toFixed(0)}%)`} · 小計 {money(rowPv(i).line_total)}
              {rowPv(i).total_cost !== undefined && ` · 成本/件 ${price(rowPv(i).total_cost)} · 毛利率 ${pct(rowPv(i).final_margin)}`}
            </p>
          )}
        </div>
      ))}
      <button className={btnGhost} onClick={() => setRows([...rows, { product_id: '', qty: '' }])}>+ 新增一列</button>
      {pvErr && <Err msg={pvErr} />}
      {pv && (
        <div className="space-y-1 rounded-lg bg-muted/50 p-3 text-sm">
          <div className="flex flex-wrap justify-end gap-x-6 gap-y-1">
            {pv.total_cost !== undefined && <span className="text-muted-foreground">總成本 {money(pv.total_cost)} · 毛利率 {pct(pv.total_margin)}</span>}
            <b>合計 {money(pv.total_amount)}</b>
          </div>
          {pv.materials && <p className="text-right text-xs text-muted-foreground">原物料用量(不含損耗):{pv.materials.map((m: any) => `${m.name} ${grams(m.grams)}`).join('、')}</p>}
        </div>
      )}
      <Err msg={error} />
      <div className="flex items-center justify-between gap-3">
        <p className="text-xs text-muted-foreground">建立後狀態為「待報價」。客戶確定要買時,再按「確認要買」送審。</p>
        <button className={btnPrimary + ' shrink-0'} disabled={busy} onClick={submit}>建立</button>
      </div>
    </Card>
  )
}
