import * as React from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { CodeInput } from '@/components/ui/code-input'
import { Input } from '@/components/ui/input'
import { CompactContext, PageHeadingContext } from '@/components/product/layout-context'
import { ACCOUNT_PREVIEW, createAccount, normaliseEmail, sendCode, validEmail, verifyCode } from '@/lib/account'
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
  title: string
  lead: string
  form: React.ReactNode
}

export function useAuthFlow({
  mode,
  onDone,
  copy,
  initial,
}: {
  mode: AuthMode
  onDone: (email: string, created: boolean) => void
  /** the save prompt words its first step around saving */
  copy?: { title: string; lead: string }
  /** the screens board opens a step with its fields filled */
  initial?: { step?: AuthStep; email?: string; code?: string; adult?: boolean; error?: boolean }
}): AuthFlow {
  const [step, setStep] = React.useState<AuthStep>(initial?.step ?? 'email')
  const [email, setEmail] = React.useState(initial?.email ?? '')
  const [code, setCode] = React.useState(initial?.code ?? '')
  const [adult, setAdult] = React.useState(initial?.adult ?? false)
  const [error, setError] = React.useState<'email' | 'code' | null>(initial?.error ? (initial.step === 'code' ? 'code' : 'email') : null)
  const [busy, setBusy] = React.useState(false)
  const ids = React.useId()
  const address = normaliseEmail(email)

  async function submitEmail(e: React.FormEvent) {
    e.preventDefault()
    if (!validEmail(email)) return setError('email')
    if (mode === 'signup' && !adult) return
    setError(null)
    setBusy(true)
    try {
      await sendCode(address)
      setCode('')
      setStep('code')
    } finally {
      setBusy(false)
    }
  }

  async function submitCode(value = code) {
    if (value.length < 6 || busy) return
    setBusy(true)
    try {
      const answer = await verifyCode(address, value)
      if (answer === 'wrong') return setError('code')
      setError(null)
      if (answer === 'ok') return onDone(address, false)
      // a new address: made at once when the person already confirmed 18+ on the create form
      if (mode === 'signup') {
        createAccount(address)
        return onDone(address, true)
      }
      setAdult(false)
      setStep('finish')
    } finally {
      setBusy(false)
    }
  }

  const restart = () => {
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
              disabled={busy}
              autoFocus={!initial}
              describedBy={error === 'code' ? `${ids}-code-error` : ACCOUNT_PREVIEW ? `${ids}-preview` : undefined}
            />
            {error === 'code' ? (
              <p id={`${ids}-code-error`} role="alert" className="text-small text-danger-ink">
                That code didn’t work. Check it, or send a new one.
              </p>
            ) : null}
            {ACCOUNT_PREVIEW ? (
              <p id={`${ids}-preview`} className="text-small text-ink-3">
                This preview sends no email. Any six digits work.
              </p>
            ) : null}
          </div>
          <Button type="submit" size="tall" className="w-full" disabled={code.length < 6 || busy}>
            {busy ? 'Checking…' : mode === 'signup' ? 'Create account' : 'Log in'}
          </Button>
          <div className="-mb-2 -mt-1 flex flex-wrap justify-between gap-x-4">
            <TextButton onClick={restart}>Use another email</TextButton>
            <TextButton
              onClick={async () => {
                await sendCode(address)
                setCode('')
                setError(null)
                toast(ACCOUNT_PREVIEW ? 'New code ready. In this preview, any six digits work.' : `New code sent to ${address}`)
              }}
            >
              Send a new code
            </TextButton>
          </div>
        </form>
      ),
    }

  if (step === 'finish')
    return {
      step,
      title: 'Create your account',
      lead: `There’s no account for ${address} yet`,
      form: (
        <form
          className="flex flex-col gap-5"
          onSubmit={(e) => {
            e.preventDefault()
            if (!adult) return
            createAccount(address)
            onDone(address, true)
          }}
        >
          {adultBox}
          <Keeps />
          <Button type="submit" size="tall" className="w-full" disabled={!adult}>
            Create account
          </Button>
          <TextButton className="-my-2 self-start" onClick={restart}>
            Use another email
          </TextButton>
        </form>
      ),
    }

  return {
    step,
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
            onChange={(e) => {
              setEmail(e.target.value)
              if (error) setError(null)
            }}
            aria-invalid={error === 'email' || undefined}
            aria-describedby={error === 'email' ? `${ids}-email-error` : undefined}
          />
          {error === 'email' ? (
            <p id={`${ids}-email-error`} role="alert" className="text-small text-danger-ink">
              Enter an email like name@example.com
            </p>
          ) : null}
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

/* What an account keeps, said before one is made. Plain words, no icons. */
function Keeps() {
  return (
    <p className="text-small text-ink-2">
      Your account keeps your email and the fixed photos you save, until you delete them. Never your originals,
      where they were taken or the AI’s guess.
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

/*
  The pages' layout: plain paper, like the app's other pages, one column with the heading and its
  lead over the form, and no card. The grain band is the start screen's alone. The column starts at
  a set height rather than in the middle of the window, so it stays put when the steps change
  length; on a phone the fields follow the words closely, so the keyboard never covers the button.
*/
export function AuthLayout({ flow, switcher }: { flow: AuthFlow; switcher?: React.ReactNode }) {
  const compact = React.useContext(CompactContext)
  const Heading = React.useContext(PageHeadingContext) ? 'h1' : 'h2'
  return (
    <div
      className={cn(
        'mx-auto flex w-full flex-1 flex-col px-4 pb-10 pt-8',
        !compact && 'md:max-w-[448px] md:px-6 md:pb-16 md:pt-[clamp(48px,14vh,128px)]',
      )}
    >
      <div className="flex flex-col gap-2">
        <Heading
          className={cn(
            'text-[24px] font-semibold leading-[30px] tracking-[-0.01em] text-ink-1',
            !compact && 'md:text-section md:leading-[44px] md:tracking-[-0.02em]',
          )}
        >
          {flow.title}
        </Heading>
        <p className="text-balance break-words text-body text-ink-2">{flow.lead}</p>
      </div>
      <div className="mt-8">{flow.form}</div>
      {switcher ? <p className="mt-8 text-body text-ink-2">{switcher}</p> : null}
    </div>
  )
}
