import * as React from 'react'
import { flushSync } from 'react-dom'
import { Link, useSearch } from 'wouter'
import { toast } from 'sonner'
import { X } from 'lucide-react'
import { Wordmark } from '@/components/brand/band'
import { CompactContext, Panel, Stage, StartScreen, type FlowCtx, type StepId } from '@/components/product/flow'
import { ResponsiveSheet } from '@/components/ui/sheet'
import { Button } from '@/components/ui/button'
import { FIX_STEPS, SCAN_STEPS, getSample, type Sample } from '@/lib/samples'
import { useMedia } from '@/lib/use-media'
import { cn } from '@/lib/utils'
import { isLevel, type Level } from '@/components/product/privacy-level'

/*
  Step changes run inside a View Transition: the panel's words cross-fade with a short rise and the
  photo's marks cross-fade in place (styles in globals.css). Browsers without it, and reduced motion,
  simply change step.
*/
function softly(update: () => void) {
  const doc = document as Document & { startViewTransition?: (cb: () => void) => unknown }
  if (!doc.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches) return update()
  doc.startViewTransition(() => flushSync(update))
}

const STEPS: StepId[] = ['start', 'consent', 'scan', 'found', 'fixing', 'result', 'miss', 'unknown']
const TICK = 900

/*
  The app itself: photo stage on the left, one panel of words and actions on the right; stacked on
  phones. A desktop starts on one centred column instead, since there is no photo yet.
*/
export default function Check() {
  const params = new URLSearchParams(useSearch())
  const initialSample = getSample(params.get('sample') ?? 'porch')
  const initialStep = (STEPS as string[]).includes(params.get('step') ?? '') ? (params.get('step') as StepId) : 'start'

  const [sample, setSample] = React.useState<Sample>(initialSample)
  const [step, setStep] = React.useState<StepId>(params.get('sample') && initialStep === 'start' ? 'consent' : initialStep)
  const [progress, setProgress] = React.useState(initialStep === 'scan' || initialStep === 'fixing' ? 0 : 2)
  const [adult, setAdult] = React.useState(false)
  const [showChanges, setShowChanges] = React.useState(false)
  const [level, setLevel] = React.useState<Level>(() => {
    const asked = params.get('level')
    return isLevel(asked) ? asked : 'normal'
  })
  const [hovered, setHovered] = React.useState<number | null>(null)
  const [sheet, setSheet] = React.useState(false)
  const desktop = useMedia('(min-width: 1024px)', true)
  const onBand = step === 'start' && desktop

  // named steps advance one at a time, then the flow moves on
  React.useEffect(() => {
    if (step !== 'scan' && step !== 'fixing') return
    const total = step === 'scan' ? SCAN_STEPS.length : FIX_STEPS.length
    const t = window.setTimeout(() => {
      if (progress < total) setProgress((p) => p + 1)
      else
        softly(() => {
          setProgress(2)
          setStep(step === 'scan' ? 'found' : 'result')
        })
    }, progress === total ? 500 : TICK)
    return () => window.clearTimeout(t)
  }, [step, progress])

  const go = (s: StepId) =>
    softly(() => {
      if (s === 'scan' || s === 'fixing') setProgress(0)
      if (s === 'result') setShowChanges(false)
      setStep(s)
      window.scrollTo({ top: 0 })
    })

  const ctx: FlowCtx = {
    sample,
    step,
    progress,
    adult,
    setAdult,
    showChanges,
    setShowChanges,
    level,
    setLevel,
    hovered,
    setHovered,
    go,
    pick: (id) => {
      setSample(getSample(id))
      go('consent')
    },
    share: () => toast('Fixed photo ready to share'),
    shareOriginal: () => setSheet(true),
  }

  return (
    // isolate, so the start's band can sit under everything but still over the page colour;
    // clipped sideways, since the band is as wide as the window
    <div className="isolate flex min-h-dvh flex-col overflow-x-clip bg-page">
      <header
        className={cn(
          'sticky top-0 z-20 bg-page shadow-[0_1px_0_var(--hairline)]',
          // on the desktop start the header sits on the band: no fill, light words, and it scrolls away with it
          onBand && 'scheme-night relative bg-transparent shadow-none',
        )}
      >
        <div className="mx-auto flex h-16 max-w-[1344px] items-center justify-between px-4 md:px-12">
          <Link href="/" className="rounded-md" aria-label="Before You Post, home">
            <Wordmark />
          </Link>
          <Button asChild variant="ghost" size="sm" className="px-3">
            <Link href="/">
              <X strokeWidth={1.5} /> Close
            </Link>
          </Button>
        </div>
      </header>

      <CompactContext.Provider value={!desktop}>
        {onBand ? (
          // a little above the middle of the window, where the eye lands
          <main className="mx-auto flex w-full max-w-[1344px] flex-1 flex-col justify-center px-12 pb-16 pt-8 [@media(max-height:860px)]:pb-6 [@media(max-height:860px)]:pt-4">
            <StartScreen ctx={ctx} />
          </main>
        ) : (
          <main className="mx-auto flex w-full max-w-[1344px] flex-1 flex-col px-4 pb-0 md:px-12 lg:grid lg:grid-cols-[minmax(0,1fr)_420px] lg:gap-16 lg:py-8">
            {/* the photo is the biggest thing on screen: no frame around it, as tall as the window allows */}
            <div className="lg:flex lg:min-h-[calc(100dvh-128px)] lg:items-center lg:justify-center">
              {step === 'start' ? null : <Stage ctx={ctx} className="vt-stage mx-auto w-full" />}
            </div>
            <div className="vt-panel flex flex-1 flex-col pt-6 lg:justify-center lg:pt-0">
              <Panel ctx={ctx} />
            </div>
          </main>
        )}
      </CompactContext.Provider>

      <ResponsiveSheet
        open={sheet}
        onOpenChange={setSheet}
        title="Share the original?"
        description="An AI found your block in it. The fixed photo looks the same to your friends."
      >
        <div className="flex flex-col gap-2">
          <Button
            size="tall"
            className="w-full"
            onClick={() => {
              setSheet(false)
              toast('Fixed photo ready to share')
            }}
          >
            Share fixed photo
          </Button>
          <Button
            size="tall"
            variant="ghost"
            className="w-full"
            onClick={() => {
              setSheet(false)
              toast('Original shared')
            }}
          >
            Share original anyway
          </Button>
        </div>
      </ResponsiveSheet>
    </div>
  )
}
