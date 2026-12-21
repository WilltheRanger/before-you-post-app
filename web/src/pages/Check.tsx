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
import { FIX_STEPS, LIVE_STEPS, SCAN_STEPS, getSample, type Clue, type Sample } from '@/lib/samples'
import { useMedia } from '@/lib/use-media'
import { cn } from '@/lib/utils'
import { isLevel, type Level } from '@/components/product/privacy-level'
import { ApiError, fixPhoto, liveChecks, resultSample, track, uploadSample } from '@/lib/api'
import { afterError } from '@/lib/outcome'
import { challenge, eligibleUpload, savedPosition } from '@/lib/phone-access'
import { MAX_MB, copyToSend, openPhoto } from '@/lib/photo'
import { capabilities, type Capabilities } from '@/lib/server'
import { CameraCapture } from '@/components/product/camera-capture'
import { GuardProvider } from '@/components/product/guard'
import { AccountMenu } from '@/components/account/account-menu'
import { readPrefs } from '@/lib/preferences'

// The person's own photo. It can only get a score if it was taken where they may be now: with the
// in-app camera, or with a location saved in the file to compare with theirs.
type Upload = { file: File; sample: Sample; camera: boolean; scored: boolean }

/*
  Step changes run inside a View Transition: the panel's words cross-fade with a short rise and the
  photo's marks cross-fade in place (styles in globals.css). Browsers without it, and reduced motion,
  simply change step.
*/
function softly(update: () => void) {
  if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches) return update()
  // a change that comes before the last one has settled skips it, which is fine and not an error
  document.startViewTransition(() => flushSync(update)).ready.catch(() => {})
}

const STEPS: StepId[] = ['start', 'consent', 'scan', 'found', 'fixing', 'result', 'miss', 'unscored', 'unknown']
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
  const onBand = step === 'start' && desktop && !capturing
  // on a phone the start's heading sits on the grain band too, so the header goes over it the same way
  const headerOnBand = step === 'start' && !capturing
  // the endings (result, can't hide, couldn't check) run the photo full bleed down the left side
  const bleed = isEnding(step) && desktop

  const [upload, setUpload] = React.useState<Upload | null>(null)
  const [clues, setClues] = React.useState<Clue[]>([]) // what the server has found and changed so far
  const [copy, setCopy] = React.useState<File | null>(null) // the fixed photo
  const [why, setWhy] = React.useState('')
  const [demo, setDemo] = React.useState(false)
  const server = React.useRef<Promise<Capabilities> | null>(null)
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
    setCopy(null)
    setSample(initialSample)
    setCapturing(false)
    setStep('start')
    window.scrollTo({ top: 0 })
  }

  // a sample's steps advance one at a time, then the flow moves on
  React.useEffect(() => {
    if (upload || (step !== 'scan' && step !== 'fixing')) return
    const total = step === 'scan' ? SCAN_STEPS.length : FIX_STEPS.length
    const t = window.setTimeout(
      () => {
        if (progress < total) setProgress((p) => p + 1)
        else
          softly(() => {
            setProgress(2)
            setStep(step === 'scan' ? 'found' : 'result')
          })
      },
      progress === total ? 500 : TICK,
    )
    return () => window.clearTimeout(t)
  }, [step, progress, upload])

  const go = (s: StepId) =>
    softly(() => {
      if (s === 'start') return reset()
      if (s === 'scan' || s === 'fixing') setProgress(0)
      if (s === 'scan' && upload) {
        setClues([])
        setWhy('')
        setSample(upload.sample)
      }
      setStep(s)
      window.scrollTo({ top: 0 })
    })

  // The person's own photo leaves here, once they have agreed. Their location is read now, only once
  // and only if the photo can get a score; every step they see is something the server has said.
  React.useEffect(() => {
    if (step !== 'scan' || !upload || !adult) return
    const ctrl = new AbortController()
    const { signal } = ctrl
    async function fix({ file, sample, camera, scored }: Upload) {
      // asked when they picked the photo; a server that was still waking up gets a second chance
      const can = await (server.current ?? capabilities()).catch(capabilities)
      server.current = null
      if (signal.aborted) return
      if (!can.fixes) throw new ApiError('Our photo fixer is switched off right now.', 0)
      const proof = can.turnstile ? await challenge(bot.current, signal) : null
      if (signal.aborted) return
      if (can.turnstile && !proof) throw new ApiError('We couldn’t verify this browser.', 403)
      const where = scored ? await eligibleUpload(file, camera) : null
      if (signal.aborted) return
      if (!where && !can.anywhere) throw new ApiError('We can only check a photo taken where you are now.', 0)
      const sent = await copyToSend(sample.photo!.original)
      if (!sent) throw new ApiError('We couldn’t open that photo again. Try another one.', 400)
      const response = await fixPhoto(sent, where, signal, proof, level, (p) => {
        const show = () => {
          setClues((seen) => track(seen, p))
          setProgress((at) => Math.max(at, p.type === 'checking' ? 2 : 1))
        }
        if (p.type === 'found') softly(show) // the list of clues moves the words
        else show()
      })
      const result = resultSample(sample, response, can.fake)
      const fixed = await (await fetch(response.photo)).blob()
      setProgress(LIVE_STEPS.length)
      await new Promise((done) => setTimeout(done, 500)) // the last step gets its tick
      if (signal.aborted) return
      setSample(result.sample)
      setCopy(new File([fixed], 'fixed-photo.jpg', { type: 'image/jpeg' }))
      setWhy(result.why ?? '')
      setDemo(can.fake)
      go(result.outcome)
    }
    fix(upload).catch((e: unknown) => {
      if (signal.aborted) return
      const reason = e instanceof ApiError ? e.message : 'We couldn’t reach the checker.'
      const next = afterError(e)
      go(next)
      if (next === 'consent') toast(reason)
      else setWhy(reason)
    })
    // leaving the step (Close, another photo) drops the answer
    return () => ctrl.abort()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, upload, adult])

  const onPhoto = async (file: File, camera = false) => {
    if (!liveChecks) return void toast('This copy of the app isn’t connected to our server. Try a sample.')
    if (!file.size || file.size > MAX_MB * 1024 * 1024) return void toast(`Choose a photo up to ${MAX_MB} MB.`)
    const id = ++sequence.current
    const url = URL.createObjectURL(file)
    const [img, saved] = await Promise.all([openPhoto(url), savedPosition(file)])
    if (sequence.current !== id || !img) {
      URL.revokeObjectURL(url)
      if (!img) toast('This browser can’t open that photo. Try a JPEG or PNG.')
      return
    }
    // Asking what the server can do says nothing about the photo, and it wakes a sleeping server
    // while the person reads what will be sent.
    server.current = capabilities()
    server.current.catch(() => {})
    const s = uploadSample(url, [img.naturalWidth, img.naturalHeight], !!saved)
    setUpload({ file, sample: s, camera, scored: camera || !!saved })
    setCapturing(false)
    setAdult(false)
    setCopy(null)
    setSample(s)
    go('consent')
  }

  // a phone opens its share sheet, which can also save the photo; a computer downloads it
  const shares =
    !!copy && matchMedia('(pointer: coarse)').matches && !!navigator.canShare?.({ files: [copy] })
  const shareFixed = () => {
    if (!copy) return void toast(sample.mode === 'screenshot' ? 'Fixed screenshot ready to share' : 'Fixed photo ready to share')
    if (shares)
      return void navigator.share({ files: [copy] }).catch((e: unknown) => {
        if (!(e instanceof DOMException && e.name === 'AbortError')) toast('We couldn’t open the share sheet. Try again.')
      })
    const a = document.createElement('a')
    a.href = sample.photo!.fixed
    a.download = copy.name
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
      setCopy(null)
      setSample(getSample(id))
      go('consent')
    },
    share: shareFixed,
    shareOriginal: () => setSheet(true),
    onPhoto,
    choose: (useCamera) => (useCamera ? setCapturing(true) : library.current?.click()),
    own: upload ? { scored: upload.scored, clues, shares, demo, why } : undefined,
    // the person's own photo: the fixed JPEG the server sent back is what gets saved, never the original
    saveInput: copy ? () => ({ kind: 'photo', aspect: sample.aspect, after: sample.after, file: copy }) : undefined,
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
          description={`They look the same to friends. Only one shows an AI ${BAND_LABEL[sample.before ?? 'block'].toLowerCase()}.`}
          width={600}
        >
          <WhichOneGoesOut
            sample={sample}
            onShareFixed={() => {
              setSheet(false)
              shareFixed()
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
