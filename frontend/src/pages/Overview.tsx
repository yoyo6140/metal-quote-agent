import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, money } from '../api'
import { markRead, NOTIF_EVENT, priceText } from '@/components/NotificationBell'
import { Badge, btnGhost, Card, Err, Table, useLoad } from '../ui'

const PAGE_SIZE = 10
const CARDS = ['待審核', '已下單', '生產中', '已完成']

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
  const { data: nt, error: ntError, reload } = useLoad(() => api<{ items: any[]; total: number; unread: number }>(`/api/overview/notifications?page=${page}&page_size=${PAGE_SIZE}`), [page])
  const total = nt?.total ?? 0
  const readAll = () => { api('/api/overview/notifications/read-all', 'POST').then(() => window.dispatchEvent(new Event(NOTIF_EVENT))).catch(() => {}) }
  const read = (n: any) => { if (!n.is_read) markRead(n).catch(() => {}) }
  useEffect(() => { window.addEventListener(NOTIF_EVENT, reload); return () => window.removeEventListener(NOTIF_EVENT, reload) }, [reload])
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <div className="space-y-4">
      <Err msg={error || ntError} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Stat label={`${ov?.month ?? '當月'} 訂單數`} value={ov?.month_orders ?? '-'} hint="已核可下單以後的單據" />
        <Stat label={`${ov?.month ?? '當月'} 訂單總金額`} value={ov ? money(ov.month_amount) : '-'} />
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {CARDS.map(s => (
          <Stat key={s} label={s} value={ov?.status_counts[s] ?? '-'} hint="張" />
        ))}
      </div>
      <Card>
        <div className="mb-3 flex items-center">
          <h2 className="font-bold">通知一覽</h2>
          <button className={btnGhost + ' ml-auto'} disabled={!nt?.unread} onClick={readAll}>全部已讀</button>
        </div>
        <Table head={['', '時間', '單號', '客戶', '狀態變更', '操作者', '備註']}>
          {nt?.items.map(n => (
            <tr key={`${n.kind}-${n.id}`} className={n.is_read ? '' : 'cursor-pointer bg-red-50/40 font-medium'} onClick={() => read(n)}>
              <td className="w-4 pl-3">{!n.is_read && <span aria-label="未讀" className="block size-2 rounded-full bg-red-500" />}</td>
              <td className="px-2 py-2 whitespace-nowrap">{fmtTime(n.changed_at)}</td>
              {n.kind === 'price' ? (
                <>
                  <td className="px-2"><Link className="text-primary underline" to="/prices">金屬價格</Link></td>
                  <td className="px-2 text-muted-foreground">—</td>
                  <td className="px-2 whitespace-nowrap">手動調價:{priceText(n)}</td>
                </>
              ) : (
                <>
                  <td className="px-2"><Link className="text-primary underline" to={`/orders/${n.order_id}`}>{n.order_no}</Link></td>
                  <td className="px-2">{n.customer_name}</td>
                  <td className="px-2 whitespace-nowrap">{n.from_status ? <><Badge s={n.from_status} /> → </> : null}<Badge s={n.to_status} /></td>
                </>
              )}
              <td className="px-2">{n.changed_by}</td>
              <td className="px-2 text-muted-foreground">{n.note}</td>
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
