import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useConfirm } from '@/components/confirm'
import { Input } from '@/components/ui/input'
import { api, grams, money, pct, price } from '../api'
import { Badge, btnDanger, btnGhost, btnPrimary, Card, Err, Table, useLoad } from '../ui'

function ItemRow({ it, oid, editable, showCost, pv, onDraft, onSaved, onError }: any) {
  const [qty, setQty] = useState(String(it.qty))
  const [unit, setUnit] = useState(String(it.final_unit_price))
  const dirty = Number(qty) !== it.qty || Number(unit) !== it.final_unit_price
  // 編輯中即時預覽小計與毛利率(儲存後以後端計算結果為準)
  const u = Number(unit) > 0 ? Number(unit) : 0
  const liveTotal = editable && dirty ? (pv ? pv.line_total : Math.round(u * (Number(qty) || 0))) : it.line_total
  const liveMargin = showCost && editable && dirty ? (pv ? pv.final_margin : u > 0 ? (u - it.total_cost) / u : 0) : it.final_margin
  // 把尚未儲存的修改回報給上層,由後端即時試算整張單
  useEffect(() => {
    const d: any = {}
    if (Number(qty) > 0 && Number(qty) !== it.qty) d.qty = Number(qty)
    if (Number(unit) > 0 && Number(unit) !== it.final_unit_price) d.unit_price = Number(unit)
    onDraft(it.id, Object.keys(d).length ? d : null)
  }, [qty, unit]) // eslint-disable-line react-hooks/exhaustive-deps
  const save = async () => {
    try {
      const body: any = {}
      if (Number(qty) !== it.qty) body.qty = Number(qty)
      // 只改數量時由系統重算建議單價;有改單價才送出單價
      if (Number(unit) !== it.final_unit_price) body.unit_price = Number(unit)
      const r = await api(`/api/orders/${oid}/items/${it.id}`, 'PATCH', body)
      const n = r.items.find((x: any) => x.id === it.id)
      setQty(String(n.qty)); setUnit(String(n.final_unit_price)) // 以後端存下的值為準(例如單價四捨五入),避免仍被當成未儲存
      onSaved(r)
    } catch (e: any) { onError(e.message) }
  }
  return (
    <tr>
      <td className="px-2 py-2">{it.product_name}</td>
      <td className="px-2">{editable ? <Input className="w-24" type="number" min={1} value={qty} onChange={e => setQty(e.target.value)} /> : it.qty.toLocaleString()}</td>
      <td className="px-2">{editable ? <div><Input className="w-28" type="number" step="0.01" value={unit} onChange={e => setUnit(e.target.value)} />
        {pv && Number(unit) === it.final_unit_price && pv.final_unit_price !== it.final_unit_price && <span className="text-xs text-primary">依數量改為 {price(pv.final_unit_price)}</span>}</div> : price(it.final_unit_price)}</td>
      <td className="px-2 whitespace-nowrap">{it.volume_discount > 0 ? `毛利 −${(it.volume_discount * 100).toFixed(0)}%` : '無'}</td>
      <td className="px-2 whitespace-nowrap">{money(liveTotal)}</td>
      {showCost && <><td className="px-2">{price(it.total_cost)}</td><td className={`px-2 ${editable && dirty ? 'font-medium text-primary' : ''}`}>{pct(liveMargin)}</td></>}
      {editable && <td className="px-2"><button className={btnGhost} disabled={!dirty} onClick={save}>儲存</button></td>}
    </tr>
  )
}

export default function OrderDetail() {
  const { id } = useParams()
  const nav = useNavigate()
  const { data: o, error, setData, reload } = useLoad(() => api<any>(`/api/orders/${id}`), [id])
  const [err, setErr] = useState('')
  const [note, setNote] = useState('')
  const { confirm, ask } = useConfirm()
  // 編輯中的修改(尚未儲存)→ 後端即時試算整張單,用來顯示合計、成本、毛利率與原物料用量
  const [edits, setEdits] = useState<Record<number, any>>({})
  const [pv, setPv] = useState<any>(null)
  const onDraft = useCallback((itemId: number, d: any) => setEdits(e => {
    if (!d && !(itemId in e)) return e
    const n = { ...e }
    if (d) n[itemId] = d; else delete n[itemId]
    return n
  }), [])
  // 只算這張單、且仍可修改時的未儲存內容(核可後鎖定,不能再拿來試算)
  const drafts = o && (o.status === '待報價' || o.status === '待審核') ? Object.entries(edits).filter(([k]) => o.items.some((i: any) => i.id === Number(k))) : []
  const unsaved = drafts.length > 0
  const editsKey = JSON.stringify(drafts)
  useEffect(() => {
    if (!o) return
    const t = setTimeout(() => {
      api(`/api/orders/${o.id}/preview`, 'POST', { items: drafts.map(([id, d]) => ({ item_id: Number(id), ...d })) }).then(setPv).catch(() => setPv(null))
    }, 250)
    return () => clearTimeout(t)
  }, [o, editsKey]) // eslint-disable-line react-hooks/exhaustive-deps
  if (!o) return <Err msg={error} />
  const canReview = o.total_cost !== undefined // 只有經理/主管拿得到成本欄位
  const editable = o.status === '待報價' || o.status === '待審核'
  const act = async (fn: () => Promise<any>) => { setErr(''); try { setData(await fn()) } catch (e: any) { setErr(e.message) } }
  const change = async (status: string) => {
    const cancel = status === '已取消'
    if (!await confirm({
      title: cancel ? '取消訂單' : `切換為「${status}」`,
      description: cancel ? `確定要取消 ${o.order_no}?取消後無法復原。` : `確定把 ${o.order_no} 由「${o.status}」切換為「${status}」?會寄 Email 通知相關人員。`,
      confirmText: cancel ? '取消訂單' : '確認切換', cancelText: cancel ? '返回' : undefined, danger: cancel,
    })) return
    act(async () => { const r = await api(`/api/orders/${o.id}/status`, 'PATCH', { status, note: note || null }); setNote(''); return r })
  }
  const submit = async () => {
    if (!await confirm({ title: '確認要買,送審', description: `確定客戶要買?${o.order_no} 會變成「待審核」並通知經理。審核期間仍可修改單價與數量。`, confirmText: '送審' })) return
    act(() => api(`/api/orders/${o.id}/submit`, 'POST'))
  }
  const cancelQuote = async () => {
    if (!await confirm({ title: '取消報價', description: `客戶不買了?${o.order_no} 會變成「已取消」,之後不能再修改或送審。`, confirmText: '取消報價', cancelText: '返回', danger: true })) return
    act(() => api(`/api/orders/${o.id}/cancel`, 'POST'))
  }
  const remove = async () => {
    if (!await confirm({ title: '刪除這張單據', description: `確定要刪除 ${o.order_no}?會整張刪掉且無法復原,適用於新增錯誤的單。`, confirmText: '刪除', cancelText: '返回', danger: true })) return
    try { await api(`/api/orders/${o.id}`, 'DELETE'); nav('/orders') } catch (e: any) { setErr(e.message) }
  }
  const approve = async () => {
    if (!await confirm({ title: '核可並下單', description: `核可 ${o.order_no}(合計 ${money(o.total_amount)})後會直接變成「已下單」,價格與數量將鎖定。`, confirmText: '核可' })) return
    // 帶上畫面看到的合計:審核中業務仍可改價,金額不同時後端會擋下,這裡重新載入最新內容
    setErr('')
    try { setData(await api(`/api/orders/${o.id}/approve`, 'POST', { expected_total: o.total_amount })) } catch (e: any) { setErr(e.message); reload() }
  }
  const reject = async () => {
    const reason = await ask({ title: '拒絕這張單據', description: `拒絕後 ${o.order_no} 成為終點,不能再修改,業務需重新新增。`, reasonLabel: '拒絕原因(必填)', confirmText: '確認拒絕', danger: true })
    if (reason) act(() => api(`/api/orders/${o.id}/reject`, 'POST', { reason }))
  }
  const totals = unsaved && pv ? pv : o // 沒有未儲存的修改時,一律顯示單據實際金額
  const unsavedHint = unsaved && <p className="text-right text-sm text-amber-700">有尚未儲存的修改,請先按該列的「儲存」。</p>
  const head = ['商品', '數量', '單價', '量大折扣', '小計', ...(canReview ? ['成本/件', '毛利率'] : []), ...(editable ? [''] : [])]
  return (
    <div className="space-y-4">
      <Card className="space-y-1">
        <div className="flex flex-wrap items-center gap-2"><h2 className="text-lg font-bold">{o.order_no}</h2><Badge s={o.status} />
          <span className="ml-auto text-sm text-muted-foreground">客戶:{o.customer_name} · 業務:{o.sales_name} · 價格日期 {o.price_date}</span></div>
        {o.raw_input && <p className="text-sm text-muted-foreground">原始輸入:{o.raw_input}</p>}
        {o.price_stale && <p className="text-sm text-amber-700">⚠ 部分金屬價格未更新(沿用前一日)</p>}
        {o.status === '已拒絕' && <p className="text-sm text-red-700">拒絕原因:{o.reject_reason}</p>}
      </Card>
      <Card>
        <Table head={head}>
          {o.items.map((it: any) => <ItemRow key={`${it.id}-${it.qty}-${it.final_unit_price}`} it={it} oid={o.id} editable={editable} showCost={canReview} pv={pv?.items.find((x: any) => x.key === it.id)} onDraft={onDraft} onSaved={setData} onError={setErr} />)}
        </Table>
        <div className="mt-3 flex flex-wrap justify-end gap-6 text-right">
          {canReview && <span className="text-sm text-muted-foreground">總成本 {money(totals.total_cost)} · 毛利率 {pct(totals.total_margin)}</span>}
          <b>合計{unsaved && '(未儲存)'} {money(totals.total_amount)}</b>
        </div>
        {canReview && pv?.materials && <p className="mt-1 text-right text-xs text-muted-foreground">原物料用量:{pv.materials.map((m: any) => `${m.name} ${grams(m.grams)}`).join('、')}</p>}
      </Card>
      <Err msg={err} />

      {o.status === '待報價' && (
        <Card className="space-y-2">
          <p className="text-sm text-muted-foreground">客戶確定要買時,按下「確認要買」送交經理審核;客戶不買就取消報價。送審前可修改單價與數量。</p>
          {unsavedHint}
          <div className="flex justify-end gap-2">
            <button className={btnPrimary} disabled={unsaved} onClick={submit}>確認要買,送審</button>
            <button className={btnDanger} onClick={cancelQuote}>取消報價</button>
          </div>
        </Card>
      )}

      {o.status === '待審核' && canReview && (
        <Card className="space-y-2">
          {unsavedHint}
          <div className="flex justify-end gap-2">
            <button className={btnPrimary} disabled={unsaved} onClick={approve}>核可(下單)</button>
            <button className={btnDanger} onClick={reject}>拒絕</button>
            <button className={btnDanger} onClick={remove}>刪除</button>
          </div>
        </Card>
      )}
      {o.status === '待審核' && !canReview && (
        <Card className="space-y-2">
          <p className="text-sm text-muted-foreground">已送審,等待經理審核中。審核期間仍可修改單價與數量;若新增錯誤可直接刪除。</p>
          <div className="flex justify-end"><button className={btnDanger} onClick={remove}>刪除</button></div>
        </Card>
      )}

      {o.next_statuses.length > 0 && (
        <Card className="space-y-2"><h3 className="font-bold">切換狀態</h3>
          <Input placeholder="備註(選填,不會寄給客戶)" value={note} onChange={e => setNote(e.target.value)} />
          <div className="flex justify-end gap-2">{o.next_statuses.map((s: string) => <button key={s} className={s === '已取消' ? btnDanger : btnPrimary} onClick={() => change(s)}>{s === '已取消' ? '取消訂單' : `切換為「${s}」`}</button>)}</div>
          <p className="text-xs text-muted-foreground">每次切換會寄 Email 通知業務與所有經理{o.notify_customer ? ',並通知客戶' : ''}。已完成後不可取消。</p>
        </Card>
      )}

      {!canReview && ['已下單', '生產中', '已完成'].includes(o.status) && <Card className="text-sm text-muted-foreground">已下單後的流程由經理或主管推進。</Card>}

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
