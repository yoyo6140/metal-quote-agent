import { Input } from '@/components/ui/input'
import { Select } from '@/components/form'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { btnGhost, btnPrimary, Card, Err, useLoad } from '../ui'

export default function QuoteNew() {
  const nav = useNavigate()
  const { data: products } = useLoad(() => api<any[]>('/api/products'))
  const [rows, setRows] = useState<{ product_id: string; qty: string }[]>([{ product_id: '', qty: '' }])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const upd = (i: number, k: 'product_id' | 'qty', v: string) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)))
  const submit = async () => {
    setError('')
    const items = rows.filter(r => r.product_id || r.qty).map(r => ({ product_id: Number(r.product_id), qty: Number(r.qty) }))
    if (!items.length || items.some(i => !i.product_id || !Number.isInteger(i.qty) || i.qty <= 0)) return setError('請為每列選擇商品並填入正整數數量')
    setBusy(true)
    try { const q = await api('/api/quotes', 'POST', { items, source: 'manual' }); nav(`/quotes/${q.id}`) }
    catch (e: any) { setError(e.message) } finally { setBusy(false) }
  }
  return (
    <Card className="mx-auto max-w-xl space-y-3">
      <h2 className="font-bold">新增報價</h2>
      {rows.map((r, i) => (
        <div key={i} className="flex gap-2">
          <Select value={r.product_id} onChange={v => upd(i, 'product_id', v)} placeholder="選擇商品" options={(products ?? []).map(p => ({ value: p.id, label: p.name }))} />
          <Input className="w-28" type="number" min={1} placeholder="數量" value={r.qty} onChange={e => upd(i, 'qty', e.target.value)} />
          {rows.length > 1 && <button className={btnGhost} onClick={() => setRows(rows.filter((_, j) => j !== i))}>✕</button>}
        </div>
      ))}
      <button className={btnGhost} onClick={() => setRows([...rows, { product_id: '', qty: '' }])}>+ 新增一列</button>
      <Err msg={error} />
      <div><button className={btnPrimary} disabled={busy} onClick={submit}>計算並送審</button></div>
      <p className="text-xs text-muted-foreground">建立後狀態為「待審核」,經理核可前可修改單價與數量。</p>
    </Card>
  )
}
