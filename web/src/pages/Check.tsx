import * as React from 'react'
import { flushSync } from 'react-dom'
import { Link, useSearch } from 'wouter'
import { toast } from 'sonner'
import { X } from 'lucide-react'
import { BAND_LABEL, Wordmark } from '@/components/brand/band'
import {
  CompactContext,
  PageHeadingContext,
  Panel,
  Stage,
  StartScreen,
  WhichOneGoesOut,
  isEnding,
  type FlowCtx,
  type StepId,
} from '@/components/product/flow'
import { ResponsiveSheet } from '@/components/ui/sheet'
import { Button } from '@/components/ui/button'
import { FIX_STEPS, SCAN_STEPS, getSample, type Sample } from '@/lib/samples'
import { useMedia } from '@/lib/use-media'
import { cn } from '@/lib/utils'
import { isLevel, type Level } from '@/components/product/privacy-level'
import { ApiError, fixPhoto, liveChecks, photoSize, resultSample, uploadSample } from '@/lib/api'
import { challenge, eligibleUpload } from '@/lib/phone-access'
import { capabilities } from '@/worker/transport'
import { CameraCapture } from '@/components/product/camera-capture'
import { PhotoFixer } from '@/components/product/photo-fixer'
import { GuardProvider } from '@/components/product/guard'
import { AccountMenu } from '@/components/account/account-menu'
import { readPrefs } from '@/lib/preferences'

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
  const initialStep = (STEPS as string[]).includes(params.get('step') ?? '')
    ? (params.get('step') as StepId)
    : 'start'

  const [sample, setSample] = React.useState<Sample>(initialSample)
  const [step, setStep] = React.useState<StepId>(
    params.get('sample') && initialStep === 'start' ? 'consent' : initialStep,
  )
  const [progress, setProgress] = React.useState(initialStep === 'scan' || initialStep === 'fixing' ? 0 : 2)
  const [adult, setAdult] = React.useState(false)
  // a level on the link wins; otherwise the one picked in Settings for new photos
  const [level, setLevel] = React.useState<Level>(() => {
    const asked = params.get('level')
    return isLevel(asked) ? asked : readPrefs().level
  })
  const [hovered, setHovered] = React.useState<number | null>(null)
  const [sheet, setSheet] = React.useState(false)
  const desktop = useMedia('(min-width: 1024px)', true)
  const [capturing, setCapturing] = React.useState(false)
  const [device, setDevice] = React.useState(false)
  const [demo, setDemo] = React.useState(false)
  const [originalSent, setOriginalSent] = React.useState(false)
  const onBand = step === 'start' && desktop && !capturing && !device
  // on a phone the start's heading sits on the grain band too, so the header goes over it the same way
  const headerOnBand = step === 'start' && !capturing && !device
  // the endings (result, can't hide, couldn't check) run the photo full bleed down the left side
  const bleed = isEnding(step) && desktop && !device

  // The server route and the device-only route share a file picker but never share consent.
  const [upload, setUpload] = React.useState<{ file: File; sample: Sample; camera: boolean } | null>(null)
  const [live, setLive] = React.useState<Live | null>(null)
  const asked = React.useRef(false)
  const bot = React.useRef<HTMLDivElement>(null)
  const library = React.useRef<HTMLInputElement>(null)
  const sequence = React.useRef(0)
  React.useEffect(
    () => () => {
      sequence.current++
    },
    [],
  )
  React.useEffect(
    () => () => {
      if (upload?.sample.photo) URL.revokeObjectURL(upload.sample.photo.original)
    },
    [upload],
  )

  function reset() {
    sequence.current++
    setAdult(false)
    setUpload(null)
    setLive(null)
    setSample(initialSample)
    setDevice(false)
    setCapturing(false)
    setDemo(false)
    setOriginalSent(false)
    setStep('start')
    window.scrollTo({ top: 0 })
  }

  function switchToDevice() {
    setAdult(false)
    setStep('consent')
    setDevice(true)
    window.scrollTo({ top: 0 })
  }

  // named steps advance one at a time, then the flow moves on. A live check holds on its last step
  // until the server answers (it streams how far it got, which moves the steps on).
  React.useEffect(() => {
    if (step !== 'scan' && step !== 'fixing') return
    const total = step === 'scan' ? SCAN_STEPS.length : FIX_STEPS.length
    const waiting = step === 'scan' && upload !== null && live === null
    if (waiting && progress >= total - 1) return
    const t = window.setTimeout(
      () => {
        if (progress < total) setProgress((p) => p + 1)
        else
          softly(() => {
            setProgress(2)
            if (step === 'fixing') return setStep(live ? live.outcome : 'result')
            if (live) {
              setSample(live.sample)
              // nothing to show before the fix (the first check didn't finish, or found nothing to mark):
              // go straight to the answer
              if (live.firstUnknown || live.outcome === 'unknown' || !live.sample.clues.some((c) => c.rect))
                return setStep(live.outcome)
            }
            setStep('found')
          })
      },
      progress === total ? 500 : TICK,
    )
    return () => window.clearTimeout(t)
  }, [step, progress, upload, live])

  const go = (s: StepId) =>
    softly(() => {
      if (s === 'start') return reset()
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
    if (step !== 'scan' || !upload || asked.current || !adult || device) return
    asked.current = true
    const ctrl = new AbortController()
    async function check(input: NonNullable<typeof upload>) {
      const server = await capabilities()
      if (ctrl.signal.aborted) return
      if (!server.serverFix) {
        toast('The server editor is unavailable. You can still fix this photo here.')
        return switchToDevice()
      }
      const proof = server.turnstile ? await challenge(bot.current, ctrl.signal) : null
      if (ctrl.signal.aborted) return
      if (server.turnstile && !proof) throw new ApiError('We couldn’t verify this browser.', 403)
      const where = await eligibleUpload(input.file, input.camera)
      if (ctrl.signal.aborted) return
      if (!where) {
        toast('We couldn’t match the photo to your location. You can still fix it here.')
        return switchToDevice()
      }
      setOriginalSent(true)
      const response = await fixPhoto(input.file, where, ctrl.signal, proof, level, (ev) => {
        // the server says how far it got: clues found, parts fixed, the final check
        const at = ev.type === 'found' ? 2 : ev.type === 'fixed' ? 3 : SCAN_STEPS.length - 1
        setProgress((p) => Math.max(p, Math.min(at, SCAN_STEPS.length - 1)))
      })
      if (ctrl.signal.aborted) return
      setDemo(server.fake)
      setLive(resultSample(input.sample, response, server.fake))
    }
    check(upload).catch((e: unknown) => {
      if (ctrl.signal.aborted) return
      toast(e instanceof ApiError ? e.message : 'We couldn’t reach the checker. You can still fix the photo here.')
      // The user can fix these (location, photo type, 18+, the hourly limit, browser check): back to the
      // start. Anything else from the server (down, timeout, out of checks, a provider error) is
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
  }, [step === 'scan', upload, adult, device])

  const onPhoto = async (file: File, camera = false) => {
    if (!file.size || file.size > 40 * 1024 * 1024) return void toast('Choose a photo up to 40 MB.')
    const id = ++sequence.current
    const url = URL.createObjectURL(file)
    const s = uploadSample(url, await photoSize(url))
    if (sequence.current !== id) {
      URL.revokeObjectURL(url)
      return
    }
    setUpload({ file, sample: s, camera })
    setCapturing(false)
    setOriginalSent(false)
    // Picking a file always starts locally. The original-upload screen
    // requires its own choice and its own age and consent confirmation.
    setDevice(true)
    setAdult(false)
    setLive(null)
    setSample(s)
    go('consent')
  }

  const saveFixed = () => {
    if (!live)
      return toast(sample.mode === 'screenshot' ? 'Fixed screenshot ready to share' : 'Fixed photo ready to share')
    const a = document.createElement('a')
    a.href = live.sample.photo!.fixed
    a.download = 'fixed-photo.jpg'
    a.click()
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
      sequence.current++
      setUpload(null)
      setLive(null)
      setSample(getSample(id))
      go('consent')
    },
    share: saveFixed,
    shareOriginal: () => setSheet(true),
    onPhoto,
    choose: (useCamera) => (useCamera ? setCapturing(true) : library.current?.click()),
    onDevice: upload ? switchToDevice : undefined,
    demo,
    // the person's own photo: the fixed JPEG the server sent back is what gets saved, never the original
    saveInput: live
      ? async () => ({
          kind: live.sample.mode,
          aspect: live.sample.aspect,
          after: live.sample.after,
          file: await (await fetch(live.sample.photo!.fixed)).blob(),
        })
      : undefined,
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
          <div className="flex items-center gap-2">
            {/* logged in, the account menu; logged out the header stays quiet, and saving asks */}
            <AccountMenu loggedOut="none" />
            <Button asChild variant="ghost" size="sm" className={cn('px-3', headerOnBand && 'text-ink-1')}>
              <Link href="/">
                <X strokeWidth={1.5} /> Close
              </Link>
            </Button>
          </div>
        </div>
      </header>

      <GuardProvider>
        <CompactContext.Provider value={!desktop}>
          <PageHeadingContext.Provider value={true}>
            {capturing ? (
              <CameraCapture onCapture={(file) => void onPhoto(file, true)} onCancel={reset} />
            ) : device && upload ? (
              <PhotoFixer
                file={upload.file}
                camera={upload.camera}
                initialLevel={level}
                reset={reset}
                checkedBefore={originalSent}
                onlineOptions={
                  liveChecks && !originalSent && upload.file.size <= 15 * 1024 * 1024
                    ? (selected) => {
                        setLevel(selected)
                        setAdult(false)
                        setDevice(false)
                        window.scrollTo({ top: 0 })
                      }
                    : undefined
                }
              />
            ) : onBand ? (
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
                  {step === 'scan' && upload && <div ref={bot} />}
                </div>
              </main>
            )}
          </PageHeadingContext.Provider>
        </CompactContext.Provider>

        {/* A file from the picker is always a library photo, even on a mobile browser. */}
        <input
          ref={library}
          type="file"
          accept="image/*,.heic,.heif"
          className="sr-only"
          tabIndex={-1}
          aria-hidden
          onChange={(e) => {
            const f = e.target.files?.[0]
            e.target.value = ''
            if (f) void onPhoto(f)
          }}
        />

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
      </GuardProvider>
    </div>
  )
}
