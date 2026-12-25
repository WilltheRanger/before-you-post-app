import * as React from 'react'
import { BookmarkCheck, BookmarkPlus } from 'lucide-react'
import { toast } from '@/lib/toast'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { ResponsiveSheet } from '@/components/ui/sheet'
import { currentSession, savePhoto, useSession } from '@/lib/account'
import { cn } from '@/lib/utils'
import { useAuthFlow, type AuthMode, type AuthStep } from './auth'

type SaveInput = Parameters<typeof savePhoto>[0]

let failed = 0 // each message has its own name: one on its way out takes the next of its name with it

/*
  "Save to your account" on a fixed photo. A quiet row, not a third button in the action bar: the
  bar keeps its one primary and one secondary. Logged out, it opens the log in flow in a sheet, so
  the person never leaves their result, and saves as soon as they're in. Only the fixed copy is
  ever saved.
*/
export function SaveToAccount({
  input,
  already = false,
  onSaved,
  className,
}: {
  input: () => Promise<SaveInput> | SaveInput
  already?: boolean // saved before, and back here because a stronger level didn't work
  onSaved?: () => void
  className?: string
}) {
  const session = useSession()
  const [saved, setSaved] = React.useState(already)
  const [asking, setAsking] = React.useState(false)
  const [busy, setBusy] = React.useState(false)
  // which log in sheet: closed, it keeps the email and the step, and only after a log in is the next one new
  const [sheet, setSheet] = React.useState(0)
  const logins = React.useRef(0)
  React.useEffect(() => void (session && logins.current++), [session])

  async function save() {
    setBusy(true)
    try {
      await savePhoto(await input())
      // the row itself turns into the confirmation, with its own View link, so no toast repeats it
      setSaved(true)
      onSaved?.()
      toast.dismiss(`unsaved-${failed}`)
    } catch {
      toast.dismiss(`unsaved-${failed}`)
      // private windows and full disks: another try would end the same
      toast('We couldn’t save this photo. Download it instead.', { id: `unsaved-${++failed}`, duration: 4000 })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={cn('-my-2 flex min-h-11 items-center justify-between gap-3', className, saved && 'mr-0')}>
      {/* mounted from the start, empty, so screen readers hear the line when it fills in. An open sheet hides all from
          them but what says aria-live, and it is still on its way out by then */}
      <p role="status" aria-live="polite" className={saved ? 'flex items-center gap-2 text-small text-ink-1' : 'sr-only'}>
        {saved ? (
          <>
            <BookmarkCheck aria-hidden className="size-[18px] text-ink-3" strokeWidth={1.5} />
            {/* beside the column heads on a phone there is room for one word */}
            <span>
              Saved<span className="@max-[440px]:sr-only"> to your account</span>
            </span>
          </>
        ) : null}
      </p>
      {saved ? (
        <Button asChild variant="link" className="text-small">
          <Link href="/photos">View</Link>
        </Button>
      ) : (
        <Button
          variant="ghost"
          className="-ml-2 px-2 text-small"
          disabled={busy}
          onClick={() => {
            if (currentSession()) return void save() // it may have run out since the page was drawn
            setSheet(logins.current)
            setAsking(true)
          }}
        >
          <BookmarkPlus strokeWidth={1.5} />
          <span>{busy ? 'Saving…' : 'Save to your account'}</span>
        </Button>
      )}
      <SaveSheet
        key={sheet}
        open={asking}
        onClose={() => setAsking(false)}
        onDone={() => {
          setAsking(false)
          void save()
        }}
      />
    </div>
  )
}

/* The log in flow, worded around saving. It is kept while it is closed: a stray press beside it costs nobody the email
   or the code that is on its way. */
function SaveSheet({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  // closed while the server was still answering: they are logged in, and nothing else happens
  const here = React.useRef(open)
  React.useEffect(() => void (here.current = open), [open])
  const { flow, body } = useSaveAuth((created) => {
    if (!here.current) return
    toast(created ? 'Account created' : 'Logged in')
    onDone()
  })
  return (
    <ResponsiveSheet open={open} onOpenChange={(o) => !o && onClose()} title={flow.title} description={flow.lead}>
      {body}
    </ResponsiveSheet>
  )
}

export function useSaveAuth(
  onDone: (created: boolean) => void,
  initial?: { step?: AuthStep; email?: string; code?: string; again?: boolean; mode?: AuthMode },
  board = false,
) {
  const [mode, setMode] = React.useState<AuthMode>(initial?.mode ?? 'login')
  const lead = 'Saved photos stay in this browser. We never keep the original.'
  const flow = useAuthFlow({
    mode,
    onDone: (_email, created) => onDone(created),
    copy: mode === 'signup' ? { title: 'Create an account to save it', lead } : { title: 'Log in to save this photo', lead },
    initial,
    board,
  })
  const body = (
    <div className="flex flex-col">
      {flow.form}
      {flow.step === 'email' ? (
        <p className="mt-6 text-body text-ink-2">
          <span>{mode === 'login' ? 'New here? ' : 'Have an account? '}</span>
          <button
            type="button"
            onClick={() => setMode(mode === 'login' ? 'signup' : 'login')}
            className="text-brand-ink underline decoration-[color-mix(in_oklab,var(--brand-ink),transparent_60%)] underline-offset-4 hover:decoration-current"
          >
            {mode === 'login' ? 'Create an account' : 'Log in'}
          </button>
        </p>
      ) : null}
    </div>
  )
  return { flow, body }
}
