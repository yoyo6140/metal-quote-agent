export type Role = 'admin' | 'manager' | 'sales'
export interface User { id: number; name: string; username: string; email: string | null; role: Role; is_active: boolean }

const KEY = 'mqa_token'
export const getToken = () => localStorage.getItem(KEY)
export const setToken = (t: string | null) => (t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY))

export async function api<T = any>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: { 'Content-Type': 'application/json', ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (res.status === 401 && !path.includes('/auth/login')) { setToken(null); location.href = '/login' }
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const d = data.detail
    throw new Error(typeof d === 'string' ? d : Array.isArray(d) ? d.map((x: any) => x.msg).join(';') : '發生錯誤')
  }
  return data
}

export const money = (n: number) => 'NT$' + Math.round(n).toLocaleString()
export const price = (n: number) => n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
// 公克數:超過 1000 g 改用公斤顯示
export const grams = (g: number) => (g >= 1000 ? `${(g / 1000).toLocaleString(undefined, { maximumFractionDigits: 3 })} kg` : `${g.toLocaleString(undefined, { maximumFractionDigits: 2 })} g`)
export const pct = (n: number | null | undefined, d = 1) => (n == null ? '-' : (n * 100).toFixed(d) + '%')
// 每個角色能新增、編輯、刪除的對象角色(與後端 routers/users.py 的 MANAGEABLE 一致)
export const manageable: Partial<Record<Role, Role[]>> = { admin: ['manager', 'sales'], manager: ['sales'] }
export const roleName: Record<Role, string> = { admin: '主管', manager: '經理', sales: '業務' }
// 下載檔案(POST,帶登入 token);檔名取自後端的 Content-Disposition
export async function download(path: string, body: unknown, fallbackName = 'download') {
  const res = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}) },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const d = (await res.json().catch(() => ({}))).detail
    throw new Error(typeof d === 'string' ? d : '下載失敗')
  }
  const m = /filename\*=UTF-8''([^;]+)/.exec(res.headers.get('Content-Disposition') ?? '')
  const url = URL.createObjectURL(await res.blob())
  const a = Object.assign(document.createElement('a'), { href: url, download: m ? decodeURIComponent(m[1]) : fallbackName })
  a.click()
  URL.revokeObjectURL(url)
}
