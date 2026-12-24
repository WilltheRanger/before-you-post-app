import * as React from 'react'
import { DropdownMenu } from 'radix-ui'
import { Images, LogOut, Settings } from 'lucide-react'
import { Circle } from '@/components/account/account-menu'
import { navigate } from '@/lib/hash-location'
import { logOut } from '@/lib/account'
import { useCloseOnBack } from '@/lib/close-on-back'
import { HASTE_MS } from '@/lib/haste'
import { toast } from '@/lib/toast'

/*
  The account's menu (Radix DropdownMenu, so arrows, typeahead and Escape work). It is here because it was asked for,
  so it starts open. Radix was too late to see how, so `byKey` says that the keyboard goes on from the first line.
*/
export function AccountList({ email, className, byKey }: { email: string; className?: string; byKey: boolean }) {
  const first = React.useRef<HTMLDivElement>(null)
  const start = React.useRef(byKey)
  const [open, setOpen] = React.useState(true)
  const mouse = React.useRef(false)
  useCloseOnBack(open, () => setOpen(false))
  return (
    <DropdownMenu.Root open={open} onOpenChange={setOpen} modal={false}>
      {/* a mouse opens it on the way down; a finger may be about to scroll, so for it the click does */}
      <DropdownMenu.Trigger
        asChild
        onPointerDown={(e) => {
          mouse.current = e.pointerType === 'mouse'
          if (!mouse.current) e.defaultPrevented = true // only Radix passes over the press: the browser still gives the circle the focus
        }}
        onClick={(e) => (e.detail && mouse.current) || setOpen(true)}
      >
        <Circle email={email} className={className} />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="end"
          sideOffset={6}
          onPointerDownOutside={onlyCloses}
          onFocus={() => {
            if (!start.current) return
            start.current = false
            first.current?.focus()
          }}
          className="z-50 w-64 rounded-xl bg-surface p-1.5 shadow-[var(--shadow-float),0_0_0_1px_var(--hairline)] data-[state=open]:animate-[sheet-up_200ms_var(--ease)]"
        >
          <DropdownMenu.Label className="truncate px-3 pb-2 pt-1.5 text-small text-ink-3">{email}</DropdownMenu.Label>
          <Item ref={first} icon={Images} onSelect={() => navigate('/photos')}>
            Saved photos
          </Item>
          <Item icon={Settings} onSelect={() => navigate('/settings')}>
            Settings
          </Item>
          <DropdownMenu.Separator className="mx-1.5 my-1.5 h-px bg-hairline" />
          <Item
            icon={LogOut}
            onSelect={() => {
              logOut()
              toast('Logged out')
            }}
          >
            Log out
          </Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

/* The press beside the menu that closes it does nothing else, nor does the second one of a double press: the photo that
   lies there stays closed. */
function onlyCloses({ detail }: CustomEvent<{ originalEvent: PointerEvent }>) {
  const { timeStamp, clientX, clientY } = detail.originalEvent
  const hush = (e: MouseEvent) => {
    if (!e.detail) return // a key's click, which is a new one
    e.stopPropagation()
    e.preventDefault()
  }
  // a press that became a scroll has no click to wait for
  const next = (e: PointerEvent) => {
    if (e.timeStamp - timeStamp < HASTE_MS && Math.hypot(e.clientX - clientX, e.clientY - clientY) < 24) return
    removeEventListener('click', hush, true)
    removeEventListener('pointerdown', next, true)
  }
  addEventListener('click', hush, true)
  addEventListener('pointerdown', next, true)
}

function Item({
  ref,
  icon: Icon,
  onSelect,
  children,
}: {
  ref?: React.Ref<HTMLDivElement>
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>
  onSelect: () => void
  children: React.ReactNode
}) {
  return (
    <DropdownMenu.Item
      ref={ref}
      onSelect={onSelect}
      onKeyDown={(e) => e.repeat && e.key === ' ' && e.preventDefault()} // still held from opening the menu
      className="flex h-11 cursor-pointer select-none items-center gap-3 rounded-lg px-3 text-body text-ink-1 outline-none data-[highlighted]:bg-raised"
    >
      <Icon className="size-[18px] text-ink-3" strokeWidth={1.5} />
      {children}
    </DropdownMenu.Item>
  )
}
