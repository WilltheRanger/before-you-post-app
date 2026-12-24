import * as React from 'react'
import { Dialog } from 'radix-ui'
import { Drawer } from 'vaul'
import { X } from 'lucide-react'
import { useCloseOnBack } from '@/lib/close-on-back'
import { backTo } from '@/lib/heading'
import { cn } from '@/lib/utils'
import { useMedia } from '@/lib/use-media'

const FIELD = 'input:not([type=checkbox])' // what somebody types into

// A drawer on its way out keeps its words: the form behind it is ready for another try by then, or gets a late answer
const Still = React.memo(({ children }: { open: boolean; children: React.ReactNode }) => children, (_, { open }) => !open)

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
  const showing = React.useRef(false)
  const typing = React.useRef(false)
  React.useLayoutEffect(() => {
    if (!open) return
    opener.current = document.activeElement as HTMLElement | null
    showing.current = true
    return () => void (showing.current = typing.current = false)
  }, [open])
  const sheet = React.useRef<HTMLDivElement>(null)
  const heading = React.useRef<HTMLHeadingElement>(null)
  // on the drawer's title a screen reader says what has opened, and in a low window the arrows scroll
  const toTitle = () => heading.current?.focus({ preventScroll: true })
  const focus = {
    onFocus: (e: React.FocusEvent) => {
      typing.current = e.target.matches(FIELD)
      // Radix sends it to the sheet itself when a step takes away what had it
      if (!desktop && e.target === sheet.current) toTitle()
    },
    onOpenAutoFocus: (e: Event) => {
      // in a field it brings up a phone's keyboard, so in the drawer only if somebody was typing when the phone was turned
      const field = (desktop || typing.current) && sheet.current?.querySelector<HTMLInputElement>(FIELD)
      if (field) {
        // Radix would mark what stands in it, and the next letter would take its place
        e.preventDefault()
        field.focus({ preventScroll: true })
      } else if (!desktop) toTitle()
    },
    onCloseAutoFocus: (e: Event) => {
      e.preventDefault()
      // a window that is zoomed or turned swaps one kind for the other, and the sheet is still open
      if (!showing.current) backTo(opener.current, { preventScroll: true })
    },
  }
  // A field that takes the focus as it appears (the code) has it before Radix listens, and the first Tab out of it
  // would end on the sheet itself
  React.useEffect(() => {
    if (!open) return
    const tell = setTimeout(() => {
      const at = document.activeElement
      if (sheet.current?.contains(at)) at?.dispatchEvent(new FocusEvent('focusin', { bubbles: true }))
    })
    return () => clearTimeout(tell)
  }, [open, desktop])
  // On a computer or an iPhone, Back goes past the sheet to the page, which answers with a message. That would lie
  // under the sheet, so it closes
  React.useEffect(() => {
    if (!open) return
    const close = () => onOpenChange(false)
    window.addEventListener('popstate', close)
    return () => window.removeEventListener('popstate', close)
  }, [open, onOpenChange])
  // A phone's keyboard covers the lower part of the window. The drawer stands on it, no taller than what is left, and
  // slides out from there. Vaul would also fix the drawer's height, which then stays when a step has more to say, or less
  React.useEffect(() => {
    const view = window.visualViewport
    if (!open || desktop || !view) return
    const fit = () => {
      if (!sheet.current || view.scale > 1.01) return // zoomed in on by hand
      const { style } = sheet.current
      const keyboard = innerHeight - view.height
      const up = keyboard > 60 // less is the browser's own bars
      style.bottom = up ? `${keyboard - view.offsetTop}px` : ''
      style.maxHeight = up ? `${view.height - 24}px` : ''
      style.setProperty('--initial-transform', up ? `calc(100% + ${style.bottom})` : '') // how far Vaul slides it
    }
    const first = setTimeout(fit) // a phone was turned, and its keyboard is up already
    view.addEventListener('resize', fit)
    view.addEventListener('scroll', fit)
    return () => {
      clearTimeout(first)
      view.removeEventListener('resize', fit)
      view.removeEventListener('scroll', fit)
    }
  }, [open, desktop])
  if (desktop) {
    return (
      <Dialog.Root open={open} onOpenChange={onOpenChange}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-60 bg-[var(--overlay)] data-[state=open]:animate-[overlay-in_200ms_var(--ease)]" />
          <Dialog.Content
            ref={sheet}
            {...focus}
            {...(description ? {} : { 'aria-describedby': undefined })} // Radix asks for one or the other
            className={cn(
              'fixed left-1/2 top-1/2 z-60 max-h-[calc(100dvh-48px)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-2xl bg-surface p-8 outline-none',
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
    <Drawer.Root open={open} onOpenChange={onOpenChange} repositionInputs={false}>
      <Drawer.Portal>
        {/* on its way out it leaves presses to the page */}
        <Drawer.Overlay className="fixed inset-0 z-60 bg-[var(--overlay)] data-[state=closed]:pointer-events-none!" />
        <Drawer.Content
          ref={sheet}
          {...focus}
          inert={!open} // while it slides out, Enter would still send its form
          className="fixed inset-x-0 bottom-0 z-60 flex max-h-[calc(100dvh-24px)] flex-col rounded-b-none rounded-t-2xl bg-surface pt-3 outline-none"
        >
          <div aria-hidden className="mx-auto mb-5 h-1 w-10 shrink-0 rounded-full bg-sunken" />
          {/* what a small window has no room for scrolls */}
          <div className="overflow-y-auto px-6 pb-8">
            <Still open={open}>
              <Drawer.Title ref={heading} tabIndex={-1} className="text-lead font-semibold text-ink-1 outline-none">
                {title}
              </Drawer.Title>
              {description ? <Drawer.Description className="mt-2 break-words text-body text-ink-2">{description}</Drawer.Description> : null}
              <div className="mt-6">{children}</div>
            </Still>
          </div>
        </Drawer.Content>
      </Drawer.Portal>
    </Drawer.Root>
  )
}
