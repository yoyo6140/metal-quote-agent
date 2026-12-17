import { useState } from 'react'
import { api, pct } from '../api'
import { Card, Err, Table, useLoad } from '../ui'

const srcName: Record<string, string> = { api: 'API', simulated: '模擬', manual: '手動' }

function Spark({ rows }: { rows: any[] }) {
  if (rows.length < 2) return <p className="text-sm text-muted-foreground/70">資料不足,至少需要兩天的價格</p>
  const v = rows.map(r => r.price_twd_per_g), min = Math.min(...v), max = Math.max(...v), span = max - min || 1
  const pts = v.map((y, i) => `${(i / (v.length - 1)) * 300},${50 - ((y - min) / span) * 46 - 2}`).join(' ')
  return <svg viewBox="0 0 300 50" className="h-24 w-full"><polyline points={pts} fill="none" stroke="#2563eb" strokeWidth="2" /></svg>
}

export default function Prices() {
  const { data, error } = useLoad(() => api<any[]>('/api/prices/today'))
  const [code, setCode] = useState('AU')
  const { data: hist } = useLoad(() => api<any[]>(`/api/prices/history?material=${code}&days=30`), [code])
  return (
    <div className="space-y-4">
      <Card><h2 className="mb-2 font-bold">今日金屬價格(NT$/g)</h2><Err msg={error} />
        <Table head={['金屬', '價格日期', '單價', '較前日', '來源', '']}>
          {data?.map(p => (
            <tr key={p.code} className="cursor-pointer hover:bg-background" onClick={() => setCode(p.code)}>
              <td className="px-2 py-2">{p.name}</td><td className="px-2">{p.price_date}</td><td className="px-2">{p.price_twd_per_g.toLocaleString(undefined, { maximumFractionDigits: 4 })}</td>
              <td className={`px-2 ${p.alert ? 'font-bold text-amber-700' : ''}`}>{pct(p.change_pct, 2)}{p.alert && ' ⚠'}</td>
              <td className="px-2">{srcName[p.source]}</td><td className="px-2 text-xs text-amber-700">{p.is_stale && '價格未更新'}</td>
            </tr>
          ))}
        </Table>
        <p className="mt-2 text-xs text-muted-foreground">鐵、鎢為模擬價格。點選列可看近 30 日走勢。</p>
      </Card>
      <Card><h3 className="mb-2 font-bold">{data?.find(p => p.code === code)?.name} 近 30 日走勢</h3>{hist && <Spark rows={hist} />}</Card>
    </div>
  )
}
