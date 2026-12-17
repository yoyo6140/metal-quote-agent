import { Link } from 'react-router-dom'
import { money } from '../api'
import { useAuth } from '../auth'
import { Badge, Card, Err, Table, useLoad } from '../ui'
import { api } from '../api'

export default function Quotes() {
  const { user } = useAuth()
  const { data, error } = useLoad(() => api<any[]>('/api/quotes'))
  const pending = data?.filter(q => q.status === '待審核') ?? []
  return (
    <div className="space-y-4">
      <Err msg={error} />
      {user!.role !== 'sales' && pending.length > 0 && (
        <Card className="border-amber-300 bg-amber-50 text-sm">有 {pending.length} 張報價待審核:
          {pending.map(q => <Link key={q.id} className="ml-2 text-primary underline" to={`/quotes/${q.id}`}>{q.quote_no}</Link>)}
        </Card>
      )}
      <Card>
        <div className="mb-2 flex items-center"><h2 className="font-bold">報價紀錄</h2>
          <Link to="/quotes/new" className="ml-auto rounded-md bg-primary px-3 py-1.5 text-sm text-primary-foreground">新增報價</Link></div>
        <Table head={['報價單號', '業務', '價格日期', '合計', '狀態', '']}>
          {data?.map(q => (
            <tr key={q.id}>
              <td className="px-2 py-2"><Link className="text-primary underline" to={`/quotes/${q.id}`}>{q.quote_no}</Link>{q.source === 'ai' && ' 🤖'}</td>
              <td className="px-2">{q.sales_name}</td><td className="px-2">{q.price_date}</td>
              <td className="px-2">{money(q.total_amount)}</td><td className="px-2"><Badge s={q.status} /></td>
              <td className="px-2 text-xs text-amber-700">{q.alerts.length > 0 && '⚠ 金屬漲跌'}</td>
            </tr>
          ))}
        </Table>
        {data?.length === 0 && <p className="p-4 text-center text-sm text-muted-foreground/70">尚無報價</p>}
      </Card>
    </div>
  )
}
