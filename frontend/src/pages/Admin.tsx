import { Input } from '@/components/ui/input'
import { Select, CheckField } from '@/components/form'
import { useState } from 'react'
import { api, roleName } from '../api'
import { btnDanger, btnGhost, btnPrimary, Card, Err, Table, useLoad } from '../ui'

const tabs = ['價格', '商品', '規則', '使用者'] as const
type Tab = (typeof tabs)[number]

export default function Admin() {
  const [tab, setTab] = useState<Tab>('價格')
  return (
    <div className="space-y-4">
      <div className="flex gap-2">{tabs.map(t => <button key={t} className={t === tab ? btnPrimary : btnGhost} onClick={() => setTab(t)}>{t}</button>)}</div>
      {tab === '價格' && <PricesTab />}{tab === '商品' && <ProductsTab />}{tab === '規則' && <SettingsTab />}{tab === '使用者' && <UsersTab />}
    </div>
  )
}

function PricesTab() {
  const { data: mats } = useLoad(() => api<any[]>('/api/admin/materials'))
  const [code, setCode] = useState('AU')
  const [val, setVal] = useState('')
  const [date, setDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const run = async (fn: () => Promise<string>) => { setErr(''); setMsg(''); try { setMsg(await fn()) } catch (e: any) { setErr(e.message) } }
  return (
    <Card className="space-y-3">
      <h3 className="font-bold">價格維護</h3>
      <button className={btnGhost} onClick={() => run(async () => (await api('/api/admin/prices/refresh', 'POST')).messages.join('\n'))}>立即重抓今日價格</button>
      <div className="flex flex-wrap gap-2">
        <Select className="w-32" value={code} onChange={setCode} options={(mats ?? []).map(m => ({ value: m.code, label: m.name }))} />
        <Input className="w-40" type="date" value={date} onChange={e => setDate(e.target.value)} />
        <Input className="w-40" type="number" step="any" placeholder="NT$/g" value={val} onChange={e => setVal(e.target.value)} />
        <button className={btnPrimary} disabled={!val} onClick={() => run(async () => { await api(`/api/admin/prices/${code}/${date}`, 'PUT', { price_twd_per_g: Number(val) }); return '已儲存(來源:手動,優先於自動價格)' })}>手動輸入價格</button>
      </div>
      <Err msg={err} />{msg && <pre className="rounded bg-muted p-2 text-sm whitespace-pre-wrap">{msg}</pre>}
    </Card>
  )
}

const blankProduct = { name: '', unit_weight_g: '', loss_rate: '', processing_fee: '', base_margin: '', is_active: true, materials: [{ material_id: '', ratio: '' }], aliases: '' }

function ProductsTab() {
  const { data, error, reload } = useLoad(() => api<any[]>('/api/admin/products'))
  const { data: mats } = useLoad(() => api<any[]>('/api/admin/materials'))
  const [f, setF] = useState<any>(null)
  const [err, setErr] = useState('')
  const edit = (p: any) => setF({ id: p.id, name: p.name, unit_weight_g: p.unit_weight_g, loss_rate: p.loss_rate * 100, processing_fee: p.processing_fee, base_margin: p.base_margin * 100, is_active: p.is_active,
    materials: p.materials.map((m: any) => ({ material_id: m.material_id, ratio: +(m.ratio * 100).toFixed(4) })), aliases: p.aliases.join('、') })
  const save = async () => {
    setErr('')
    const body = { name: f.name, unit_weight_g: Number(f.unit_weight_g), loss_rate: Number(f.loss_rate) / 100, processing_fee: Number(f.processing_fee), base_margin: Number(f.base_margin) / 100, is_active: f.is_active,
      // 比例以字串送出避免浮點誤差(加總須剛好 100%)
      materials: f.materials.map((m: any) => ({ material_id: Number(m.material_id), ratio: (Number(m.ratio) / 100).toFixed(6) })),
      aliases: String(f.aliases).split(/[、,,\s]+/).filter(Boolean) }
    try { await (f.id ? api(`/api/admin/products/${f.id}`, 'PUT', body) : api('/api/admin/products', 'POST', body)); setF(null); reload() } catch (e: any) { setErr(e.message) }
  }
  const del = async (p: any) => { if (!confirm(`刪除「${p.name}」?`)) return; try { await api(`/api/admin/products/${p.id}`, 'DELETE'); reload() } catch (e: any) { alert(e.message) } }
  const setM = (i: number, k: string, v: string) => setF({ ...f, materials: f.materials.map((m: any, j: number) => (j === i ? { ...m, [k]: v } : m)) })
  const field = (k: string, label: string) => <label className="text-xs text-muted-foreground">{label}<Input type="number" step="any" value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} /></label>
  return (
    <div className="space-y-4">
      <Card>
        <div className="mb-2 flex"><h3 className="font-bold">商品與配料</h3><button className={btnPrimary + ' ml-auto'} onClick={() => setF({ ...blankProduct })}>新增商品</button></div><Err msg={error} />
        <Table head={['商品', '重量(g)', '配料', '損耗', '加工費', '毛利率', '別名', '狀態', '']}>
          {data?.map(p => (
            <tr key={p.id}><td className="px-2 py-2">{p.name}</td><td className="px-2">{p.unit_weight_g}</td>
              <td className="px-2 whitespace-nowrap">{p.materials.map((m: any) => `${m.name}${+(m.ratio * 100).toFixed(2)}%`).join(' ')}</td>
              <td className="px-2">{+(p.loss_rate * 100).toFixed(2)}%</td><td className="px-2">{p.processing_fee}</td><td className="px-2">{+(p.base_margin * 100).toFixed(2)}%</td>
              <td className="px-2">{p.aliases.join('、')}</td><td className="px-2">{p.is_active ? '啟用' : '停用'}</td>
              <td className="px-2 whitespace-nowrap"><button className={btnGhost} onClick={() => edit(p)}>編輯</button> <button className={btnDanger} onClick={() => del(p)}>刪除</button></td></tr>
          ))}
        </Table>
      </Card>
      {f && (
        <Card className="space-y-2"><h3 className="font-bold">{f.id ? '編輯商品' : '新增商品'}</h3>
          <Input placeholder="商品名稱" value={f.name} onChange={e => setF({ ...f, name: e.target.value })} />
          <div className="grid grid-cols-2 gap-2 md:grid-cols-4">{field('unit_weight_g', '每件重量(g)')}{field('loss_rate', '損耗率(%)')}{field('processing_fee', '加工費/件(NT$)')}{field('base_margin', '基準毛利率(%)')}</div>
          <div className="space-y-1"><div className="text-xs text-muted-foreground">配料比例(加總須為 100%)</div>
            {f.materials.map((m: any, i: number) => (
              <div key={i} className="flex gap-2">
                <Select value={m.material_id} onChange={v => setM(i, 'material_id', v)} placeholder="金屬" options={(mats ?? []).map(x => ({ value: x.id, label: x.name }))} />
                <Input className="w-28" type="number" step="any" placeholder="%" value={m.ratio} onChange={e => setM(i, 'ratio', e.target.value)} />
                {f.materials.length > 1 && <button className={btnGhost} onClick={() => setF({ ...f, materials: f.materials.filter((_: any, j: number) => j !== i) })}>✕</button>}
              </div>
            ))}
            <button className={btnGhost} onClick={() => setF({ ...f, materials: [...f.materials, { material_id: '', ratio: '' }] })}>+ 配料</button></div>
          <Input placeholder="別名(用「、」分隔)" value={f.aliases} onChange={e => setF({ ...f, aliases: e.target.value })} />
          <CheckField checked={f.is_active} onChange={v => setF({ ...f, is_active: v })}>啟用</CheckField>
          <Err msg={err} /><div className="flex gap-2"><button className={btnPrimary} onClick={save}>儲存</button><button className={btnGhost} onClick={() => setF(null)}>取消</button></div>
        </Card>
      )}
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
      setMsg('已儲存(只影響之後建立的報價)')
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
  const { data, error, reload } = useLoad(() => api<any[]>('/api/admin/users'))
  const [f, setF] = useState<any>(null)
  const [err, setErr] = useState('')
  const save = async () => {
    setErr('')
    const body = { name: f.name, email: f.email, role: f.role, is_active: f.is_active, password: f.password || null }
    try { await (f.id ? api(`/api/admin/users/${f.id}`, 'PUT', body) : api('/api/admin/users', 'POST', body)); setF(null); reload() } catch (e: any) { setErr(e.message) }
  }
  const del = async (u: any) => { if (!confirm(`刪除使用者「${u.name}」?`)) return; try { await api(`/api/admin/users/${u.id}`, 'DELETE'); reload() } catch (e: any) { alert(e.message) } }
  return (
    <div className="space-y-4">
      <Card>
        <div className="mb-2 flex"><h3 className="font-bold">使用者</h3><button className={btnPrimary + ' ml-auto'} onClick={() => setF({ name: '', email: '', role: 'sales', is_active: true, password: '' })}>新增使用者</button></div><Err msg={error} />
        <Table head={['姓名', 'Email', '角色', '狀態', '']}>
          {data?.map(u => <tr key={u.id}><td className="px-2 py-2">{u.name}</td><td className="px-2">{u.email}</td><td className="px-2">{roleName[u.role as keyof typeof roleName]}</td><td className="px-2">{u.is_active ? '啟用' : '停用'}</td>
            <td className="px-2 whitespace-nowrap"><button className={btnGhost} onClick={() => setF({ ...u, password: '' })}>編輯</button> <button className={btnDanger} onClick={() => del(u)}>刪除</button></td></tr>)}
        </Table>
      </Card>
      {f && (
        <Card className="max-w-xl space-y-2"><h3 className="font-bold">{f.id ? '編輯使用者' : '新增使用者'}</h3>
          <Input placeholder="姓名" value={f.name} onChange={e => setF({ ...f, name: e.target.value })} />
          <Input placeholder="Email(登入帳號)" value={f.email} onChange={e => setF({ ...f, email: e.target.value })} />
          <Select value={f.role} onChange={v => setF({ ...f, role: v })} options={[{ value: 'sales', label: '業務' }, { value: 'manager', label: '經理' }, { value: 'admin', label: '主管' }]} />
          <Input type="password" placeholder={f.id ? '新密碼(不改請留空)' : '密碼(至少 6 碼)'} value={f.password} onChange={e => setF({ ...f, password: e.target.value })} />
          <CheckField checked={f.is_active} onChange={v => setF({ ...f, is_active: v })}>啟用</CheckField>
          <Err msg={err} /><div className="flex gap-2"><button className={btnPrimary} onClick={save}>儲存</button><button className={btnGhost} onClick={() => setF(null)}>取消</button></div>
        </Card>
      )}
    </div>
  )
}
