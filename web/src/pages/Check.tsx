import * as React from 'react'
import { flushSync } from 'react-dom'
import { Link, useSearch } from 'wouter'
import { toast } from 'sonner'
import { X } from 'lucide-react'
import { BAND_LABEL, Wordmark } from '@/components/brand/band'
import { CompactContext, PageHeadingContext, Panel, Stage, StartScreen, WhichOneGoesOut, isEnding, type FlowCtx, type StepId } from '@/components/product/flow'
import { ResponsiveSheet } from '@/components/ui/sheet'
import { Button } from '@/components/ui/button'
import { FIX_STEPS, SCAN_STEPS, getSample, type Sample } from '@/lib/samples'
import { useMedia } from '@/lib/use-media'
import { cn } from '@/lib/utils'
import { isLevel, type Level } from '@/components/product/privacy-level'
import { ApiError, fixPhoto, liveChecks, liveLocation, photoSize, resultSample, uploadSample } from '@/lib/api'

type Live = ReturnType<typeof resultSample>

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
  const [level, setLevel] = React.useState<Level>(() => {
    const asked = params.get('level')
    return isLevel(asked) ? asked : 'normal'
  })
  const [hovered, setHovered] = React.useState<number | null>(null)
  const [sheet, setSheet] = React.useState(false)
  const desktop = useMedia('(min-width: 1024px)', true)
  const onBand = step === 'start' && desktop
  // on a phone the start's heading sits on the grain band too, so the header goes over it the same way
  const headerOnBand = step === 'start'
  // the endings (result, can't hide, couldn't check) run the photo full bleed down the left side
  const bleed = isEnding(step) && desktop

  // A photo of the user's own goes to the check server (api.ts); samples play their recorded result.
  const [upload, setUpload] = React.useState<{ file: File; sample: Sample } | null>(null)
  const [live, setLive] = React.useState<Live | null>(null)
  const asked = React.useRef(false)
  const camera = React.useRef<HTMLInputElement>(null)
  const library = React.useRef<HTMLInputElement>(null)

  // named steps advance one at a time, then the flow moves on. A live check holds on its last step
  // until the server answers (it streams how far it got, which moves the steps on).
  React.useEffect(() => {
    if (step !== 'scan' && step !== 'fixing') return
    const total = step === 'scan' ? SCAN_STEPS.length : FIX_STEPS.length
    const waiting = step === 'scan' && upload !== null && live === null
    if (waiting && progress >= total - 1) return
    const t = window.setTimeout(() => {
      if (progress < total) setProgress((p) => p + 1)
      else
        softly(() => {
          setProgress(2)
          if (step === 'fixing') return setStep(live ? live.outcome : 'result')
          if (live) {
            setSample(live.sample)
            // nothing to show before the fix (the first check didn't finish, or found nothing to mark):
            // go straight to the answer
            if (live.firstUnknown || !live.sample.clues.some((c) => c.rect)) return setStep(live.outcome)
          }
          setStep('found')
        })
    }, progress === total ? 500 : TICK)
    return () => window.clearTimeout(t)
  }, [step, progress, upload, live])

  const go = (s: StepId) =>
    softly(() => {
      if (s === 'scan' || s === 'fixing') setProgress(0)
      if (s === 'scan' && upload) {
        setLive(null)
        asked.current = false
        setSample(upload.sample)
      }
      setStep(s)
      window.scrollTo({ top: 0 })
    })

  // the live check starts when the user agrees; the location is read once, here
  React.useEffect(() => {
    if (step !== 'scan' || !upload || asked.current) return
    asked.current = true
    const ctrl = new AbortController()
    liveLocation()
      .then((where) =>
        fixPhoto(upload.file, where, level, ctrl.signal, (ev) => {
          // the server says how far it got: clues found, parts fixed, the final check
          const at = ev.type === 'found' ? 2 : ev.type === 'fixed' ? 3 : SCAN_STEPS.length - 1
          setProgress((p) => Math.max(p, Math.min(at, SCAN_STEPS.length - 1)))
        }),
      )
      .then((r) => setLive(resultSample(upload.sample, r)))
      .catch((e: Error) => {
        if (ctrl.signal.aborted) return
        toast(e.message)
        // The user can fix these (location off, photo type, 18+, the hourly limit): back to the start of
        // the check. Anything else from the server (down, timeout, out of checks, a provider error) is
        // "couldn't check", never a quiet return: unknown is never a pass, and the user should see it.
        if (!(e instanceof ApiError) || [400, 403, 429].includes(e.status)) return go('consent')
        go('unknown')
      })
    return () => {
      // leaving the step (Close, another photo) drops the answer
      if (!ctrl.signal.aborted) ctrl.abort()
      asked.current = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step === 'scan', upload])

  const onPhoto = async (file: File) => {
    if (!liveChecks) {
      toast('This preview isn’t connected to the checker yet. Try a sample.')
      return
    }
    const url = URL.createObjectURL(file)
    const s = uploadSample(url, await photoSize(url))
    setUpload({ file, sample: s })
    setLive(null)
    setSample(s)
    go('consent')
  }

  const saveFixed = () => {
    if (!live) return toast(sample.mode === 'screenshot' ? 'Fixed screenshot ready to share' : 'Fixed photo ready to share')
    const a = document.createElement('a')
    a.href = live.sample.photo!.fixed
    a.download = 'fixed-photo.jpg'
    a.click()
    toast('Fixed photo saved')
  }

  const ctx: FlowCtx = {
    sample,
    step,
    progress,
    adult,
    setAdult,
    level,
    setLevel,
    hovered,
    setHovered,
    go,
    pick: (id) => {
      setUpload(null)
      setLive(null)
      setSample(getSample(id))
      go('consent')
    },
    share: saveFixed,
    shareOriginal: () => setSheet(true),
    onPhoto,
    choose: (useCamera) => (useCamera ? camera : library).current?.click(),
  }

  return (
    // isolate, so the start's band can sit under everything but still over the page colour;
    // clipped sideways, since the band is as wide as the window
    <div className="isolate flex min-h-dvh flex-col overflow-x-clip bg-page">
      <header
        className={cn(
          'sticky top-0 z-20 bg-page shadow-[0_1px_0_var(--hairline)]',
          // on the desktop start the header sits on the band: no fill, light words, and it scrolls away with it
          headerOnBand && 'scheme-night relative bg-transparent shadow-none',
          // over a full-bleed ending the photo starts right under it, so no hairline
          bleed && 'shadow-none',
        )}
      >
        <div className="mx-auto flex h-16 max-w-[1344px] items-center justify-between px-4 md:px-12">
          <Link href="/" className="rounded-md" aria-label="Before You Post, home">
            <Wordmark />
          </Link>
          <Button asChild variant="ghost" size="sm" className={cn('px-3', headerOnBand && 'text-ink-1')}>
            <Link href="/">
              <X strokeWidth={1.5} /> Close
            </Link>
          </Button>
        </div>
      </header>

      <CompactContext.Provider value={!desktop}>
        <PageHeadingContext.Provider value={true}>
          {onBand ? (
            // a little above the middle of the window, where the eye lands
            <main className="mx-auto flex w-full max-w-[1344px] flex-1 flex-col justify-center px-12 pb-16 pt-8 [@media(max-height:860px)]:pb-6 [@media(max-height:860px)]:pt-4">
              <StartScreen ctx={ctx} />
            </main>
          ) : bleed ? (
            // the photo is the window's left side, edge to edge; the words are centred in the rest
            <main className="grid flex-1 grid-cols-[auto_minmax(0,1fr)]">
              <Stage ctx={ctx} className="vt-stage" />
              <div className="vt-panel flex px-8 xl:px-12">
                <div className="mx-auto flex w-full max-w-[460px] flex-col justify-center py-10">
                  <Panel ctx={ctx} />
                </div>
              </div>
            </main>
          ) : (
            <main className="mx-auto flex w-full max-w-[1344px] flex-1 flex-col px-4 pb-0 [--gutter:16px] md:px-12 md:[--gutter:48px] lg:grid lg:grid-cols-[minmax(0,1fr)_420px] lg:gap-16 lg:py-8">
              {/* the photo is the biggest thing on screen: no frame around it, as tall as the window allows */}
              <div className="lg:flex lg:min-h-[calc(100dvh-128px)] lg:items-center lg:justify-center">
                {/* on a phone the photo keeps a little air under the header's line */}
                {step === 'start' ? null : <Stage ctx={ctx} className="vt-stage mx-auto mt-4 w-full lg:mt-0" />}
              </div>
              <div className="vt-panel flex flex-1 flex-col pt-6 lg:justify-center lg:pt-0">
                <Panel ctx={ctx} />
              </div>
            </main>
          )}
        </PageHeadingContext.Provider>
      </CompactContext.Provider>

      {/* the phone's two ways in: the camera, or the photo library */}
      {(['camera', 'library'] as const).map((k) => (
        <input
          key={k}
          ref={k === 'camera' ? camera : library}
          type="file"
          accept="image/*,.heic,.heif"
          capture={k === 'camera' ? 'environment' : undefined}
          className="sr-only"
          tabIndex={-1}
          aria-hidden
          onChange={(e) => {
            const f = e.target.files?.[0]
            e.target.value = ''
            if (f) void onPhoto(f)
          }}
        />
      ))}

      {/* the prompt before the original goes out: both photos side by side, the fixed one ringed */}
      <ResponsiveSheet
        open={sheet}
        onOpenChange={setSheet}
        title="Which one goes out?"
        description={`They look the same to friends. Only one shows an AI ${BAND_LABEL[sample.before].toLowerCase()}.`}
        width={600}
      >
        <WhichOneGoesOut
          sample={sample}
          onShareFixed={() => {
            setSheet(false)
            saveFixed()
          }}
          onShareOriginal={() => {
            setSheet(false)
            toast('Original shared')
          }}
        />
      </ResponsiveSheet>
    </div>
  )
}
