import * as React from 'react'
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
  const [step, setStep] = React.useState<AuthStep>(initial?.step ?? 'email')
  const [email, setEmail] = React.useState(initial?.email ?? '')
  const [code, setCode] = React.useState(initial?.code ?? '')
  const [adult, setAdult] = React.useState(initial?.adult ?? false)
  const [error, setError] = React.useState<'email' | 'code' | null>(initial?.error ? (initial.step === 'code' ? 'code' : 'email') : null)
  const [again, setAgain] = React.useState(initial?.again ?? false) // a new code is on its way
  const [problem, setProblem] = React.useState('') // what the server couldn't do, in words
  const [busy, setBusy] = React.useState(false)
  const ids = React.useId()
  const address = normaliseEmail(email)
  // closed or left while the server was still answering: its answer doesn't take them anywhere any more
  const here = React.useRef(true)
  React.useEffect(() => {
    here.current = true
    return () => void (here.current = false)
  }, [])
  const done = (created: boolean) => {
    if (here.current) onDone(address, created)
  }

  async function submitEmail(e: React.FormEvent) {
    e.preventDefault()
    if (!validEmail(email)) return setError('email')
    if (mode === 'signup' && !adult) return
    setError(null)
    setProblem('')
    setBusy(true)
    try {
      if (!board) await sendCode(address)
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
    setBusy(true)
    try {
      const answer = await verifyCode(address, value)
      if (answer === 'wrong') {
        setAgain(false)
        return setError('code')
      }
      setError(null)
      if (answer === 'ok') return done(false)
      // a new address: made at once when the person already confirmed 18+ on the create form. The mode
      // alone doesn't say so: Back can turn Log in into Create an account after the code was asked for
      if (mode === 'signup' && adult) {
        await createAccount(address)
        return done(true)
      }
      setAdult(false)
      setStep('finish')
    } catch (e) {
      setProblem(said(e))
    } finally {
      setBusy(false)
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
      setBusy(false)
    }
  }

  async function sendAgain() {
    if (busy || board) return
    setProblem('')
    setAgain(false)
    setBusy(true)
    try {
      await sendCode(address)
      setCode('')
      setError(null)
      setAgain(true)
    } catch (e) {
      setProblem(said(e))
    } finally {
      setBusy(false)
    }
  }

  const problemLine = problem ? (
    <p role="alert" className="text-small text-danger-ink">
      {problem}
    </p>
  ) : null

  const restart = () => {
    setProblem('')
    setAgain(false)
    setStep('email')
    setCode('')
    setError(null)
  }

  const adultBox = (
    <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg bg-raised px-4 py-3">
      <Checkbox checked={adult} onCheckedChange={(v) => setAdult(v === true)} />
      <span className="text-body text-ink-1">I’m 18 or older</span>
    </label>
  )

  if (step === 'code')
    return {
      step,
      busy,
      title: 'Check your email',
      lead: `We sent a six-digit code to ${address}`,
      form: (
        <form
          className="flex flex-col gap-5"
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
              describedBy={error === 'code' ? `${ids}-code-error` : ACCOUNT_PREVIEW ? `${ids}-preview` : undefined}
            />
            {error === 'code' ? (
              <p id={`${ids}-code-error`} role="alert" className="text-small text-danger-ink">
                That code didn’t work. Check it, or send a new one.
              </p>
            ) : null}
            {/* mounted from the start, empty, so screen readers hear the line when it fills in. Not a message: those lie on
                the boxes, or behind a phone's keyboard */}
            <p role="status" className={again ? 'text-small text-ink-2' : 'sr-only'}>
              {again ? (ACCOUNT_PREVIEW ? 'New code ready' : 'New code sent') : null}
            </p>
            {ACCOUNT_PREVIEW ? (
              <p id={`${ids}-preview`} className="text-small text-ink-3">
                This preview sends no email. Any six digits work.
              </p>
            ) : null}
            {problemLine}
          </div>
          <Button type="submit" size="tall" className="w-full" disabled={code.length < 6 || busy}>
            {busy ? 'Checking…' : mode === 'signup' ? 'Create account' : 'Log in'}
          </Button>
          <div className="-mb-2 -mt-1 flex flex-wrap justify-between gap-x-4">
            <TextButton disabled={busy} onClick={restart}>
              Use another email
            </TextButton>
            <TextButton disabled={busy} onClick={() => void sendAgain()}>
              Send a new code
            </TextButton>
          </div>
        </form>
      ),
    }

  if (step === 'finish')
    return {
      step,
      busy,
      title: 'Create your account',
      lead: `There’s no account for ${address} yet`,
      form: (
        <form className="flex flex-col gap-5" onSubmit={submitAdult}>
          {adultBox}
          <Keeps />
          {problemLine}
          <Button type="submit" size="tall" className="w-full" disabled={!adult || busy}>
            {busy ? 'Creating…' : 'Create account'}
          </Button>
          <TextButton className="-my-2 self-start" disabled={busy} onClick={restart}>
            Use another email
          </TextButton>
        </form>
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
      <form className="flex flex-col gap-5" onSubmit={submitEmail} noValidate>
        <div className="flex flex-col gap-2">
          <label htmlFor={`${ids}-email`} className="text-small font-medium text-ink-1">
            Email
          </label>
          <Input
            id={`${ids}-email`}
            type="email"
            inputMode="email"
            autoComplete="email"
            autoCapitalize="none"
            spellCheck={false}
            placeholder="you@example.com"
            value={email}
            readOnly={busy} // the code goes to what stood here when it was asked for
            onChange={(e) => {
              setEmail(e.target.value)
              if (error) setError(null)
              if (problem) setProblem('')
            }}
            aria-invalid={error === 'email' || undefined}
            aria-describedby={error === 'email' ? `${ids}-email-error` : undefined}
          />
          {error === 'email' ? (
            <p id={`${ids}-email-error`} role="alert" className="text-small text-danger-ink">
              Enter an email like name@example.com
            </p>
          ) : null}
          {problemLine}
        </div>
        {mode === 'signup' ? adultBox : null}
        {mode === 'signup' ? <Keeps /> : null}
        <Button type="submit" size="tall" className="w-full" disabled={busy || (mode === 'signup' && !adult)}>
          {busy ? 'Sending…' : 'Email me a code'}
        </Button>
      </form>
    ),
  }
}

const said = (e: unknown) => (e instanceof LoginError ? e.message : 'Something went wrong. Try again.')

/* What an account keeps, said before one is made. Plain words, no icons. */
function Keeps() {
  return (
    <p className="text-small text-ink-2">
      {ACCOUNT_PREVIEW ? null : 'We keep your email until you delete your account. '}The fixed photos you save stay in this
      browser. We never keep your originals, where they were taken or the AI’s guess.
    </p>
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
