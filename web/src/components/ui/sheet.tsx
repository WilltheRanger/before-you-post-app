import * as React from 'react'
import { Dialog } from 'radix-ui'
import { Drawer } from 'vaul'
import { X } from 'lucide-react'
import { standOnKeyboard } from '@/lib/above-keyboard'
import { useCloseOnBack } from '@/lib/close-on-back'
import { backTo } from '@/lib/heading'
import { toast } from '@/lib/toast'
import { cn } from '@/lib/utils'
import { useMedia } from '@/lib/use-media'

// Responsive overlay per the component map: Radix Dialog on desktop, Vaul drawer under 768px.
export function ResponsiveSheet({
  open,
  onOpenChange,
  title,
  description,
  width = 440,
  children,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  title: string
  description?: string
  /** the dialog's width on a desktop */
  width?: number
  children: React.ReactNode
}) {
  const desktop = useMedia('(min-width: 768px)', true)
  useCloseOnBack(open, () => onOpenChange(false))
  // Radix gives the focus back to its own trigger, and there is none here: so to what had it when this opened
  const opener = React.useRef<HTMLElement | null>(null)
  const focus = {
    onOpenAutoFocus: (e: Event) => {
      opener.current = document.activeElement as HTMLElement | null
      toast.dismiss() // what the page was saying would lie on it
      // the drawer leaves it on the page behind; on its first field it would bring up the keyboard
      if (!desktop) (e.currentTarget as HTMLElement).focus({ preventScroll: true })
    },
    onCloseAutoFocus: (e: Event) => {
      e.preventDefault()
      backTo(opener.current, { preventScroll: true })
    },
  }
  if (desktop) {
    return (
      <Dialog.Root open={open} onOpenChange={onOpenChange}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-[var(--overlay)] data-[state=open]:animate-[overlay-in_200ms_var(--ease)]" />
          <Dialog.Content
            {...focus}
            {...(description ? {} : { 'aria-describedby': undefined })} // Radix asks for one or the other
            className={cn(
              'fixed left-1/2 top-1/2 z-50 max-h-[calc(100dvh-48px)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-2xl bg-surface p-8',
              'shadow-[var(--shadow-float),0_0_0_1px_var(--hairline)] data-[state=open]:animate-[sheet-up_300ms_var(--ease)]',
            )}
            style={{ width: `min(${width}px, calc(100vw - 48px))` }}
          >
            <Dialog.Title className="pr-8 text-lead font-semibold text-ink-1">{title}</Dialog.Title>
            {description ? (
              <Dialog.Description className="mt-2 break-words text-body text-ink-2">{description}</Dialog.Description>
            ) : null}
            <div className="mt-6">{children}</div>
            <Dialog.Close
              className="absolute right-5 top-5 grid size-8 place-items-center rounded-md text-ink-3 transition-colors hover:bg-raised hover:text-ink-1"
              aria-label="Close"
            >
              <X className="size-[18px]" strokeWidth={1.5} />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    )
  }
  return (
    <Drawer.Root open={open} onOpenChange={onOpenChange} repositionInputs={false /* Grip does that */}>
      <Drawer.Portal>
        <Drawer.Overlay className="fixed inset-0 z-50 bg-[var(--overlay)]" />
        <Drawer.Content {...focus} className="fixed inset-x-0 bottom-0 z-50 flex max-h-[calc(100dvh-24px)] flex-col rounded-b-none rounded-t-2xl bg-surface pt-3 outline-none">
          <Grip />
          {/* what a small window has no room for scrolls */}
          <div className="overflow-y-auto px-6 pb-8">
            <Drawer.Title className="text-lead font-semibold text-ink-1">{title}</Drawer.Title>
            {description ? <Drawer.Description className="mt-2 break-words text-body text-ink-2">{description}</Drawer.Description> : null}
            <div className="mt-6">{children}</div>
          </div>
        </Drawer.Content>
      </Drawer.Portal>
    </Drawer.Root>
  )
}

/* The bar at a drawer's top. It comes and goes with the drawer, so it's also what keeps that above a keyboard. */
function Grip() {
  const bar = React.useRef<HTMLDivElement>(null)
  React.useEffect(() => standOnKeyboard(bar.current!.parentElement!), [])
  return <div ref={bar} aria-hidden className="mx-auto mb-5 h-1 w-10 shrink-0 rounded-full bg-sunken" />
}
