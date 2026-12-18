import { useEffect, useRef, useState } from 'react'
import { Textarea } from '@/components/ui/textarea'
import { btnPrimary } from '../ui'

export interface ChatMsg { role: 'user' | 'assistant'; text: string }

const SUGGESTIONS = ['幫宏達電子報價:銀銅電接點 500 件', '鎢銅電極 100 件要多少錢?', '今天金價多少?']

// 版面預覽:尚未串接 AI,送出訊息只會得到固定回覆。
export const STUB_REPLY = '目前只是版面預覽,AI 尚未串接,所以還不能真的回答。'

export function ChatPanel({ messages, onSend, onClose }: { messages: ChatMsg[]; onSend: (text: string) => void; onClose: () => void }) {
  const [text, setText] = useState('')
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [messages])

  const send = (t = text) => { const v = t.trim(); if (!v) return; onSend(v); setText('') }

  return (
    <aside className="fixed inset-0 z-30 flex flex-col border-l bg-card text-card-foreground md:static md:z-auto md:w-96 md:shrink-0">
      <div className="flex items-center border-b px-4 py-2.5">
        <div>
          <h2 className="font-bold">AI 報價助理</h2>
          <p className="text-xs text-muted-foreground">版面預覽・尚未串接 AI</p>
        </div>
        <button aria-label="隱藏對話視窗" className="ml-auto cursor-pointer rounded-md px-2 py-1 text-lg leading-none text-muted-foreground hover:bg-muted" onClick={onClose}>✕</button>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {messages.length === 0 ? (
          <div className="space-y-3 text-sm">
            <p className="text-muted-foreground">直接用說的就能報價,例如:</p>
            <div className="flex flex-col items-start gap-2">
              {SUGGESTIONS.map(s => (
                <button key={s} className="cursor-pointer rounded-lg border bg-muted/50 px-3 py-1.5 text-left hover:bg-muted" onClick={() => send(s)}>{s}</button>
              ))}
            </div>
          </div>
        ) : messages.map((m, i) => (
          <div key={i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-3 py-2 text-sm ${m.role === 'user' ? 'rounded-br-sm bg-primary text-primary-foreground' : 'rounded-bl-sm bg-muted'}`}>{m.text}</div>
          </div>
        ))}
        <div ref={end} />
      </div>

      <form className="flex items-end gap-2 border-t p-3" onSubmit={e => { e.preventDefault(); send() }}>
        <Textarea className="max-h-32 min-h-9 flex-1 resize-none" rows={1} placeholder="輸入訊息,Enter 送出、Shift+Enter 換行" value={text}
          onChange={e => setText(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() } }} />
        <button type="submit" className={btnPrimary} disabled={!text.trim()}>送出</button>
      </form>
    </aside>
  )
}
