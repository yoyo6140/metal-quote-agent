import { EyeIcon, EyeOffIcon } from 'lucide-react'
import { useState } from 'react'
import { Input } from '@/components/ui/input'

// 密碼輸入框,右側可切換顯示或隱藏
export function PasswordInput(props: Omit<React.ComponentProps<typeof Input>, 'type'>) {
  const [show, setShow] = useState(false)
  return (
    <div className="relative">
      <Input {...props} className={`pr-9 ${props.className ?? ''}`} type={show ? 'text' : 'password'} />
      <button type="button" aria-label={show ? '隱藏密碼' : '顯示密碼'} title={show ? '隱藏密碼' : '顯示密碼'}
        className="absolute inset-y-0 right-0 flex w-9 cursor-pointer items-center justify-center text-muted-foreground hover:text-foreground"
        onClick={() => setShow(v => !v)}>
        {show ? <EyeOffIcon className="size-4" /> : <EyeIcon className="size-4" />}
      </button>
    </div>
  )
}
