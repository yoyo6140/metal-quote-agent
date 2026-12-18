import { useConfirm } from '@/components/confirm'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { PasswordInput } from '@/components/PasswordInput'
import { Select, CheckField } from '@/components/form'
import { useState } from 'react'
import { api, manageable, roleName } from '../api'
import { useAuth } from '../auth'
import { btnDanger, btnGhost, btnPrimary, Card, Err, Table, useLoad } from '../ui'

const allTabs = ['價格', '商品', '規則', '使用者'] as const
type Tab = (typeof allTabs)[number]

export default function Admin() {
  const { user } = useAuth()
  const tabs = user?.role === 'admin' ? allTabs : (['使用者'] as const) // 經理只能管理業務帳號
  const [tab, setTab] = useState<Tab>(tabs[0])
  return (
    <div className="space-y-4">
      <div className="flex gap-2">{tabs.map(t => <button key={t} className={t === tab ? btnPrimary : btnGhost} onClick={() => setTab(t)}>{t}</button>)}</div>
      {tab === '價格' && <PricesTab />}{tab === '商品' && <ProductsTab />}{tab === '規則' && <SettingsTab />}{tab === '使用者' && <UsersTab />}
    </div>
  )
}

const srcName: Record<string, string> = { api: 'API', simulated: '模擬', manual: '手動' }
const todayTW = () => new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Taipei' })

function PriceRow({ p, onSaved, onError }: { p: any; onSaved: () => void; onError: (m: string) => void }) {
  const [val, setVal] = useState('')
  const { confirm } = useConfirm()
  const today = todayTW()
  const save = async () => {
    onError('')
    if (!await confirm({ title: `覆蓋${p.name}價格`, description: `確定把${p.name}今日價格由 ${p.price_twd_per_g} 覆蓋為 ${Number(val)}(NT$/g)?之後自動抓價不會再蓋掉它。`, confirmText: '覆蓋', danger: true })) return
    try { await api(`/api/admin/prices/${p.code}/${today}`, 'PUT', { price_twd_per_g: Number(val) }); setVal(''); onSaved() } catch (e: any) { onError(e.message) }
  }
  return (
    <tr>
      <td className="px-2 py-2">{p.name}</td>
      <td className="px-2">{p.price_twd_per_g.toLocaleString(undefined, { maximumFractionDigits: 4 })}</td>
      <td className="px-2">{srcName[p.source]}{p.is_stale && '(未更新)'}</td>
      <td className="px-2 whitespace-nowrap">{p.price_date}</td>
      <td className="px-2"><Input className="w-32" type="number" step="any" min="0" placeholder="新價格" value={val} onChange={e => setVal(e.target.value)} /></td>
      <td className="px-2"><button className={btnPrimary} disabled={!val || Number(val) <= 0} onClick={save}>覆蓋</button></td>
    </tr>
  )
}

function PricesTab() {
  const { data, error, reload } = useLoad(() => api<any[]>('/api/prices/today'))
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const { confirm } = useConfirm()
  const refresh = async () => {
    setErr(''); setMsg('')
    if (!await confirm({ title: '重新抓取價格', description: '會重新向價格來源抓取金、銀、銅,並重新計算鐵、鎢的模擬價,覆蓋今日的自動價格。手動輸入的價格不受影響。', confirmText: '重抓' })) return
    try { setMsg((await api('/api/admin/prices/refresh', 'POST')).messages.join('\n')); reload() } catch (e: any) { setErr(e.message) } }
  return (
    <Card className="space-y-3">
      <div className="flex items-center gap-2"><h3 className="font-bold">價格維護(今日全部金屬,NT$/g)</h3>
        <button className={btnGhost + ' ml-auto'} onClick={refresh}>立即重抓價格</button></div>
      <p className="rounded-lg bg-amber-50 p-2 text-sm text-amber-800">手動修改,會直接覆蓋今日價格,並標示為「手動」,之後自動抓價不會再蓋掉它。</p>
      <Err msg={error || err} />
      <Table head={['金屬', '目前單價', '來源', '價格日期', '手動輸入新價格', '']}>
        {data?.map(p => <PriceRow key={p.code} p={p} onSaved={reload} onError={setErr} />)}
      </Table>
      {msg && <pre className="rounded bg-muted p-2 text-sm whitespace-pre-wrap">{msg}</pre>}
    </Card>
  )
}

const blankProduct = { name: '', loss_rate: '', processing_fee: '', base_margin: '', is_active: true, materials: [{ material_id: '', grams: '' }], aliases: '' }

function ProductsTab() {
  const { data, error, reload } = useLoad(() => api<any[]>('/api/admin/products'))
  const { data: mats } = useLoad(() => api<any[]>('/api/admin/materials'))
  const [f, setF] = useState<any>(null)
  const [err, setErr] = useState('')
  const edit = (p: any) => { setErr(''); setF({ id: p.id, name: p.name, loss_rate: p.loss_rate * 100, processing_fee: p.processing_fee, base_margin: p.base_margin * 100, is_active: p.is_active,
    materials: p.materials.map((m: any) => ({ material_id: m.material_id, grams: m.grams })), aliases: p.aliases.join('、') }) }
  const save = async () => {
    setErr('')
    if (f.username.length < 4 || f.username.length > 12) return setErr('帳號長度需為 4~12 個字')
    if (!f.id && !f.password) return setErr('新增使用者需要密碼')
    if (f.password && (f.password.length < 4 || f.password.length > 12)) return setErr('密碼長度需為 4~12 個字')
    if (f.password !== f.confirm) return setErr('兩次輸入的密碼不一致')
    const body = { name: f.name, loss_rate: Number(f.loss_rate) / 100, processing_fee: Number(f.processing_fee), base_margin: Number(f.base_margin) / 100, is_active: f.is_active,
      materials: f.materials.map((m: any) => ({ material_id: Number(m.material_id), grams: Number(m.grams) })),
      aliases: String(f.aliases).split(/[、,,\s]+/).filter(Boolean) }
    try { await (f.id ? api(`/api/admin/products/${f.id}`, 'PUT', body) : api('/api/admin/products', 'POST', body)); setF(null); reload() } catch (e: any) { setErr(e.message) }
  }
  const { confirm } = useConfirm()
  const [listErr, setListErr] = useState('')
  const del = async (p: any) => {
    setListErr('')
    if (!await confirm({ title: '刪除商品', description: `確定要刪除「${p.name}」?此操作無法復原。已有單據使用的商品無法刪除,請改為停用。`, confirmText: '刪除', danger: true })) return
    try { await api(`/api/admin/products/${p.id}`, 'DELETE'); reload() } catch (e: any) { setListErr(e.message) }
  }
  const setM = (i: number, k: string, v: string) => setF({ ...f, materials: f.materials.map((m: any, j: number) => (j === i ? { ...m, [k]: v } : m)) })
  const field = (k: string, label: string) => <label className="text-xs text-muted-foreground">{label}<Input type="number" step="any" value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} /></label>
  return (
    <div className="space-y-4">
      <Card>
        <div className="mb-2 flex"><h3 className="font-bold">商品與配料</h3><button className={btnPrimary + ' ml-auto'} onClick={() => { setErr(''); setF({ ...blankProduct }) }}>新增商品</button></div><Err msg={error || listErr} />
        <Table head={['商品', '配料(每件公克)', '損耗', '加工費', '毛利率', '別名', '狀態', '']}>
          {data?.map(p => (
            <tr key={p.id}><td className="px-2 py-2">{p.name}</td>              <td className="px-2 whitespace-nowrap">{p.materials.map((m: any) => `${m.name} ${m.grams}g`).join('、')}</td>
              <td className="px-2">{+(p.loss_rate * 100).toFixed(2)}%</td><td className="px-2">{p.processing_fee}</td><td className="px-2">{+(p.base_margin * 100).toFixed(2)}%</td>
              <td className="px-2">{p.aliases.join('、')}</td><td className="px-2">{p.is_active ? '啟用' : '停用'}</td>
              <td className="px-2 whitespace-nowrap"><button className={btnGhost} onClick={() => edit(p)}>編輯</button> <button className={btnDanger} onClick={() => del(p)}>刪除</button></td></tr>
          ))}
        </Table>
      </Card>
      <Dialog open={!!f} onOpenChange={o => { if (!o) setF(null) }}>
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
          <DialogHeader><DialogTitle>{f?.id ? '編輯商品' : '新增商品'}</DialogTitle></DialogHeader>
          {f && (
            <div className="space-y-2">
            <Input placeholder="商品名稱" value={f.name} onChange={e => setF({ ...f, name: e.target.value })} />
            <div className="grid grid-cols-3 gap-2">{field('loss_rate', '損耗率(%)')}{field('processing_fee', '加工費/件(NT$)')}{field('base_margin', '基準毛利率(%)')}</div>
            <div className="space-y-1"><div className="text-xs text-muted-foreground">配料(1 件需要幾公克)</div>
              {f.materials.map((m: any, i: number) => (
                <div key={i} className="flex gap-2">
                  <Select value={m.material_id} onChange={v => setM(i, 'material_id', v)} placeholder="金屬" options={(mats ?? []).map(x => ({ value: x.id, label: x.name }))} />
                  <Input className="w-32" type="number" step="any" min="0" placeholder="公克/件" value={m.grams} onChange={e => setM(i, 'grams', e.target.value)} />
                  {f.materials.length > 1 && <button className={btnGhost} onClick={() => setF({ ...f, materials: f.materials.filter((_: any, j: number) => j !== i) })}>✕</button>}
                </div>
              ))}
              <button className={btnGhost} onClick={() => setF({ ...f, materials: [...f.materials, { material_id: '', grams: '' }] })}>+ 配料</button></div>
            <Input placeholder="別名(用「、」分隔)" value={f.aliases} onChange={e => setF({ ...f, aliases: e.target.value })} />
            <CheckField checked={f.is_active} onChange={v => setF({ ...f, is_active: v })}>啟用</CheckField>
              <Err msg={err} />
            </div>
          )}
          <DialogFooter>
            <button className={btnGhost} onClick={() => setF(null)}>取消</button>
            <button className={btnPrimary} disabled={!f?.name.trim()} onClick={save}>儲存</button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

function SettingsTab() {
  const { data, error } = useLoad(() => api<any>('/api/admin/settings'))
  const [f, setF] = useState<any>(null)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const cur = f ?? (data && { thr: data.alert_threshold * 100, tiers: data.discount_tiers.map(([m, d]: number[]) => ({ min: m, disc: +(d * 100).toFixed(4) })) })
  if (!cur) return <Err msg={error} />
  const set = (v: any) => setF({ ...cur, ...v })
  const save = async () => {
    setErr(''); setMsg('')
    try {
      await api('/api/admin/settings', 'PUT', { alert_threshold: Number(cur.thr) / 100, discount_tiers: cur.tiers.map((t: any) => [Number(t.min), (Number(t.disc) / 100).toFixed(6)]) })
      setMsg('已儲存(只影響之後新增的報價單)')
    } catch (e: any) { setErr(e.message) }
  }
  return (
    <Card className="max-w-xl space-y-2"><h3 className="font-bold">報價規則</h3>
      <label className="block text-xs text-muted-foreground">漲跌提醒門檻(%)<Input type="number" step="any" value={cur.thr} onChange={e => set({ thr: e.target.value })} /></label>
      <div className="text-xs text-muted-foreground">量大折扣(數量 ≥ 起始值時,毛利率扣的百分點)</div>
      {cur.tiers.map((t: any, i: number) => (
        <div key={i} className="flex items-center gap-2 text-sm">≥<Input className="w-24" type="number" value={t.min} onChange={e => set({ tiers: cur.tiers.map((x: any, j: number) => (j === i ? { ...x, min: e.target.value } : x)) })} />件 −
          <Input className="w-20" type="number" step="any" value={t.disc} onChange={e => set({ tiers: cur.tiers.map((x: any, j: number) => (j === i ? { ...x, disc: e.target.value } : x)) })} />%</div>
      ))}
      <button className={btnGhost} onClick={() => set({ tiers: [...cur.tiers, { min: '', disc: '' }] })}>+ 級距</button>
      <Err msg={err} />{msg && <p className="text-sm text-green-700">{msg}</p>}<div><button className={btnPrimary} onClick={save}>儲存</button></div>
    </Card>
  )
}

function UsersTab() {
  const { user: me } = useAuth()
  const roles = manageable[me!.role] ?? []
  const { data, error, reload } = useLoad(() => api<any[]>('/api/admin/users'))
  const [f, setF] = useState<any>(null)
  const [err, setErr] = useState('')
  const open = (u?: any) => { setErr(''); setF(u ? { ...u, email: u.email ?? '', password: '', confirm: '' } : { name: '', username: '', email: '', role: roles[roles.length - 1], is_active: true, password: '', confirm: '' }) }
  const save = async () => {
    setErr('')
    const body = { name: f.name, username: f.username, email: f.email || null, role: f.role, is_active: f.is_active, password: f.password || null }
    try { await (f.id ? api(`/api/admin/users/${f.id}`, 'PUT', body) : api('/api/admin/users', 'POST', body)); setF(null); reload() } catch (e: any) { setErr(e.message) }
  }
  const { confirm } = useConfirm()
  const [listErr, setListErr] = useState('')
  const del = async (u: any) => {
    setListErr('')
    if (!await confirm({ title: '刪除使用者', description: `確定要刪除「${u.name}」(帳號 ${u.username})?此操作無法復原。已有單據的使用者無法刪除,請改為停用。`, confirmText: '刪除', danger: true })) return
    try { await api(`/api/admin/users/${u.id}`, 'DELETE'); reload() } catch (e: any) { setListErr(e.message) }
  }
  return (
    <Card>
      <div className="mb-2 flex"><h3 className="font-bold">使用者</h3><button className={btnPrimary + ' ml-auto'} onClick={() => open()}>新增使用者</button></div><Err msg={error || listErr} />
      <Table head={['姓名', '帳號', '信箱', '角色', '狀態', '']}>
        {data?.map(u => <tr key={u.id}><td className="px-2 py-2">{u.name}</td><td className="px-2">{u.username}</td><td className="px-2">{u.email}</td><td className="px-2">{roleName[u.role as keyof typeof roleName]}</td><td className="px-2">{u.is_active ? '啟用' : '停用'}</td>
          <td className="px-2 whitespace-nowrap">{roles.includes(u.role) ? <><button className={btnGhost} onClick={() => open(u)}>編輯</button> <button className={btnDanger} onClick={() => del(u)}>刪除</button></> : <span className="text-xs text-muted-foreground">{u.id === me?.id ? '目前登入的帳號' : '無權限'}</span>}</td></tr>)}
      </Table>
      <Dialog open={!!f} onOpenChange={o => { if (!o) setF(null) }}>
        <DialogContent>
          <DialogHeader><DialogTitle>{f?.id ? '編輯使用者' : '新增使用者'}</DialogTitle></DialogHeader>
          {f && (
            <div className="space-y-2">
              <Input placeholder="姓名" value={f.name} onChange={e => setF({ ...f, name: e.target.value })} />
              <Input placeholder="帳號(登入用,英數字,4~12 碼)" autoComplete="off" value={f.username} onChange={e => setF({ ...f, username: e.target.value })} />
              <Input type="email" placeholder="信箱(選填,收通知用)" value={f.email} onChange={e => setF({ ...f, email: e.target.value })} />
              <Select value={f.role} disabled={roles.length === 1} onChange={v => setF({ ...f, role: v })} options={roles.map(r => ({ value: r, label: roleName[r] }))} />
              <PasswordInput autoComplete="new-password" placeholder={f.id ? '新密碼(4~12 碼,不改請留空)' : '密碼(4~12 碼)'} value={f.password} onChange={e => setF({ ...f, password: e.target.value })} />
              <PasswordInput autoComplete="new-password" placeholder="再次確認密碼" value={f.confirm} onChange={e => setF({ ...f, confirm: e.target.value })} />
              <CheckField checked={f.is_active} onChange={v => setF({ ...f, is_active: v })}>啟用</CheckField>
              <Err msg={err} />
            </div>
          )}
          <DialogFooter>
            <button className={btnGhost} onClick={() => setF(null)}>取消</button>
            <button className={btnPrimary} disabled={!f?.name.trim() || !f?.username.trim()} onClick={save}>儲存</button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  )
}
