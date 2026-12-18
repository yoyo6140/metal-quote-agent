import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'

// 通知狀態有變(已讀)時,通知鈴鐺與總覽頁一起重新載入
export const NOTIF_EVENT = 'mqa:notif-changed'
export const markRead = (n: { id: number; kind: string }) => api(`/api/overview/notifications/${n.kind === 'price' ? 'price/' : ''}${n.id}/read`, 'POST').then(() => window.dispatchEvent(new Event(NOTIF_EVENT)))

// 手動調價通知的說明文字,例如「銀 41.27 → 45」
export const priceText = (n: any) => `${n.material} ${n.old_price ?? '無'} → ${n.new_price}`

const fmtTime = (s: string | null) => (s ? new Date(s).toLocaleString('sv-SE', { timeZone: 'Asia/Taipei' }).slice(5, 16) : '')

export function NotificationBell() {
  const nav = useNavigate()
  const [open, setOpen] = useState(false)
  const [data, setData] = useState<{ count: number; items: any[] }>({ count: 0, items: [] })
  const box = useRef<HTMLDivElement>(null)

  const load = useCallback(() => { api<{ count: number; items: any[] }>('/api/overview/notifications/unread').then(setData).catch(() => {}) }, [])
  useEffect(() => {
    load()
    const t = setInterval(load, 30000)
    window.addEventListener(NOTIF_EVENT, load)
    return () => { clearInterval(t); window.removeEventListener(NOTIF_EVENT, load) }
  }, [load])
  useEffect(() => {
    const close = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  const openItem = async (n: any) => { setOpen(false); await markRead(n).catch(() => {}); nav(n.kind === 'price' ? '/prices' : `/orders/${n.order_id}`) }

  return (
    <div ref={box} className="relative">
      <button aria-label="通知" className="relative cursor-pointer rounded-md p-1.5 hover:bg-white/10" onClick={() => { setOpen(!open); load() }}>
        <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9" /><path d="M13.7 21a2 2 0 0 1-3.4 0" />
        </svg>
        {data.count > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex min-w-4 items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold leading-4 text-white">
            {data.count > 99 ? '99+' : data.count}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 top-full z-20 mt-2 w-80 max-w-[90vw] rounded-lg border bg-card text-card-foreground shadow-lg">
          <div className="border-b px-3 py-2 text-sm font-bold">未讀通知({data.count})</div>
          {data.items.length === 0 ? (
            <p className="p-4 text-center text-sm text-muted-foreground">沒有未讀通知</p>
          ) : (
            <ul className="max-h-80 divide-y overflow-y-auto">
              {data.items.map(n => (
                <li key={`${n.kind}-${n.id}`}>
                  <button className="flex w-full cursor-pointer items-start gap-2 px-3 py-2 text-left text-sm hover:bg-muted" onClick={() => openItem(n)}>
                    <span className="mt-1.5 size-2 shrink-0 rounded-full bg-red-500" />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">{n.kind === 'price' ? `金屬手動調價・${priceText(n)}` : `${n.order_no}・${n.from_status ? `${n.from_status} → ` : ''}${n.to_status}`}</span>
                      <span className="block truncate text-xs text-muted-foreground">{n.kind === 'price' ? '' : `${n.customer_name}・`}{n.changed_by}・{fmtTime(n.changed_at)}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <button className="w-full cursor-pointer border-t px-3 py-2 text-center text-sm text-primary hover:bg-muted" onClick={() => { setOpen(false); nav('/overview') }}>查看全部通知</button>
        </div>
      )}
    </div>
  )
}
