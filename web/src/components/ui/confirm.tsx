import * as React from 'react'
import { AlertDialog } from 'radix-ui'
import { useCloseOnBack } from '@/lib/close-on-back'
import { backTo } from '@/lib/heading'
import { Button } from './button'

/*
  A question before something that can't be undone, from Radix AlertDialog: it holds focus, a click
  outside doesn't dismiss it, and Cancel takes the first focus so Enter never deletes by accident.
  Centred on a desktop; on a phone it sits at the bottom, where the thumb is, like the sheets.
*/
export function Confirm({
  open,
  onOpenChange,
  title,
  description,
  action,
  onAction,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description: string
  action: string
  onAction: () => Promise<void> | void
}) {
  const [busy, setBusy] = React.useState(false)
  // Radix gives the focus back to its own trigger, and there is none here: so to what had it when this opened
  const opener = React.useRef<HTMLElement | null>(null)
  const change = (o: boolean) => {
    if (!busy) onOpenChange(o)
  }
  useCloseOnBack(open, () => change(false))
  return (
    <AlertDialog.Root open={open} onOpenChange={change}>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="fixed inset-0 z-50 bg-[var(--overlay)] data-[state=open]:animate-[overlay-in_200ms_var(--ease)]" />
        <AlertDialog.Content
          onOpenAutoFocus={() => {
            opener.current = document.activeElement as HTMLElement | null
          }}
          onCloseAutoFocus={(e) => {
            e.preventDefault()
            backTo(opener.current, { preventScroll: true })
          }}
          className={
            'fixed inset-x-3 bottom-3 z-50 rounded-2xl bg-surface p-6 shadow-[var(--shadow-float),0_0_0_1px_var(--hairline)] data-[state=open]:animate-[sheet-up_300ms_var(--ease)] ' +
            'md:inset-x-auto md:bottom-auto md:left-1/2 md:top-1/2 md:w-[400px] md:-translate-x-1/2 md:-translate-y-1/2 md:p-8'
          }
        >
          <AlertDialog.Title className="text-lead font-semibold text-ink-1">{title}</AlertDialog.Title>
          <AlertDialog.Description className="mt-2 text-body text-ink-2">{description}</AlertDialog.Description>
          <div className="mt-6 flex flex-col-reverse gap-2 md:flex-row md:justify-end">
            <AlertDialog.Cancel asChild>
              <Button variant="ghost" size="tall" disabled={busy}>
                Cancel
              </Button>
            </AlertDialog.Cancel>
            <Button
              variant="danger"
              size="tall"
              disabled={busy}
              onClick={async () => {
                setBusy(true)
                try {
                  await onAction()
                  onOpenChange(false)
                } finally {
                  setBusy(false)
                }
              }}
            >
              {action}
            </Button>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}
