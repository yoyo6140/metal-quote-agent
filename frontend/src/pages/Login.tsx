import { Input } from '@/components/ui/input'
import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { btnPrimary, Card, Err } from '../ui'

const demo = [['admin@demo.com', '主管'], ['manager@demo.com', '經理'], ['sales@demo.com', '業務']]

export default function Login() {
  const { user, login } = useAuth()
  const nav = useNavigate()
  const [email, setEmail] = useState('sales@demo.com')
  const [password, setPassword] = useState('demo1234')
  const [error, setError] = useState('')
  if (user) return <Navigate to="/quotes" replace />
  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <Card className="w-full max-w-sm space-y-3 border-t-4 border-gold shadow-md">
        <h1 className="flex items-center gap-2 text-lg font-bold text-primary"><span className="inline-block size-3 rotate-45 rounded-[2px] bg-gold" />金屬報價系統</h1>
        <form className="space-y-3" onSubmit={async e => { e.preventDefault(); try { await login(email, password); nav('/quotes') } catch (x: any) { setError(x.message) } }}>
          <Input value={email} onChange={e => setEmail(e.target.value)} placeholder="Email" />
          <Input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="密碼" />
          <Err msg={error} />
          <button className={btnPrimary + ' w-full'}>登入</button>
        </form>
        <div className="text-xs text-muted-foreground">展示帳號(密碼 demo1234):
          {demo.map(([e, n]) => <button key={e} className="ml-2 underline" onClick={() => setEmail(e)}>{n}</button>)}
        </div>
      </Card>
    </div>
  )
}
