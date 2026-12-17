import { Link } from 'react-router-dom'
import { api, money } from '../api'
import { Badge, Card, Err, Table, useLoad } from '../ui'

export default function Orders() {
  const { data, error } = useLoad(() => api<any[]>('/api/orders'))
  return (
    <Card><h2 className="mb-2 font-bold">訂單紀錄</h2><Err msg={error} />
      <Table head={['訂單編號', '報價', '客戶', '業務', '合計', '狀態']}>
        {data?.map(o => (
          <tr key={o.id}>
            <td className="px-2 py-2"><Link className="text-primary underline" to={`/orders/${o.id}`}>{o.order_no}</Link></td>
            <td className="px-2">{o.quote_no}</td><td className="px-2">{o.customer_name}</td><td className="px-2">{o.sales_name}</td>
            <td className="px-2">{money(o.total_amount)}</td><td className="px-2"><Badge s={o.status} /></td>
          </tr>
        ))}
      </Table>
      {data?.length === 0 && <p className="p-4 text-center text-sm text-muted-foreground/70">尚無訂單</p>}
    </Card>
  )
}
