import * as React from 'react'
import { Link } from 'wouter'
import { ArrowLeft, EyeOff } from 'lucide-react'
import { PhoneScreen, staticCtx } from '@/components/product/phone-screen'
import { PhoneFrame, StatusBar, AppBar } from '@/components/product/phone'
import { CompactContext, Panel, Stage, WhichOneGoesOut, type FlowCtx } from '@/components/product/flow'
import { GuardContext } from '@/components/product/guard'
import { AccountsOff } from '@/components/account/accounts-off'
import { AuthLayout, useAuthFlow, type AuthMode, type AuthStep } from '@/components/account/auth'
import { useSaveAuth } from '@/components/account/save-to-account'
import { SavedScreen, ViewerBody } from '@/components/account/saved'
import { SettingsScreen } from '@/components/account/settings'
import { AccountSplit } from '@/components/account/split'
import { Wordmark } from '@/components/brand/band'
import { Button } from '@/components/ui/button'
import type { SavedPhoto } from '@/lib/account'
import { UNSCORED } from '@/lib/api'
import { played } from '@/lib/recording'
import { getSample } from '@/lib/samples'
import { useMedia } from '@/lib/use-media'

const porch = getSample('porch')
const pass = getSample('pass')
const shot = getSample('screenshot')

// The person's own photo, drawn with the porch: what the server has found, two of the clues swapped so far.
const own: FlowCtx['own'] = {
  scored: true,
  shares: true,
  clues: porch.clues.filter((c) => c.rect).map((c) => ({ ...c, changed: c.n < 3 })),
  sent: { size: [1650, 2048], located: true, saved: ['location', 'time', 'camera'] },
}

// The porch as a sample: the app plays what our server answered about it.
const recorded: FlowCtx['recorded'] = { on: porch.recording!.on, clues: own.clues }

const BOARD = [
  { title: 'Start', ctx: staticCtx({ sample: porch, step: 'start' }) },
  { title: 'Your photo will be sent to our server', ctx: staticCtx({ sample: porch, step: 'consent', own }) },
  { title: 'Fixing your photo', ctx: staticCtx({ sample: porch, step: 'scan', progress: 1, own }) },
  { title: 'The AI couldn’t place it', ctx: staticCtx({ sample: porch, step: 'result', own }) },
  {
    title: 'Fixed, not scored',
    ctx: staticCtx({
      sample: { ...porch, before: undefined, after: undefined },
      step: 'unscored',
      own: { ...own, scored: false, why: UNSCORED.no_location, sent: { size: [1650, 2048], located: false, saved: ['time', 'camera'] } },
    }),
  },
  { title: 'It still shows, one level up to try', ctx: staticCtx({ sample: { ...porch, after: 'town' }, step: 'miss', own }) },
  { title: 'Can’t hide it', ctx: staticCtx({ sample: { ...porch, after: 'town' }, step: 'miss', level: 'max', own }) },
  { title: 'Couldn’t check', ctx: staticCtx({ sample: porch, step: 'unknown', own }) },
  { title: 'Max picked', ctx: staticCtx({ sample: porch, step: 'consent', level: 'max', own }) },
  { title: 'A recorded sample', ctx: staticCtx({ sample: porch, step: 'scan', progress: 1, recorded }) },
  {
    title: 'A recorded sample, the AI couldn’t place it',
    ctx: staticCtx({ sample: played(porch, porch.recording!).sample, step: 'result', recorded }),
  },
  { title: 'A prepared sample, checking', ctx: staticCtx({ sample: pass, step: 'scan' }) },
  { title: 'A prepared sample, what gives it away', ctx: staticCtx({ sample: pass, step: 'found' }) },
  { title: 'A prepared sample, fixing', ctx: staticCtx({ sample: pass, step: 'fixing', progress: 1 }) },
  { title: 'Screenshot, swapped', ctx: staticCtx({ sample: shot, step: 'result' }) },
]

// screen security, drawn as it looks before the original is held
const GUARDED = { on: true, shown: false, setShown: () => {} }

// three saved copies, one of each sample, for the account screens (fixed dates, so shots repeat)
const SAVED: SavedPhoto[] = [
  { id: 'board-porch', savedAt: Date.UTC(2026, 11, 21, 18), kind: 'photo', sample: 'porch', aspect: porch.aspect, after: porch.after },
  { id: 'board-shot', savedAt: Date.UTC(2026, 11, 20, 18), kind: 'screenshot', sample: 'screenshot', aspect: shot.aspect, after: shot.after },
  { id: 'board-pass', savedAt: Date.UTC(2026, 11, 19, 18), kind: 'photo', sample: 'pass', aspect: pass.aspect, after: pass.after },
]

/* Every app screen in journey order, rendered from the same components as the live flow.
   Phones are drawn at real size; on a phone-width screen they shrink so the board never scrolls sideways. */
function useBoardScale() {
  const phone = useMedia('(width < 30rem)')
  const small = useMedia('(width < 22.5rem)')
  return small ? 0.65 : phone ? 0.74 : 1
}

export default function Screens() {
  const scale = useBoardScale()
  return (
    <div className="min-h-dvh bg-raised">
      <header className="mx-auto flex max-w-[1600px] flex-wrap items-end justify-between gap-6 px-6 pb-8 pt-10 md:px-12">
        <div className="flex flex-col gap-2">
          <Button asChild variant="link" className="self-start">
            <Link href="/">
              <ArrowLeft strokeWidth={1.5} /> Back to the site
            </Link>
          </Button>
          <h1 className="text-section font-semibold tracking-[-0.02em] text-ink-1">App screens</h1>
          <p className="text-body text-ink-2">Every screen in the app, in journey order.</p>
        </div>
        <Button asChild>
          <Link href="/check">Try the flow</Link>
        </Button>
      </header>
      <main className="mx-auto grid max-w-[1600px] grid-cols-[repeat(auto-fill,minmax(min(414px,100%),1fr))] gap-x-8 gap-y-14 px-6 pb-24 md:px-12">
        {BOARD.map((b, i) => (
          <Board key={b.title} n={i + 1} title={b.title}>
            <PhoneScreen ctx={b.ctx} scale={scale} label={b.title} />
          </Board>
        ))}
        <Board n={16} title="Log in">
          <AuthPhone label="Log in" mode="login" />
        </Board>
        <Board n={17} title="Check your email">
          <AuthPhone label="Check your email" mode="login" initial={{ step: 'code', email: 'you@example.com', code: '4821' }} />
        </Board>
        <Board n={18} title="Create an account">
          <AuthPhone label="Create an account" mode="signup" initial={{ email: 'you@example.com' }} />
        </Board>
        <Board n={19} title="Save to your account">
          <SavePromptPhone />
        </Board>
        <Board n={20} title="Saved photos">
          <AccountPhone label="Saved photos">
            <SavedScreen items={SAVED} onOpen={() => {}} />
          </AccountPhone>
        </Board>
        <Board n={21} title="A saved photo">
          <ViewerPhone />
        </Board>
        <Board n={22} title="Settings">
          <AccountPhone label="Settings">
            <SettingsScreen
              board
              session={{ email: 'you@example.com' }}
              saved={SAVED}
              screenSecurity
              setScreenSecurity={() => {}}
              level="normal"
              setLevel={() => {}}
              theme="light"
              setTheme={() => {}}
            />
          </AccountPhone>
        </Board>
        <Board n={23} title="Screen security on">
          <GuardContext.Provider value={GUARDED}>
            <PhoneScreen ctx={staticCtx({ sample: porch, step: 'found' })} scale={scale} label="Screen security on" />
          </GuardContext.Provider>
        </Board>
        <Board n={24} title="Holding to see the original">
          <GuardContext.Provider value={{ ...GUARDED, shown: true }}>
            <PhoneScreen ctx={staticCtx({ sample: porch, step: 'found' })} scale={scale} label="Holding to see the original" />
          </GuardContext.Provider>
        </Board>
        <Board n={25} title="Phone app, sharing the original (planned)">
          <SharePromptPhone />
        </Board>
        <Board n={26} title="Phone app, while recording (planned)">
          <RecordingPhone />
        </Board>
        <Board n={27} title="No accounts yet">
          <AuthPhone label="No accounts yet" mode="login" off />
        </Board>
      </main>
    </div>
  )
}

function Board({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col items-start gap-4" aria-label={title}>
      <h2 className="flex items-baseline gap-2 text-body font-medium text-ink-1">
        <span className="tabular text-ink-3">{String(n).padStart(2, '0')}</span>
        {title}
      </h2>
      {children}
    </section>
  )
}

/*
  The phone app, planned: a photo comes in from the share sheet and has to go out again, so asking for
  the original gets one question first. Drawn over the result screen.
*/
function SharePromptPhone() {
  const ctx = staticCtx({ sample: porch, step: 'result', own })
  const scale = useBoardScale()
  return (
    <PhoneFrame scale={scale} label="Phone app, sharing the original (planned)">
      <CompactContext.Provider value={true}>
        <StatusBar />
        <AppBar title="Ready to post" />
        <div className="flex flex-1 flex-col overflow-hidden px-4">
          <Stage ctx={{ ...ctx, compact: true }} className="mb-6 mt-1" />
          <Panel ctx={{ ...ctx, compact: true }} />
        </div>
        <div className="absolute inset-0 z-30 bg-[var(--overlay)]" />
        <div className="absolute inset-x-0 bottom-0 z-40 rounded-t-2xl bg-surface px-5 pb-8 pt-3">
          <div aria-hidden className="mx-auto mb-5 h-1 w-10 rounded-full bg-sunken" />
          <p className="text-lead font-semibold text-ink-1">Which one goes out?</p>
          <p className="mb-6 mt-2 text-body text-ink-2">They look the same to friends. Only one shows an AI your block.</p>
          <WhichOneGoesOut sample={porch} />
        </div>
      </CompactContext.Provider>
    </PhoneFrame>
  )
}

/* ---------- accounts and screen security ---------- */

/* The log in screens: the words and the form, and the photo in what is left under them. */
function AuthPhone({
  label,
  mode,
  initial,
  off = false,
}: {
  label: string
  mode: AuthMode
  initial?: { step?: AuthStep; email?: string; code?: string; adult?: boolean }
  off?: boolean // the server has no accounts
}) {
  const scale = useBoardScale()
  const flow = useAuthFlow({ mode, onDone: () => {}, initial: initial ?? {}, board: true })
  return (
    <PhoneFrame scale={scale} label={label}>
      <CompactContext.Provider value={true}>
        <StatusBar />
        <AppBar />
        <div className="flex flex-1 flex-col overflow-y-auto [scrollbar-width:none]">
          <AccountSplit>
            {off ? (
              <AccountsOff />
            ) : (
              <AuthLayout
                flow={flow}
                switcher={
                  flow.step === 'email' ? (
                    mode === 'login' ? (
                      <>
                        New here? <span className="text-brand-ink underline underline-offset-4">Create an account</span>
                      </>
                    ) : (
                      <>
                        Have an account? <span className="text-brand-ink underline underline-offset-4">Log in</span>
                      </>
                    )
                  ) : null
                }
              />
            )}
          </AccountSplit>
        </div>
      </CompactContext.Provider>
    </PhoneFrame>
  )
}

/* A page of the account on a phone: the app's header with the wordmark, then the page. */
function AccountPhone({ label, children }: { label: string; children: React.ReactNode }) {
  const scale = useBoardScale()
  return (
    <PhoneFrame scale={scale} label={label}>
      <CompactContext.Provider value={true}>
        <StatusBar />
        <PhoneHeader />
        <div className="flex flex-1 flex-col overflow-y-auto px-4 pb-10 pt-6 [scrollbar-width:none]">{children}</div>
      </CompactContext.Provider>
    </PhoneFrame>
  )
}

function PhoneHeader() {
  return (
    <div className="flex h-14 shrink-0 items-center justify-between px-4 shadow-[0_1px_0_var(--hairline)]">
      <Wordmark />
      <span className="flex items-center gap-2">
        <span className="inline-flex h-9 items-center rounded-md bg-brand px-3 text-body font-medium text-white">Fix a photo</span>
        <span className="grid size-9 place-items-center rounded-full bg-raised text-body font-semibold text-ink-1 shadow-[inset_0_0_0_1px_var(--hairline-strong)]">
          Y
        </span>
      </span>
    </div>
  )
}

/* The save prompt, logged out, drawn in place over the result (the live one is a drawer). */
function SavePromptPhone() {
  const ctx = staticCtx({ sample: porch, step: 'result', own })
  const scale = useBoardScale()
  const { flow, body } = useSaveAuth(() => {}, {}, true)
  return (
    <PhoneFrame scale={scale} label="Save to your account">
      <CompactContext.Provider value={true}>
        <StatusBar />
        <AppBar title="Ready to post" />
        <div className="flex flex-1 flex-col overflow-hidden px-4">
          <Stage ctx={{ ...ctx, compact: true }} className="mb-6 mt-1" />
          <Panel ctx={{ ...ctx, compact: true }} />
        </div>
        <div className="absolute inset-0 z-30 bg-[var(--overlay)]" />
        <div className="absolute inset-x-0 bottom-0 z-40 rounded-t-2xl bg-surface px-5 pb-8 pt-3">
          <div aria-hidden className="mx-auto mb-5 h-1 w-10 rounded-full bg-sunken" />
          <p className="text-lead font-semibold text-ink-1">{flow.title}</p>
          <p className="mb-6 mt-2 text-body text-ink-2">{flow.lead}</p>
          {body}
        </div>
      </CompactContext.Provider>
    </PhoneFrame>
  )
}

/* One saved photo, opened over the whole screen. */
function ViewerPhone() {
  const scale = useBoardScale()
  return (
    <PhoneFrame scale={scale} label="A saved photo">
      <CompactContext.Provider value={true}>
        <StatusBar />
        <AppBar />
        <div className="flex flex-1 flex-col overflow-y-auto [scrollbar-width:none]">
          <ViewerBody item={SAVED[0]} items={SAVED} />
        </div>
      </CompactContext.Provider>
    </PhoneFrame>
  )
}

/*
  The phone app, planned: a browser can't tell a page that the screen is being recorded, but iPhone
  tells an app (sceneCaptureState), and Android 15 does too. While it records, a calm line says so,
  the original's frame stays empty with a short note in place of the hold button, and the fixed copy
  stands in wherever there is one, until recording stops.
*/
function RecordingPhone() {
  const ctx = staticCtx({ sample: porch, step: 'found' })
  const scale = useBoardScale()
  return (
    <PhoneFrame scale={scale} label="Phone app, while recording (planned)">
      <CompactContext.Provider value={true}>
        <GuardContext.Provider value={{ ...GUARDED, locked: true }}>
          <StatusBar />
          <div className="mx-4 mb-1 flex items-center gap-2 rounded-lg bg-ink-1 px-3 py-2 text-small text-page">
            <EyeOff aria-hidden className="size-4 shrink-0" strokeWidth={1.75} />
            Your screen is being recorded. Originals stay hidden until it stops.
          </div>
          <AppBar title="What gives you away" />
          <div className="flex flex-1 flex-col overflow-y-auto px-4 [scrollbar-width:none]">
            <Stage ctx={{ ...ctx, compact: true }} className="mb-6 mt-1" />
            <Panel ctx={{ ...ctx, compact: true }} />
          </div>
        </GuardContext.Provider>
      </CompactContext.Provider>
    </PhoneFrame>
  )
}
