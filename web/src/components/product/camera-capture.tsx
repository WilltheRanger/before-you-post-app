import * as React from 'react'
import { Camera } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useCloseOnBack } from '@/lib/close-on-back'
import { barRef } from '@/lib/toast'
import { cn } from '@/lib/utils'

/*
  The camera, on a phone. Only a frame read directly from a live stream counts as a camera capture; a file
  picker with a capture hint may still return a photo from the library. The view runs edge to edge under the
  header, where the photo stays in the steps after it, and is never cropped: what the frame holds is what gets
  taken. The two buttons are the bar the other steps have. Without a camera, the photo library is one tap away.
*/
export function CameraCapture({
  onCapture,
  onCancel,
  onLibrary,
}: {
  onCapture: (file: File) => void
  onCancel: () => void
  onLibrary: () => void
}) {
  const video = React.useRef<HTMLVideoElement>(null)
  const [failure, setFailure] = React.useState(false)
  const [ready, setReady] = React.useState(false)
  const [taken, setTaken] = React.useState(false)
  const active = React.useRef(false)
  useCloseOnBack(true, onCancel)
  React.useEffect(() => {
    if (failure) return
    const feed = video.current
    let current: MediaStream | undefined,
      cancelled = false
    active.current = true
    async function open() {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 2048 }, height: { ideal: 1536 } },
        audio: false,
      })
      if (cancelled || !video.current) {
        stream.getTracks().forEach((track) => track.stop())
        return
      }
      current = stream
      video.current.srcObject = stream
      await video.current.play()
    }
    open().catch(() => {
      if (!cancelled) setFailure(true)
    })
    return () => {
      active.current = false
      cancelled = true
      feed?.pause() // or its last picture, still on the screen, turns black when the camera goes off
      current?.getTracks().forEach((track) => track.stop())
    }
  }, [failure])
  function capture() {
    const feed = video.current
    if (!feed?.videoWidth || !feed.videoHeight || feed.readyState < 2) return
    const frame = document.createElement('canvas')
    frame.width = feed.videoWidth
    frame.height = feed.videoHeight
    const ctx = frame.getContext('2d')
    if (!ctx) {
      setFailure(true)
      return
    }
    setTaken(true)
    ctx.drawImage(feed, 0, 0)
    frame.toBlob(
      (blob) => {
        if (!active.current) return
        if (blob) onCapture(new File([blob], 'capture.jpg', { type: 'image/jpeg' }))
        else setFailure(true)
      },
      'image/jpeg',
      0.97,
    )
  }
  return (
    <main className="flex w-full flex-1 flex-col">
      {failure ? null : (
        // the height left by the header, the title and the bar (a phone held sideways hides the title, for a taller view);
        // until the camera opens, its usual shape
        <video
          ref={video}
          muted
          autoPlay
          playsInline
          onPlaying={() => setReady(true)}
          className={cn(
            'max-h-[calc(100svh-230px)] w-full bg-sunken object-contain [@media(max-height:480px)]:max-h-[calc(100svh-152px)]',
            !ready && 'aspect-[3/4]',
          )}
          aria-label="Live camera preview"
        />
      )}
      <div
        className={cn('flex flex-col gap-2 px-4 pt-6 md:px-12', !failure && '[@media(max-height:480px)]:sr-only')}
        role={failure ? 'alert' : undefined}
      >
        <h1 className="text-[24px] font-semibold leading-[30px] tracking-[-0.01em] text-ink-1">
          {failure ? 'We couldn’t open the camera' : 'Take a photo'}
        </h1>
        {failure ? <p className="text-body text-ink-2">You can still choose a photo from your library.</p> : null}
      </div>
      {/* wraps like the check page's own bar: the main button goes on top where the two don't fit side by side */}
      <div ref={barRef} className="sticky bottom-0 mt-auto flex flex-wrap-reverse gap-x-2 gap-y-1 bg-page px-4 pb-7 pt-3 shadow-[0_-1px_0_var(--hairline)] md:px-12">
        <Button variant="ghost" size="tall" className="grow max-[374px]:px-3" onClick={onCancel}>
          Go back
        </Button>
        {failure ? (
          <Button size="tall" className="grow-[99] px-4 max-[374px]:px-3" onClick={onLibrary}>
            Choose from your photos
          </Button>
        ) : (
          <Button size="tall" className="grow-[99]" onClick={capture} disabled={!ready || taken}>
            <Camera strokeWidth={1.75} />
            <span>Take photo</span>
          </Button>
        )}
      </div>
    </main>
  )
}
