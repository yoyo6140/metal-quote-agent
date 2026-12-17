import { type ReactNode, useEffect, useState } from 'react'
import { Badge as SBadge } from '@/components/ui/badge'
import { buttonVariants } from '@/components/ui/button'
import { Card as SCard } from '@/components/ui/card'
import { Table as STable, TableBody, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { cn } from '@/lib/utils'

// 按鈕樣式字串:套在 <button className=...>,底層是 shadcn 的 buttonVariants
export const btnPrimary = buttonVariants({ variant: 'default', size: 'default' })
export const btnGhost = buttonVariants({ variant: 'outline', size: 'default' })
export const btnDanger = buttonVariants({ variant: 'destructive', size: 'default' })
const colors: Record<string, string> = {
  待審核: 'bg-gold/25 text-gold-foreground', 已核可: 'bg-emerald-100 text-emerald-800', 已拒絕: 'bg-red-100 text-red-800',
  已轉單: 'bg-muted text-muted-foreground', 已下單: 'bg-sky-100 text-sky-800', 生產中: 'bg-indigo-100 text-indigo-800',
  已出貨: 'bg-cyan-100 text-cyan-800', 已交付: 'bg-emerald-100 text-emerald-800', 已取消: 'bg-muted text-muted-foreground',
}
export const Badge = ({ s }: { s: string }) => <SBadge variant="secondary" className={colors[s]}>{s}</SBadge>

export const Card = ({ children, className = '' }: { children: ReactNode; className?: string }) =>
  <SCard className={cn('px-4', className)}>{children}</SCard>

export const Err = ({ msg }: { msg: string }) => (msg ? <p className="rounded-lg bg-destructive/10 p-2 text-sm text-destructive">{msg}</p> : null)

export function useLoad<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState('')
  const [tick, setTick] = useState(0)
  useEffect(() => { fn().then(setData).catch(e => setError(e.message)) }, [...deps, tick]) // eslint-disable-line react-hooks/exhaustive-deps
  return { data, error, reload: () => setTick(t => t + 1), setData }
}

export const Table = ({ head, children }: { head: string[]; children: ReactNode }) => (
  <STable>
    <TableHeader className="bg-muted/60"><TableRow>{head.map(h => <TableHead key={h} className="whitespace-nowrap">{h}</TableHead>)}</TableRow></TableHeader>
    <TableBody>{children}</TableBody>
  </STable>
)
