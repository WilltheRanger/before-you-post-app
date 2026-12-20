import { Link } from 'wouter'
import { ArrowLeft } from 'lucide-react'
import { PhoneScreen, staticCtx } from '@/components/product/phone-screen'
import { PhoneFrame, StatusBar, AppBar } from '@/components/product/phone'
import { CompactContext, Panel, Stage } from '@/components/product/flow'
import { Button } from '@/components/ui/button'
import { getSample } from '@/lib/samples'
import { useMedia } from '@/lib/use-media'

const porch = getSample('porch')
const pass = getSample('pass')
const shot = getSample('screenshot')

const BOARD = [
  { n: 1, title: 'Start', ctx: staticCtx({ sample: porch, step: 'start' }) },
  { n: 2, title: 'Before anything leaves your phone', ctx: staticCtx({ sample: porch, step: 'consent', adult: true }) },
  { n: 3, title: 'Checking', ctx: staticCtx({ sample: porch, step: 'scan', progress: 2 }) },
  { n: 4, title: 'What gives you away', ctx: staticCtx({ sample: porch, step: 'found' }) },
  { n: 5, title: 'Fixing quietly', ctx: staticCtx({ sample: porch, step: 'fixing', progress: 1 }) },
  { n: 6, title: 'The AI missed', ctx: staticCtx({ sample: porch, step: 'result', showChanges: true }) },
  { n: 8, title: 'Can’t fix quietly', ctx: staticCtx({ sample: porch, step: 'miss' }) },
  { n: 9, title: 'Couldn’t check', ctx: staticCtx({ sample: porch, step: 'unknown' }) },
  { n: 10, title: 'Boarding pass', ctx: staticCtx({ sample: pass, step: 'found' }) },
  { n: 11, title: 'Screenshot, swapped', ctx: staticCtx({ sample: shot, step: 'result', showChanges: true }) },
  { n: 12, title: 'Max picked', ctx: staticCtx({ sample: porch, step: 'found', level: 'max' }) },
]

/* Every app screen in journey order, rendered from the same components as the live flow.
   Phones are drawn at real size; on a phone-width screen they shrink so the board never scrolls sideways. */
const useBoardScale = () => (useMedia('(width < 30rem)') ? 0.74 : 1)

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
        {BOARD.slice(0, 6).map((b) => (
          <Board key={b.n} n={b.n} title={b.title}>
            <PhoneScreen ctx={b.ctx} scale={scale} label={b.title} />
          </Board>
        ))}
        <Board n={7} title="Share prompt">
          <SharePromptPhone />
        </Board>
        {BOARD.slice(6).map((b) => (
          <Board key={b.n} n={b.n} title={b.title}>
            <PhoneScreen ctx={b.ctx} scale={scale} label={b.title} />
          </Board>
        ))}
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

/* The share prompt drawn in place (the live one is a Vaul drawer), over the result screen. */
function SharePromptPhone() {
  const ctx = staticCtx({ sample: porch, step: 'result' })
  const scale = useBoardScale()
  return (
    <PhoneFrame scale={scale} label="Share prompt">
      <CompactContext.Provider value={true}>
        <StatusBar />
        <AppBar title="Ready to post" />
        <div className="flex flex-1 flex-col overflow-hidden px-4">
          <Stage ctx={{ ...ctx, compact: true }} className="mb-6 mt-1" />
          <Panel ctx={{ ...ctx, compact: true }} />
        </div>
        <div className="absolute inset-0 z-30 bg-[var(--overlay)]" />
        <div className="absolute inset-x-0 bottom-0 z-40 rounded-t-2xl bg-surface px-6 pb-10 pt-3">
          <div aria-hidden className="mx-auto mb-5 h-1 w-10 rounded-full bg-sunken" />
          <p className="text-lead font-semibold text-ink-1">Share the original?</p>
          <p className="mt-2 text-body text-ink-2">An AI found your block in it. The fixed photo looks the same to your friends.</p>
          <div className="mt-6 flex flex-col gap-1">
            <span className="flex h-[52px] items-center justify-center rounded-md bg-brand text-lead font-medium text-white">Share fixed photo</span>
            <span className="flex h-[52px] items-center justify-center rounded-md text-lead font-medium text-ink-2">Share original anyway</span>
          </div>
        </div>
      </CompactContext.Provider>
    </PhoneFrame>
  )
}
