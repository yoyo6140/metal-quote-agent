import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Select, CheckField } from '@/components/form'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, money, pct, price } from '../api'
import { useAuth } from '../auth'
import { Badge, btnDanger, btnGhost, btnPrimary, Card, Err, Table, useLoad } from '../ui'

function ItemRow({ it, qid, editable, showCost, onSaved, onError }: any) {
  const [qty, setQty] = useState(String(it.qty))
  const [unit, setUnit] = useState(String(it.final_unit_price))
  const dirty = Number(qty) !== it.qty || Number(unit) !== it.final_unit_price
  const save = async () => {
    try {
      const body: any = {}
      if (Number(qty) !== it.qty) body.qty = Number(qty)
      // 只改數量時由系統重算建議單價;有改單價才送出單價
      if (Number(unit) !== it.final_unit_price) body.unit_price = Number(unit)
      onSaved(await api(`/api/quotes/${qid}/items/${it.id}`, 'PATCH', body))
    } catch (e: any) { onError(e.message) }
  }
  return (
    <tr>
      <td className="px-2 py-2">{it.product_name}</td>
      <td className="px-2">{editable ? <Input className="w-24" type="number" min={1} value={qty} onChange={e => setQty(e.target.value)} /> : it.qty.toLocaleString()}</td>
      <td className="px-2">{editable ? <Input className="w-28" type="number" step="0.01" value={unit} onChange={e => setUnit(e.target.value)} /> : price(it.final_unit_price)}</td>
      <td className="px-2 whitespace-nowrap">{it.volume_discount > 0 ? `毛利 −${(it.volume_discount * 100).toFixed(0)}%` : '無'}</td>
      <td className="px-2 whitespace-nowrap">{money(it.line_total)}</td>
      {showCost && <><td className="px-2">{price(it.total_cost)}</td><td className="px-2">{pct(it.final_margin)}</td></>}
      {editable && <td className="px-2"><button className={btnGhost} disabled={!dirty} onClick={save}>儲存</button></td>}
    </tr>
  )
}

export default function QuoteDetail() {
  const { id } = useParams()
  const nav = useNavigate()
  const { user } = useAuth()
  const { data: q, error, setData } = useLoad(() => api<any>(`/api/quotes/${id}`), [id])
  const { data: customers } = useLoad(() => api<any[]>('/api/customers'))
  const [err, setErr] = useState('')
  const [reason, setReason] = useState('')
  const [rejecting, setRejecting] = useState(false)
  const [cust, setCust] = useState('')
  const [notify, setNotify] = useState(false)
  if (!q) return <Err msg={error} />
  const isMgr = user!.role !== 'sales'
  const pending = q.status === '待審核'
  const showCost = q.total_cost !== undefined
  const act = async (fn: () => Promise<any>) => { setErr(''); try { await fn() } catch (e: any) { setErr(e.message) } }
  const chosen = customers?.find(c => String(c.id) === cust)
  const head = ['商品', '數量', '單價', '量大折扣', '小計', ...(showCost ? ['成本/件', '毛利率'] : []), ...(pending ? [''] : [])]
  return (
    <div className="space-y-4">
      <Card className="space-y-1">
        <div className="flex flex-wrap items-center gap-2"><h2 className="text-lg font-bold">{q.quote_no}</h2><Badge s={q.status} />
          <span className="ml-auto text-sm text-muted-foreground">業務:{q.sales_name} · 價格日期 {q.price_date}</span></div>
        {q.raw_input && <p className="text-sm text-muted-foreground">原始輸入:{q.raw_input}</p>}
        {q.alerts.map((a: any) => <p key={a.name} className="text-sm text-amber-700">⚠ {a.name}價格較前一日{a.change_pct > 0 ? '上漲' : '下跌'} {Math.abs(a.change_pct * 100).toFixed(1)}%</p>)}
        {q.price_stale && <p className="text-sm text-amber-700">⚠ 部分金屬價格未更新(沿用前一日)</p>}
        {q.status === '已拒絕' && <p className="text-sm text-red-700">拒絕原因:{q.reject_reason}</p>}
      </Card>
      <Card>
        <Table head={head}>
          {q.items.map((it: any) => <ItemRow key={`${it.id}-${it.qty}-${it.final_unit_price}`} it={it} qid={q.id} editable={pending} showCost={showCost} onSaved={setData} onError={setErr} />)}
        </Table>
        <div className="mt-3 flex flex-wrap justify-end gap-6 text-right">
          {showCost && <span className="text-sm text-muted-foreground">總成本 {money(q.total_cost)} · 毛利率 {pct(q.total_margin)}</span>}
          <b>合計 {money(q.total_amount)}</b>
        </div>
      </Card>
      <Err msg={err} />
      {isMgr && pending && (
        <Card className="space-y-2">
          {!rejecting ? (
            <div className="flex gap-2">
              <button className={btnPrimary} onClick={() => act(async () => setData(await api(`/api/quotes/${q.id}/approve`, 'POST')))}>核可</button>
              <button className={btnDanger} onClick={() => setRejecting(true)}>拒絕</button>
            </div>
          ) : (
            <div className="space-y-2">
              <Textarea placeholder="拒絕原因(必填)" value={reason} onChange={e => setReason(e.target.value)} />
              <div className="flex gap-2">
                <button className={btnDanger} disabled={!reason.trim()} onClick={() => act(async () => setData(await api(`/api/quotes/${q.id}/reject`, 'POST', { reason })))}>確認拒絕</button>
                <button className={btnGhost} onClick={() => setRejecting(false)}>取消</button>
              </div>
            </div>
          )}
        </Card>
      )}
      {q.status === '已核可' && (
        <Card className="space-y-2">
          <h3 className="font-bold">轉成訂單</h3>
          <Select value={cust} onChange={setCust} placeholder="選擇客戶" options={(customers ?? []).map(c => ({ value: c.id, label: c.name }))} />
          {chosen?.email && <CheckField checked={notify} onChange={setNotify}>一併通知客戶({chosen.email})</CheckField>}
          <p className="text-xs text-muted-foreground">客戶尚未建立?請先到 <Link className="underline" to="/customers">客戶管理</Link> 新增。</p>
          <button className={btnPrimary} disabled={!cust}
            onClick={() => act(async () => { const o = await api('/api/quotes/' + q.id + '/convert', 'POST', { customer_id: Number(cust), notify_customer: notify }); nav(`/orders/${o.id}`) })}>轉成訂單</button>
        </Card>
      )}
    </div>
  )
}
