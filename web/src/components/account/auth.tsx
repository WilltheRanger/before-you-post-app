import * as React from 'react'
import { flushSync } from 'react-dom'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { CodeInput } from '@/components/ui/code-input'
import { Input } from '@/components/ui/input'
import { PageTitle } from '@/components/account/page-title'
import { ACCOUNT_PREVIEW, createAccount, normaliseEmail, sendCode, validEmail, verifyCode } from '@/lib/account'
import { toHeading } from '@/lib/heading'
import { LoginError } from '@/lib/login'
import { cn } from '@/lib/utils'

export type AuthMode = 'login' | 'signup'
export type AuthStep = 'email' | 'code' | 'finish'

// A phone may drop the page while the mail is read. Loaded again within ten minutes, it opens at the code.
const ASKED = 'byp-asked'
function asked(): string {
  try {
    const { email, at } = JSON.parse(sessionStorage.getItem(ASKED) ?? '{}')
    if (Date.now() - at < 600_000) return email
    keepAsked()
  } catch {
    // blocked: it opens at the email
  }
  return ''
}
function keepAsked(email?: string) {
  try {
    if (email) sessionStorage.setItem(ASKED, JSON.stringify({ email, at: Date.now() }))
    else sessionStorage.removeItem(ASKED)
  } catch {
    // blocked: it opens at the email
  }
}

/*
  Log in and create an account share one flow, with no passwords: an email, then a six-digit code
  sent to it. Creating an account asks for the 18+ confirmation first. Logging in with an address
  that has no account still gets a code (so the form never says which addresses have one); after
  the code, the person confirms they're 18 or older and the account is made. The steps are the
  same on the pages, in the save prompt and on the screens board, which can open any step.
*/
export type AuthFlow = {
  step: AuthStep
  busy: boolean
  title: string
  lead: string
  form: React.ReactNode
}

export function useAuthFlow({
  mode,
  onDone,
  copy,
  initial,
  board = false,
}: {
  mode: AuthMode
  onDone: (email: string, created: boolean) => void
  /** the save prompt words its first step around saving */
  copy?: { title: string; lead: string }
  /** the screens board opens a step with its fields filled */
  initial?: { step?: AuthStep; email?: string; code?: string; adult?: boolean; error?: boolean; again?: boolean }
  /** on that board no code is emailed and nobody is logged in */
  board?: boolean
}): AuthFlow {
  const [waiting] = React.useState(() => (initial || board ? '' : asked()))
  const [step, setStep] = React.useState<AuthStep>(initial?.step ?? (waiting ? 'code' : 'email'))
  const [email, setEmail] = React.useState(initial?.email ?? waiting)
  const [code, setCode] = React.useState(initial?.code ?? '')
  const [adult, setAdult] = React.useState(initial?.adult ?? false)
  const [error, setError] = React.useState<'email' | 'code' | null>(initial?.error ? (initial.step === 'code' ? 'code' : 'email') : null)
  const [problem, setProblem] = React.useState('') // what the server couldn't do, in words
  const [again, setAgain] = React.useState<'' | 'sending' | 'sent'>(initial?.again ? 'sent' : '') // a new code
  const [busy, setBusy] = React.useState(false)
  const field = React.useRef<HTMLInputElement>(null) // the email, or the code
  const ids = React.useId()
  const address = normaliseEmail(email)
  // left while the server was still answering: its answer doesn't take them anywhere any more
  const here = React.useRef(true)
  React.useEffect(() => {
    here.current = true
    return () => void (here.current = false)
  }, [])
  const done = (created: boolean) => {
    keepAsked()
    if (here.current) onDone(address, created)
    here.current = false // the button goes on working until the next page is there
  }

  // the keyboard goes on in the field, and what is typed there takes the place of what it holds
  function toField() {
    field.current?.focus()
    field.current?.select()
  }

  async function submitEmail(e: React.FormEvent) {
    e.preventDefault()
    if (busy) return
    if (!validEmail(email)) {
      field.current?.focus()
      return setError('email')
    }
    if (mode === 'signup' && !adult) return
    setError(null)
    setProblem('')
    setBusy(true)
    try {
      if (!board) {
        await sendCode(address)
        keepAsked(address)
      }
      setCode('')
      setStep('code')
    } catch (e) {
      setProblem(said(e))
    } finally {
      setBusy(false)
    }
  }

  async function submitCode(value = code) {
    if (value.length < 6 || busy || board) return
    setProblem('')
    setAgain('')
    setBusy(true)
    try {
      const answer = await verifyCode(address, value)
      if (answer === 'wrong') {
        toField()
        return setError('code')
      }
      setError(null)
      if (answer === 'ok') return done(false)
      // a new address: made at once when the person already confirmed 18+ on the create form. The mode
      // alone doesn't say so: #/login can still be changed into #/signup after the code was asked for
      if (mode === 'signup' && adult) {
        await createAccount(address)
        return done(true)
      }
      setAdult(false)
      setStep('finish')
    } catch (e) {
      setProblem(said(e))
      // it may be right: the button tries it again, and typing starts it over
      if (document.activeElement === field.current) field.current?.select()
    } finally {
      if (here.current) setBusy(false)
    }
  }

  async function submitAdult(e: React.FormEvent) {
    e.preventDefault()
    if (!adult || busy || board) return
    setProblem('')
    setBusy(true)
    try {
      await createAccount(address)
      done(true)
    } catch (e) {
      setProblem(said(e))
    } finally {
      if (here.current) setBusy(false)
    }
  }

  async function sendAgain() {
    if (busy || board) return
    setError(null)
    setProblem('')
    setAgain('sending')
    setBusy(true)
    try {
      await sendCode(address)
      keepAsked(address)
      setCode('')
      setAgain('sent')
      toField()
    } catch (e) {
      setProblem(said(e))
    } finally {
      setBusy(false)
    }
  }

  const wrong = problem || (error ? WRONG[error] : '')
  // its room, one row, is there before it is, so the button stays under the hand. The longest sentence hangs over instead of taking a second
  const line = (
    <div id={`${ids}-line`} className="-mb-4 min-h-6 text-small md:-mr-4">
      {wrong ? (
        <p role="alert" className="text-danger-ink">
          {wrong}
        </p>
      ) : null}
      {/* mounted from the start, empty, so screen readers hear the line when it fills in */}
      <p role="status" className="text-ink-2">
        {wrong || !again ? null : again === 'sent' ? SENT : 'Sending…'}
      </p>
      {ACCOUNT_PREVIEW && step === 'code' && !again ? (
        <p className="text-ink-3">This preview sends no email. Any six digits work.</p>
      ) : null}
    </div>
  )

  const restart = () => {
    if (busy) return
    keepAsked()
    // at once: an iPhone brings up its keyboard only for a field that gets the focus while the press lasts
    flushSync(() => {
      setProblem('')
      setAgain('')
      setStep('email')
      setCode('')
      setError(null)
    })
    toField()
  }

  // the box itself lies over its words: they would lose a click during which the hand slips
  const adultBox = (
    <label className="relative flex min-h-12 items-center gap-3 rounded-lg bg-raised px-4 py-3">
      <Checkbox className="cursor-pointer after:absolute after:inset-0" checked={adult} onCheckedChange={(v) => setAdult(v === true)} />
      <span className="text-body text-ink-1">I’m 18 or older</span>
    </label>
  )

  const sent = `We sent a six-digit code to ${address}`
  if (step === 'code')
    return {
      step,
      busy,
      title: 'Check your email',
      lead: sent,
      form: (
        <Form
          onSubmit={(e) => {
            e.preventDefault()
            void submitCode()
          }}
        >
          <div className="flex flex-col gap-2">
            <label htmlFor={`${ids}-code`} className="text-small font-medium text-ink-1">
              Code
            </label>
            <CodeInput
              ref={field}
              id={`${ids}-code`}
              value={code}
              onChange={(v) => {
                setCode(v)
                if (error) setError(null)
              }}
              onComplete={(v) => void submitCode(v)}
              invalid={error === 'code'}
              readOnly={busy}
              autoFocus={!initial}
              describedBy={`${ids}-sent ${ids}-line`}
            />
            {/* the keyboard goes straight to the boxes, so a screen reader hears it with them */}
            <p id={`${ids}-sent`} hidden>
              {sent}
            </p>
            {line}
          </div>
          <Submit busy={busy} disabled={code.length < 6}>
            {busy && again !== 'sending' ? 'Checking…' : mode === 'signup' ? 'Create account' : 'Log in'}
          </Submit>
          <div className="-mb-2 -mt-1 flex flex-wrap justify-between gap-x-4">
            <TextButton aria-disabled={busy} onClick={restart}>
              Use another email
            </TextButton>
            <TextButton aria-disabled={busy} onClick={() => void sendAgain()}>
              Send a new code
            </TextButton>
          </div>
        </Form>
      ),
    }

  if (step === 'finish')
    return {
      step,
      busy,
      title: 'Create your account',
      lead: `There’s no account for ${address} yet`,
      form: (
        <Form onSubmit={submitAdult}>
          {adultBox}
          <div className="flex flex-col gap-2">
            <Keeps />
            {line}
          </div>
          <Submit busy={busy} disabled={!adult}>
            {busy ? 'Creating…' : 'Create account'}
          </Submit>
          <TextButton className="-my-2 self-start" aria-disabled={busy} onClick={restart}>
            Use another email
          </TextButton>
        </Form>
      ),
    }

  return {
    step,
    busy,
    title: copy?.title ?? (mode === 'signup' ? 'Create an account' : 'Log in'),
    lead:
      copy?.lead ??
      (mode === 'signup' ? 'Save fixed photos and post them when you’re ready' : 'We’ll email you a code, so there’s no password to remember'),
    form: (
      <Form onSubmit={submitEmail} noValidate>
        <div className="flex flex-col gap-2">
          <label htmlFor={`${ids}-email`} className="text-small font-medium text-ink-1">
            Email
          </label>
          <Input
            ref={field}
            id={`${ids}-email`}
            type="email"
            inputMode="email"
            autoComplete="email"
            autoCapitalize="none"
            spellCheck={false}
            placeholder="you@example.com"
            value={email}
            aria-readonly={busy || undefined} // the field itself isn't: a phone would put its keyboard away
            onChange={(e) => {
              if (busy) return // the code goes to what stood here when it was asked for
              setEmail(e.target.value)
              if (error) setError(null)
              if (problem) setProblem('')
            }}
            aria-invalid={error === 'email' || undefined}
            aria-describedby={`${ids}-line`}
          />
          {line}
        </div>
        {mode === 'signup' ? adultBox : null}
        {mode === 'signup' ? <Keeps /> : null}
        <Submit busy={busy} disabled={mode === 'signup' && !adult}>
          {busy ? 'Sending…' : 'Email me a code'}
        </Submit>
      </Form>
    ),
  }
}

const WRONG = { email: 'Enter an email like name@example.com', code: 'That code didn’t work. Check it, or send a new one.' }
const SENT = ACCOUNT_PREVIEW ? 'New code ready. In this preview, any six digits work.' : 'New code sent'
const said = (e: unknown) => (e instanceof LoginError ? e.message : 'Something went wrong. Try again.')

/* What an account keeps, said before one is made. Plain words, no icons. */
function Keeps() {
  return (
    <p className="text-small text-ink-2">
      {ACCOUNT_PREVIEW ? null : 'Once you ask for a code, we keep your email until you delete your account. '}The fixed photos you save stay in this
      browser. We never keep your originals, where they were taken or the AI’s guess.
    </p>
  )
}

/*
  The form of a step. A press on a button that is off, or at work, falls through to the form, and leaves the keyboard
  where it is.
*/
function Form(props: React.FormHTMLAttributes<HTMLFormElement>) {
  return (
    <form
      className="flex flex-col gap-5"
      onMouseDown={(e) => e.target === e.currentTarget && e.preventDefault()}
      {...props}
    />
  )
}

/* The form's button. While it works it only looks switched off, and its form ignores it: a button that is off loses the keyboard. */
function Submit({ busy, ...props }: { busy: boolean; disabled: boolean; children: React.ReactNode }) {
  return (
    <Button
      type="submit"
      size="tall"
      className="w-full aria-disabled:pointer-events-none aria-disabled:bg-sunken aria-disabled:text-ink-3 aria-disabled:shadow-none"
      aria-disabled={busy}
      // on a phone the field keeps the focus, and with it the keyboard. Elsewhere Firefox wouldn't show the press
      onMouseDown={(e) => matchMedia('(pointer: coarse)').matches && e.preventDefault()}
      {...props}
    />
  )
}

function TextButton({ className, ...props }: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      className={cn(
        'inline-flex min-h-11 items-center rounded-sm text-small text-ink-2 underline decoration-hairline-strong underline-offset-4 transition-colors duration-[var(--dur-press)] hover:text-ink-1 hover:decoration-ink-3',
        className,
      )}
      {...props}
    />
  )
}

/* The words of a step on the log in pages, over its form. AccountSplit puts a photo beside or under them. */
export function AuthLayout({ flow, switcher }: { flow: AuthFlow; switcher?: React.ReactNode }) {
  const last = React.useRef(flow.step)
  React.useLayoutEffect(() => {
    if (last.current !== flow.step) toHeading()
    last.current = flow.step
  }, [flow.step])
  return (
    <>
      <PageTitle title={flow.title} lead={flow.lead} />
      <div className="mt-8">{flow.form}</div>
      {switcher ? <p className="mt-8 text-body text-ink-2">{switcher}</p> : null}
    </>
  )
}
