import type { ReactNode } from 'react'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import { Select as S, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'

export interface Opt { value: string | number; label: string }

/** shadcn Select 的簡易封裝:value 以字串傳遞,空字串代表未選擇。 */
export function Select({ value, onChange, options, placeholder = '請選擇', className, disabled }: {
  value: string | number; onChange: (v: string) => void; options: Opt[]; placeholder?: string; className?: string; disabled?: boolean
}) {
  const items = options.map(o => ({ value: String(o.value), label: o.label }))
  return (
    <S items={items} disabled={disabled} value={value === '' ? null : String(value)} onValueChange={v => onChange(v == null ? '' : String(v))}>
      <SelectTrigger className={className ?? 'w-full'}>
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>{items.map(o => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}</SelectContent>
    </S>
  )
}

export function CheckField({ checked, onChange, children }: { checked: boolean; onChange: (v: boolean) => void; children: ReactNode }) {
  return (
    <Label className="flex items-center gap-2 text-sm font-normal">
      <Checkbox checked={checked} onCheckedChange={v => onChange(v === true)} />{children}
    </Label>
  )
}
