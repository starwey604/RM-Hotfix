import { Popover } from '@base-ui/react/popover'
import { Info } from 'lucide-react'
import type { ReactNode } from 'react'

/** 口径、方法等补充说明。默认收起，悬停或点击图标展开。 */
export function Hint({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Popover.Root>
      <Popover.Trigger className="hint" aria-label={label} openOnHover delay={150}>
        <Info />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner className="hint-positioner" side="bottom" sideOffset={6}>
          <Popover.Popup className="hint-popup">{children}</Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  )
}
