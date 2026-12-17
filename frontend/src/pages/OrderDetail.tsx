import { Input } from '@/components/ui/input'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, money, price } from '../api'
import { Badge, btnDanger, btnPrimary, Card, Err, Table, useLoad } from '../ui'

export default function OrderDetail() {
  const { id } = useParams()
  const { data: o, error, setData } = useLoad(() => api<any>(`/api/orders/${id}`), [id])
  const [note, setNote] = useState('')
  const [err, setErr] = useState('')
  if (!o) return <Err msg={error} />
  const change = async (status: string) => {
    if (status === '已取消' && !confirm('確定取消這張訂單?')) return
    setErr('')
    try { setData(await api(`/api/orders/${o.id}/status`, 'PATCH', { status, note: note || null })); setNote('') } catch (e: any) { setErr(e.message) }
  }
  return (
    <div className="space-y-4">
      <Card className="space-y-1">
        <div className="flex flex-wrap items-center gap-2"><h2 className="text-lg font-bold">{o.order_no}</h2><Badge s={o.status} />
          <span className="ml-auto text-sm text-muted-foreground">客戶:{o.customer_name} · 業務:{o.sales_name}</span></div>
        <p className="text-sm">來源報價:<Link className="text-primary underline" to={`/quotes/${o.quote_id}`}>{o.quote_no}</Link> · 合計 <b>{money(o.total_amount)}</b></p>
      </Card>
      <Card><Table head={['商品', '數量', '單價', '小計']}>
        {o.items.map((it: any) => <tr key={it.id}><td className="px-2 py-2">{it.product_name}</td><td className="px-2">{it.qty.toLocaleString()}</td><td className="px-2">{price(it.final_unit_price)}</td><td className="px-2">{money(it.line_total)}</td></tr>)}
      </Table></Card>
      {o.next_statuses.length > 0 && (
        <Card className="space-y-2"><h3 className="font-bold">切換狀態</h3>
          <Input placeholder="備註(選填)" value={note} onChange={e => setNote(e.target.value)} /><Err msg={err} />
          <div className="flex gap-2">{o.next_statuses.map((s: string) => <button key={s} className={s === '已取消' ? btnDanger : btnPrimary} onClick={() => change(s)}>{s === '已取消' ? '取消訂單' : `切換為「${s}」`}</button>)}</div>
          <p className="text-xs text-muted-foreground">每次切換會寄 Email 通知業務與所有經理。</p>
        </Card>
      )}
      <Card><h3 className="mb-2 font-bold">狀態紀錄</h3>
        <Table head={['時間', '變更', '備註', 'Email']}>
          {[...o.logs].reverse().map((l: any, i: number) => (
            <tr key={i}><td className="px-2 py-2 whitespace-nowrap">{new Date(l.changed_at).toLocaleString()}</td>
              <td className="px-2">{l.from_status ?? '—'} → {l.to_status}</td><td className="px-2">{l.note}</td><td className="px-2">{l.email_sent ? '已寄出' : '未寄出'}</td></tr>
          ))}
        </Table></Card>
    </div>
  )
}
