import { createContext, type ReactNode, useCallback, useContext, useRef, useState } from 'react'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Textarea } from '@/components/ui/textarea'
import { btnDanger, btnGhost, btnPrimary } from '../ui'

interface Options {
  title: string
  description?: ReactNode
  confirmText?: string
  /** 關閉按鈕文字(預設「取消」;確認按鈕本身是「取消…」時改用「返回」避免混淆) */
  cancelText?: string
  danger?: boolean
  /** 有填表示需要輸入文字(例如拒絕原因),必填 */
  reasonLabel?: string
}
interface Ctx {
  /** 彈出確認視窗,回傳使用者是否按下確認 */
  confirm: (o: Options) => Promise<boolean>
  /** 彈出需要輸入原因的確認視窗,取消回傳 null */
  ask: (o: Options) => Promise<string | null>
}

const ConfirmCtx = createContext<Ctx>(null!)
export const useConfirm = () => useContext(ConfirmCtx)

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [opts, setOpts] = useState<Options | null>(null)
  const [text, setText] = useState('')
  const resolver = useRef<(v: string | null) => void>(() => {})

  const open = useCallback((o: Options) => new Promise<string | null>(resolve => {
    resolver.current = resolve
    setText('')
    setOpts(o)
  }), [])
  const close = (v: string | null) => { resolver.current(v); setOpts(null) }

  const ctx: Ctx = {
    confirm: async o => (await open(o)) !== null,
    ask: o => open({ ...o, reasonLabel: o.reasonLabel ?? '原因(必填)' }),
  }
  const needText = !!opts?.reasonLabel
  return (
    <ConfirmCtx.Provider value={ctx}>
      {children}
      <Dialog open={!!opts} onOpenChange={o => { if (!o) close(null) }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{opts?.title}</DialogTitle>
            {opts?.description && <DialogDescription>{opts.description}</DialogDescription>}
          </DialogHeader>
          {needText && <Textarea placeholder={opts?.reasonLabel} value={text} onChange={e => setText(e.target.value)} autoFocus />}
          <DialogFooter>
            <button className={btnGhost} onClick={() => close(null)}>{opts?.cancelText ?? '取消'}</button>
            <button className={opts?.danger ? btnDanger : btnPrimary} disabled={needText && !text.trim()} onClick={() => close(needText ? text.trim() : '')}>
              {opts?.confirmText ?? '確認'}
            </button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </ConfirmCtx.Provider>
  )
}
