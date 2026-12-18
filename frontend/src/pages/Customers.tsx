import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { useEffect, useState } from 'react'
import { api } from '../api'
import { btnGhost, btnPrimary, Card, Err, Table, useLoad } from '../ui'

const PAGE_SIZE = 12
const empty = { name: '', email: '', phone: '', note: '' }

export default function Customers() {
  const [q, setQ] = useState('')
  const [debounced, setDebounced] = useState('')
  const [page, setPage] = useState(1)
  // 搜尋輸入停頓 300ms 後才查詢,並回到第 1 頁
  useEffect(() => { const t = setTimeout(() => { setDebounced(q.trim()); setPage(1) }, 300); return () => clearTimeout(t) }, [q])
  const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) })
  if (debounced) params.set('q', debounced)
  const { data, error, reload } = useLoad(() => api<{ items: any[]; total: number }>(`/api/customers?${params}`), [params.toString()])
  const total = data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const [form, setForm] = useState<any>(null)
  const [err, setErr] = useState('')
  const save = async () => {
    setErr('')
    const body = { name: form.name, email: form.email || null, phone: form.phone || null, note: form.note || null }
    try { await (form.id ? api(`/api/customers/${form.id}`, 'PUT', body) : api('/api/customers', 'POST', body)); setForm(null); reload() } catch (e: any) { setErr(e.message) }
  }
  return (
    <div className="space-y-4">
      <Card>
        <div className="mb-2 flex"><h2 className="font-bold">客戶管理</h2><button className={btnPrimary + ' ml-auto'} onClick={() => { setErr(''); setForm({ ...empty }) }}>新增客戶</button></div>
        <Input className="mb-3 w-64" placeholder="搜尋客戶名稱" value={q} onChange={e => setQ(e.target.value)} />
        <Err msg={error} />
        <Table head={['名稱', 'Email', '電話', '備註', '']}>
          {data?.items.map(c => <tr key={c.id}><td className="px-2 py-2">{c.name}</td><td className="px-2">{c.email}</td><td className="px-2">{c.phone}</td><td className="px-2">{c.note}</td>
            <td className="px-2"><button className={btnGhost} onClick={() => { setErr(''); setForm({ ...empty, ...c, email: c.email ?? '', phone: c.phone ?? '', note: c.note ?? '' }) }}>編輯</button></td></tr>)}
        </Table>
        {data && total === 0 && <p className="p-4 text-center text-sm text-muted-foreground/70">{debounced ? '沒有符合的客戶' : '尚無客戶'}</p>}
        <div className="mt-3 flex items-center justify-end gap-3 text-sm text-muted-foreground">
          <span>共 {total} 筆,第 {page} / {pages} 頁</span>
          <button className={btnGhost} disabled={page <= 1} onClick={() => setPage(page - 1)}>上一頁</button>
          <button className={btnGhost} disabled={page >= pages} onClick={() => setPage(page + 1)}>下一頁</button>
        </div>
      </Card>
      <Dialog open={!!form} onOpenChange={o => { if (!o) setForm(null) }}>
        <DialogContent>
          <DialogHeader><DialogTitle>{form?.id ? '編輯客戶' : '新增客戶'}</DialogTitle></DialogHeader>
          {form && (
            <div className="space-y-2">
              {(['name', 'email', 'phone', 'note'] as const).map(k => <Input key={k} placeholder={{ name: '名稱(必填)', email: 'Email(選填)', phone: '電話', note: '備註' }[k]} value={form[k]} onChange={e => setForm({ ...form, [k]: e.target.value })} />)}
              <Err msg={err} />
            </div>
          )}
          <DialogFooter>
            <button className={btnGhost} onClick={() => setForm(null)}>取消</button>
            <button className={btnPrimary} disabled={!form?.name.trim()} onClick={save}>儲存</button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
