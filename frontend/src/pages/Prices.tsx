import { Link } from 'react-router-dom'
import { api, pct } from '../api'
import { useAuth } from '../auth'
import { btnGhost, Card, Err, Table, useLoad } from '../ui'

const srcName: Record<string, string> = { api: 'API', simulated: '模擬', manual: '手動' }

export default function Prices() {
  const { user } = useAuth()
  const { data, error } = useLoad(() => api<any[]>('/api/prices/today'))
  return (
    <Card>
      <div className="mb-2 flex items-center">
        <h2 className="font-bold">今日金屬價格(NT$/g)</h2>
        {user?.role === 'admin' && <Link to="/admin" className={btnGhost + ' ml-auto'}>前往設定</Link>}
      </div>
      <Err msg={error} />
      <Table head={['金屬', '價格日期', '單價', '較前日', '來源', '更新時間', '']}>
        {data?.map(p => (
          <tr key={p.code}>
            <td className="px-2 py-2">{p.name}</td><td className="px-2">{p.price_date}</td><td className="px-2">{p.price_twd_per_g.toLocaleString(undefined, { maximumFractionDigits: 6 })}</td>
            <td className="px-2">{pct(p.change_pct, 2)}</td>
            <td className="px-2">{srcName[p.source]}</td><td className="px-2 text-xs text-muted-foreground">{p.updated_at && new Date(p.updated_at).toLocaleString('zh-TW', { hour12: false })}</td><td className="px-2 text-xs text-amber-700">{p.is_stale && '價格未更新'}</td>
          </tr>
        ))}
      </Table>
      <p className="mt-2 text-xs text-muted-foreground">金、銀、銅每天 9:00、12:00、17:00 自動向 gold-api.com 更新;鐵、鎢為模擬價格,每天更新一次。</p>
    </Card>
  )
}
