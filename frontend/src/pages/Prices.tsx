import { api, pct } from '../api'
import { Card, Err, Table, useLoad } from '../ui'

const srcName: Record<string, string> = { api: 'API', simulated: '模擬', manual: '手動' }

export default function Prices() {
  const { data, error } = useLoad(() => api<any[]>('/api/prices/today'))
  return (
    <Card><h2 className="mb-2 font-bold">今日金屬價格(NT$/g)</h2><Err msg={error} />
      <Table head={['金屬', '價格日期', '單價', '較前日', '來源', '']}>
        {data?.map(p => (
          <tr key={p.code}>
            <td className="px-2 py-2">{p.name}</td><td className="px-2">{p.price_date}</td><td className="px-2">{p.price_twd_per_g.toLocaleString(undefined, { maximumFractionDigits: 4 })}</td>
            <td className={`px-2 ${p.alert ? 'font-bold text-amber-700' : ''}`}>{pct(p.change_pct, 2)}{p.alert && ' ⚠'}</td>
            <td className="px-2">{srcName[p.source]}</td><td className="px-2 text-xs text-amber-700">{p.is_stale && '價格未更新'}</td>
          </tr>
        ))}
      </Table>
      <p className="mt-2 text-xs text-muted-foreground">鐵、鎢為模擬價格。</p>
    </Card>
  )
}
