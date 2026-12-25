import * as React from 'react'
import { cn } from '@/lib/utils'

/*
  A round lens that follows a mouse or pen over parts of pictures (`Crop`) and shows them closer, so
  anyone can look for seams in a fixed crop themselves. Modelled on 21st.dev's MagnifierLens (baozhouqi), without an
  animation library: the lens is one element whose background is the picture under it. All the crops
  in it share one, so from one to the next only what it shows changes. It is fixed in the window:
  in the page it would scroll away from the hand and come back a frame later, all the way. So
  nothing round it may have a transform, as a Reveal has while it comes in.
  The lens is the cursor while it shows. It only fades and grows in; it follows the pointer at once.
  On a touch screen the pictures stay plain, so a finger on them still scrolls the page.
*/
export function MagnifierLens({ zoom = 2.5, size = 128, children }: { zoom?: number; size?: number; children: React.ReactNode }) {
  const root = React.useRef<HTMLDivElement>(null)
  const lens = React.useRef<HTMLDivElement>(null)
  const hand = React.useRef<{ x: number; y: number } | null>(null) // in the window
  const [on, setOn] = React.useState(false)

  const place = React.useCallback(() => {
    const at = hand.current
    let crop = at && under(root.current!.querySelectorAll('[data-crop]'), at.x, at.y)
    // pictures that are still coming in get theirs once they are there
    const panel = crop?.closest('[data-reveal]')
    if (panel && +getComputedStyle(panel).opacity < 1) crop = null
    setOn(!!crop)
    // off the pictures too, so that it goes out at the hand
    if (at) lens.current!.style.translate = `${at.x - size / 2}px ${at.y - size / 2}px`
    if (!at || !crop) return
    const photo = crop.querySelector('img')!
    const b = photo.getBoundingClientRect()
    Object.assign(lens.current!.style, {
      backgroundImage: `url("${photo.src}")`,
      backgroundSize: `${b.width * zoom}px ${b.height * zoom}px`,
      backgroundPosition: `${start(at.x - b.left, b.width, zoom, size)}px ${start(at.y - b.top, b.height, zoom, size)}px`,
    })
  }, [zoom, size])
  const leave = React.useCallback(() => {
    hand.current = null
    place()
  }, [place])

  // The page also moves under a hand that lies still. A zoom, or a push at a page that two fingers have zoomed,
  // changes where in the window that hand is, and nothing says so: the arrow is back until it moves.
  React.useEffect(() => {
    const glass = window.visualViewport
    // Firefox also says it of a page that isn't zoomed, whenever it rounds where that has scrolled to
    const push = () => glass!.scale > 1 && leave()
    window.addEventListener('scroll', place, { passive: true })
    glass?.addEventListener('resize', leave)
    glass?.addEventListener('scroll', push)
    return () => {
      window.removeEventListener('scroll', place)
      glass?.removeEventListener('resize', leave)
      glass?.removeEventListener('scroll', push)
    }
  }, [place, leave])

  const follow = (e: React.PointerEvent) => {
    if (e.pointerType === 'touch') return
    hand.current = { x: e.clientX, y: e.clientY }
    place()
  }

  return (
    // the arrow goes a moment later than the lens comes, so there is always one of them to see
    <div ref={root} onPointerEnter={follow} onPointerMove={follow} onPointerLeave={leave} onTransitionEnd={place} className={cn(on && 'cursor-none [transition:cursor_0s_50ms_allow-discrete]')}>
      {children}
      <div
        ref={lens}
        aria-hidden
        className={cn(
          'pointer-events-none fixed left-0 top-0 z-10 rounded-full bg-page bg-no-repeat print:hidden',
          // a paper ring, a hairline round it for light pictures, and the floating shadow
          'shadow-[0_0_0_3px_var(--card-surface),0_0_0_4px_var(--hairline-strong),var(--shadow-float)]',
          'transition-[opacity,scale] duration-[var(--dur-menu)] ease-[var(--ease)] motion-reduce:transition-none',
          on ? 'scale-100 opacity-100' : 'scale-90 opacity-0',
        )}
        style={{ width: size, height: size }}
      />
    </div>
  )
}

/** The crop at a place in the window. The thin gap between two belongs to the nearer one, or the lens would blink there. */
function under(crops: Iterable<Element>, x: number, y: number) {
  let found: Element | null = null
  let off = 2
  for (const crop of crops) {
    const b = crop.getBoundingClientRect()
    const d = Math.max(b.left - x, x - b.right, b.top - y, y - b.bottom)
    if (d < off) [found, off] = [crop, d]
  }
  return found
}

/** Where a photo starts in the lens, so that the place under the hand is in its middle. The photo's own edge never comes into it. */
export function start(at: number, whole: number, zoom: number, size: number) {
  return Math.min(0, Math.max(size - whole * zoom, size / 2 - at * zoom))
}

/** A part of a picture, in the picture's own pixels (x, y, w, h of W × H), for the lens to show closer. */
export function Crop({
  src,
  alt,
  view: { x, y, w, h, W, H },
  className,
}: {
  src: string
  alt: string
  view: { x: number; y: number; w: number; h: number; W: number; H: number }
  className?: string
}) {
  return (
    <div data-crop role="img" aria-label={alt} className={cn('relative overflow-hidden bg-slot', className)} style={{ aspectRatio: `${w} / ${h}` }}>
      <img
        src={src}
        alt=""
        loading="lazy"
        draggable={false}
        className="absolute max-w-none select-none"
        style={{ left: `${(-x / w) * 100}%`, top: `${(-y / h) * 100}%`, width: `${(W / w) * 100}%`, height: `${(H / h) * 100}%` }}
      />
    </div>
  )
}
