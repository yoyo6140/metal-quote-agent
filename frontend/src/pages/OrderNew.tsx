import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { CheckField, Select } from '@/components/form'
import { Input } from '@/components/ui/input'
import { api } from '../api'
import { btnGhost, btnPrimary, Card, Err, useLoad } from '../ui'

export default function OrderNew() {
  const nav = useNavigate()
  const { data: products } = useLoad(() => api<any[]>('/api/products'))
  const { data: customers } = useLoad(() => api<any[]>('/api/customers'))
  const [cust, setCust] = useState('')
  const [notify, setNotify] = useState(false)
  const [rows, setRows] = useState<{ product_id: string; qty: string }[]>([{ product_id: '', qty: '' }])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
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
    <Card className="mx-auto max-w-xl space-y-3">
      <h2 className="font-bold">新增報價單</h2>
      <Select value={cust} onChange={setCust} placeholder="選擇客戶" options={(customers ?? []).map(c => ({ value: c.id, label: c.name }))} />
      <p className="text-xs text-muted-foreground">客戶尚未建立?請先到 <Link className="underline" to="/customers">客戶管理</Link> 新增。</p>
      {chosen?.email && <CheckField checked={notify} onChange={setNotify}>訂單狀態通知一併寄給客戶({chosen.email})</CheckField>}
      {rows.map((r, i) => (
        <div key={i} className="flex gap-2">
          <Select value={r.product_id} onChange={v => upd(i, 'product_id', v)} placeholder="選擇商品" options={(products ?? []).map(p => ({ value: p.id, label: p.name }))} />
          <Input className="w-28" type="number" min={1} placeholder="數量" value={r.qty} onChange={e => upd(i, 'qty', e.target.value)} />
          {rows.length > 1 && <button className={btnGhost} onClick={() => setRows(rows.filter((_, j) => j !== i))}>✕</button>}
        </div>
      ))}
      <button className={btnGhost} onClick={() => setRows([...rows, { product_id: '', qty: '' }])}>+ 新增一列</button>
      <Err msg={error} />
      <div><button className={btnPrimary} disabled={busy} onClick={submit}>計算並建立</button></div>
      <p className="text-xs text-muted-foreground">建立後狀態為「待報價」。客戶確定要買時,再按「確認要買」送審。</p>
    </Card>
  )
}
