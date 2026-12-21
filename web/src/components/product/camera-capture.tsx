import * as React from 'react'
import { Camera } from 'lucide-react'
import { Button } from '@/components/ui/button'

// Only a frame read directly from a live stream counts as a camera capture.
// A file picker with a capture hint may still return a photo from the library.
export function CameraCapture({ onCapture, onCancel }: { onCapture: (file: File) => void; onCancel: () => void }) {
  const video = React.useRef<HTMLVideoElement>(null)
  const [failure, setFailure] = React.useState(false)
  const [ready, setReady] = React.useState(false)
  const active = React.useRef(false)
  React.useEffect(() => {
    if (failure) return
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
    setReady(false)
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
    <main className="mx-auto flex w-full max-w-xl flex-1 flex-col justify-center gap-5 px-4 py-6">
      <h1 className="text-[24px] font-semibold text-ink-1">Take a photo</h1>
      {failure ? (
        <p className="text-body text-ink-2" role="alert">
          We couldn’t open the camera. You can still choose a photo from your library.
        </p>
      ) : (
        <video
          ref={video}
          muted
          autoPlay
          playsInline
          onPlaying={() => setReady(true)}
          className="max-h-[60dvh] w-full rounded-xl"
          aria-label="Live camera preview"
        />
      )}
      {!failure && (
        <Button size="tall" onClick={capture} disabled={!ready}>
          <Camera /> Take photo
        </Button>
      )}
      <Button variant="ghost" size="tall" onClick={onCancel}>
        Go back
      </Button>
    </main>
  )
}
