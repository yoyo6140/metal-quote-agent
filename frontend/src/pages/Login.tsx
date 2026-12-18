import { Input } from '@/components/ui/input'
import { EyeIcon, EyeOffIcon } from 'lucide-react'
import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { btnPrimary, Card, Err } from '../ui'

const demo = [['admin', '主管'], ['manager', '經理'], ['sales', '業務']]
const DEMO_PASSWORD = 'demo1234'

export default function Login() {
  const { user, login } = useAuth()
  const nav = useNavigate()
  const [username, setUsername] = useState('sales')
  const [password, setPassword] = useState(DEMO_PASSWORD)
  const [showPw, setShowPw] = useState(false)
  const [error, setError] = useState('')
  if (user) return <Navigate to="/overview" replace />
  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <Card className="w-full max-w-sm space-y-3 border-t-4 border-gold shadow-md">
        <h1 className="flex items-center gap-2 text-lg font-bold text-primary"><span className="inline-block size-3 rotate-45 rounded-[2px] bg-gold" />金屬報價系統</h1>
        <form className="space-y-3" onSubmit={async e => {
          e.preventDefault()
          if (!username.trim()) return setError('請輸入帳號')
          if (!password) return setError('請輸入密碼')
          if (username.trim().length < 4 || username.trim().length > 12) return setError('帳號長度需為 4~12 個字')
          if (password.length < 4 || password.length > 12) return setError('密碼長度需為 4~12 個字')
          setError('')
          try { await login(username.trim(), password); nav('/overview') } catch (x: any) { setError(x.message) }
        }}>
          <Input value={username} onChange={e => setUsername(e.target.value)} placeholder="帳號" />
          <div className="relative">
            <Input className="pr-9" type={showPw ? 'text' : 'password'} value={password} onChange={e => setPassword(e.target.value)} placeholder="密碼" />
            <button type="button" aria-label={showPw ? '隱藏密碼' : '顯示密碼'} title={showPw ? '隱藏密碼' : '顯示密碼'}
              className="absolute inset-y-0 right-0 flex w-9 items-center justify-center text-muted-foreground hover:text-foreground"
              onClick={() => setShowPw(v => !v)}>
              {showPw ? <EyeOffIcon className="size-4" /> : <EyeIcon className="size-4" />}
            </button>
          </div>
          <Err msg={error} />
          <button className={btnPrimary + ' w-full'}>登入</button>
        </form>
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">展示帳號:
          {demo.map(([e, n]) => (
            <button key={e} type="button" title={`帶入 ${e} 的帳號與密碼`}
              className="cursor-pointer rounded-full border border-border px-3 py-1 text-foreground transition-colors hover:border-primary hover:bg-primary/10 hover:text-primary"
              onClick={() => { setUsername(e); setPassword(DEMO_PASSWORD); setError('') }}>{n}</button>
          ))}
        </div>
      </Card>
    </div>
  )
}
