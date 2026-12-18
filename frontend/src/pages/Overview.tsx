import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, money } from '../api'
import { Badge, btnGhost, Card, Err, Table, useLoad } from '../ui'

const PAGE_SIZE = 10
// 卡片顯示名稱 → 後端狀態(「已完成」即流程最後一站的「已交付」)
const CARDS: [string, string][] = [['待審核', '待審核'], ['已下單', '已下單'], ['生產中', '生產中'], ['已出貨', '已出貨'], ['已完成', '已交付']]

const fmtTime = (s: string | null) => (s ? new Date(s).toLocaleString('sv-SE', { timeZone: 'Asia/Taipei' }).slice(0, 16) : '')

function Stat({ label, value, hint }: { label: string; value: string | number; hint?: string }) {
  return (
    <Card className="gap-1">
      <div className="text-sm text-muted-foreground">{label}</div>
      <div className="text-2xl font-bold text-primary">{value}</div>
      {hint && <div className="text-xs text-muted-foreground/70">{hint}</div>}
    </Card>
  )
}

export default function Overview() {
  const [page, setPage] = useState(1)
  const { data: ov, error } = useLoad(() => api<{ month: string; month_orders: number; month_amount: number; status_counts: Record<string, number> }>('/api/overview'))
  const { data: nt, error: ntError } = useLoad(() => api<{ items: any[]; total: number }>(`/api/overview/notifications?page=${page}&page_size=${PAGE_SIZE}`), [page])
  const total = nt?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <div className="space-y-4">
      <Err msg={error || ntError} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Stat label={`${ov?.month ?? '當月'} 訂單數`} value={ov?.month_orders ?? '-'} hint="已核可下單以後的單據" />
        <Stat label={`${ov?.month ?? '當月'} 訂單總金額`} value={ov ? money(ov.month_amount) : '-'} />
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        {CARDS.map(([label, status]) => (
          <Stat key={label} label={label} value={ov?.status_counts[status] ?? '-'} hint="張" />
        ))}
      </div>
      <Card>
        <h2 className="mb-3 font-bold">通知一覽</h2>
        <Table head={['時間', '單號', '客戶', '狀態變更', '操作者', '備註', '郵件']}>
          {nt?.items.map(n => (
            <tr key={n.id}>
              <td className="px-2 py-2 whitespace-nowrap">{fmtTime(n.changed_at)}</td>
              <td className="px-2"><Link className="text-primary underline" to={`/orders/${n.order_id}`}>{n.order_no}</Link></td>
              <td className="px-2">{n.customer_name}</td>
              <td className="px-2 whitespace-nowrap">{n.from_status ? <><Badge s={n.from_status} /> → </> : null}<Badge s={n.to_status} /></td>
              <td className="px-2">{n.changed_by}</td>
              <td className="px-2 text-muted-foreground">{n.note}</td>
              <td className="px-2 text-xs">{n.email_sent ? '已寄出' : '—'}</td>
            </tr>
          ))}
        </Table>
        {nt && total === 0 && <p className="p-4 text-center text-sm text-muted-foreground/70">尚無通知</p>}
        <div className="mt-3 flex items-center justify-end gap-3 text-sm text-muted-foreground">
          <span>共 {total} 筆,第 {page} / {pages} 頁</span>
          <button className={btnGhost} disabled={page <= 1} onClick={() => setPage(page - 1)}>上一頁</button>
          <button className={btnGhost} disabled={page >= pages} onClick={() => setPage(page + 1)}>下一頁</button>
        </div>
      </Card>
    </div>
  )
}
