import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Select } from '@/components/form'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { api, download, money } from '../api'
import { useAuth } from '../auth'
import { Badge, btnGhost, btnPrimary, Card, Err, Table, useLoad } from '../ui'

const PAGE_SIZE = 12
const STATUSES = ['待報價', '待審核', '已下單', '生產中', '已完成', '已拒絕', '已取消']
const ALL = 'all'

export default function Orders() {
  const { user } = useAuth()
  const [q, setQ] = useState('')
  const [debounced, setDebounced] = useState('')
  const [status, setStatus] = useState(ALL)
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [page, setPage] = useState(1)
  // 勾選的單據(跨頁、換篩選條件都保留,方便一次挑多張下載)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [downloading, setDownloading] = useState(false)
  const [dlErr, setDlErr] = useState('')

  // 搜尋輸入停頓 300ms 後才查詢,並回到第 1 頁
  useEffect(() => { const t = setTimeout(() => { setDebounced(q.trim()); setPage(1) }, 300); return () => clearTimeout(t) }, [q])

  const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) })
  if (debounced) params.set('q', debounced)
  if (status !== ALL) params.set('status', status)
  if (from) params.set('date_from', from)
  if (to) params.set('date_to', to)
  const { data, error } = useLoad(() => api<{ items: any[]; total: number }>(`/api/orders?${params}`), [params.toString()])
  const { data: pendingData } = useLoad(() => (user!.role === 'sales' ? Promise.resolve(null) : api<{ items: any[] }>('/api/orders?status=待審核&page_size=100')))

  const pending = pendingData?.items ?? []
  const total = data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const filtered = !!(q || status !== ALL || from || to)
  const reset = () => { setQ(''); setDebounced(''); setStatus(ALL); setFrom(''); setTo(''); setPage(1) }
  const onFilter = <T,>(set: (v: T) => void) => (v: T) => { set(v); setPage(1) }

  const pageIds: number[] = data?.items.map(o => o.id) ?? []
  const allOnPage = pageIds.length > 0 && pageIds.every(id => selected.has(id))
  const toggle = (id: number, on: boolean) => setSelected(s => { const n = new Set(s); if (on) n.add(id); else n.delete(id); return n })
  const togglePage = (on: boolean) => setSelected(s => { const n = new Set(s); pageIds.forEach(id => (on ? n.add(id) : n.delete(id))); return n })
  const exportExcel = async () => {
    setDlErr(''); setDownloading(true)
    try { await download('/api/orders/export', { ids: [...selected] }, '報價與訂單.xlsx') } catch (e: any) { setDlErr(e.message) } finally { setDownloading(false) }
  }

  return (
    <div className="space-y-4">
      <Err msg={error} />
      {pending.length > 0 && (
        <Card className="border-amber-300 bg-amber-50 text-sm">
          <div>有 {pending.length} 張單據待審核:
            {pending.map(o => <Link key={o.id} className="ml-2 text-primary underline" to={`/orders/${o.id}`}>{o.order_no}</Link>)}
          </div>
        </Card>
      )}
      <Card>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <Input className="w-56" placeholder="搜尋單號、客戶、業務、商品" value={q} onChange={e => setQ(e.target.value)} />
          <div className="flex items-center gap-1 text-sm text-muted-foreground">
            <Input className="w-36" type="date" aria-label="起日" value={from} max={to || undefined} onChange={e => onFilter(setFrom)(e.target.value)} />~
            <Input className="w-36" type="date" aria-label="迄日" value={to} min={from || undefined} onChange={e => onFilter(setTo)(e.target.value)} />
          </div>
          <Select className="w-36" value={status} onChange={onFilter(setStatus)} options={[{ value: ALL, label: '全部狀態' }, ...STATUSES.map(s => ({ value: s, label: s }))]} />
          {filtered && <button className={btnGhost} onClick={reset}>清除條件</button>}
          <div className="ml-auto flex items-center gap-2 text-sm">
            {selected.size > 0 && <>
              <span className="text-muted-foreground">已選 {selected.size} 筆</span>
              <button className={btnGhost} onClick={() => setSelected(new Set())}>取消選取</button>
            </>}
            <Link to="/orders/new" className={btnPrimary}>新增報價單</Link>
            <button className={btnPrimary} disabled={selected.size === 0 || downloading} onClick={exportExcel}>{downloading ? '下載中…' : '下載 Excel'}</button>
          </div>
        </div>
        <Err msg={dlErr} />
        <Table head={[<Checkbox key="all" aria-label="全選本頁" checked={allOnPage} onCheckedChange={v => togglePage(v === true)} />, '單號', '客戶', '業務', '建立日期', '合計', '狀態']}>
          {data?.items.map(o => (
            <tr key={o.id} className={selected.has(o.id) ? 'bg-primary/5' : ''}>
              <td className="w-8 px-2"><Checkbox aria-label={`選取 ${o.order_no}`} checked={selected.has(o.id)} onCheckedChange={v => toggle(o.id, v === true)} /></td>
              <td className="px-2 py-2"><Link className="text-primary underline" to={`/orders/${o.id}`}>{o.order_no}</Link>{o.source === 'ai' && <span className="ml-1.5 rounded bg-primary/10 px-1.5 py-0.5 text-xs text-primary">AI 建立</span>}</td>
              <td className="px-2">{o.customer_name}</td><td className="px-2">{o.sales_name}</td>
              <td className="px-2 whitespace-nowrap">{new Date(o.created_at).toLocaleDateString('sv-SE', { timeZone: 'Asia/Taipei' })}</td>
              <td className="px-2">{money(o.total_amount)}</td><td className="px-2"><Badge s={o.status} /></td>
            </tr>
          ))}
        </Table>
        {data && total === 0 && <p className="p-4 text-center text-sm text-muted-foreground/70">{filtered ? '沒有符合條件的單據' : '尚無單據'}</p>}
        <div className="mt-3 flex items-center justify-end gap-3 text-sm text-muted-foreground">
          <span>共 {total} 筆,第 {page} / {pages} 頁</span>
          <button className={btnGhost} disabled={page <= 1} onClick={() => setPage(page - 1)}>上一頁</button>
          <button className={btnGhost} disabled={page >= pages} onClick={() => setPage(page + 1)}>下一頁</button>
        </div>
      </Card>
    </div>
  )
}
