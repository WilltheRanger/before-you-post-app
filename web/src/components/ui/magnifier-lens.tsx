import * as React from 'react'
import { cn } from '@/lib/utils'

/*
  A round lens that follows a mouse or pen over a part of a picture (`view`) and shows it closer, so
  anyone can look for seams in a fixed crop themselves. Modelled on 21st.dev's MagnifierLens (baozhouqi), without an
  animation library: the lens is one element whose background is the same picture, placed with
  CSS variables (--lx, --ly: the pointer in the picture; --lw, --lh: the picture's size on screen).
  The lens is the cursor while it shows. It only fades and grows in; it follows the pointer at once.
  On a touch screen the picture stays plain, so a finger on it still scrolls the page.
*/
export function MagnifierLens({
  src,
  alt,
  view,
  zoom = 2.5,
  size = 128,
  className,
}: {
  src: string
  alt: string
  /** The part that shows, in the picture's own pixels (x, y, w, h of W × H). */
  view: { x: number; y: number; w: number; h: number; W: number; H: number }
  zoom?: number
  size?: number
  className?: string
}) {
  const ref = React.useRef<HTMLDivElement>(null)
  const [on, setOn] = React.useState(false)

  const track = (e: React.PointerEvent<HTMLDivElement>) => {
    const el = ref.current
    if (!el || e.pointerType === 'touch') return
    const r = el.getBoundingClientRect()
    el.style.setProperty('--lx', `${e.clientX - r.left}px`)
    el.style.setProperty('--ly', `${e.clientY - r.top}px`)
    el.style.setProperty('--lw', `${r.width}px`)
    el.style.setProperty('--lh', `${r.height}px`)
    if (!on) setOn(true)
  }

  const half = `${size / 2}px`
  // how many times larger than the part that shows the whole picture is, and how far its corner lies outside
  const { x, y, w, h, W, H } = view
  const at = (v: '--lx' | '--ly', box: '--lw' | '--lh', off: number) =>
    `calc(${half} - (var(${v}, 0px) + var(${box}, 0px) * ${off}) * ${zoom})`
  return (
    <div
      ref={ref}
      onPointerEnter={track}
      onPointerMove={track}
      onPointerLeave={() => setOn(false)}
      className={cn('relative', on && 'cursor-none', className)}
      style={{ aspectRatio: `${w} / ${h}` }}
    >
      <div role="img" aria-label={alt} className="absolute inset-0 overflow-hidden rounded-[inherit] bg-slot">
        <img
          src={src}
          alt=""
          loading="lazy"
          draggable={false}
          className="absolute max-w-none select-none"
          style={{ left: `${(-x / w) * 100}%`, top: `${(-y / h) * 100}%`, width: `${(W / w) * 100}%`, height: `${(H / h) * 100}%` }}
        />
      </div>
      <div
        aria-hidden
        className={cn(
          'pointer-events-none absolute left-0 top-0 z-10 rounded-full bg-page bg-no-repeat',
          // a paper ring, a hairline round it for light pictures, and the floating shadow
          'shadow-[0_0_0_3px_var(--card-surface),0_0_0_4px_var(--hairline-strong),var(--shadow-float)]',
          'transition-[opacity,scale] duration-[var(--dur-menu)] ease-[var(--ease)] motion-reduce:transition-none',
          on ? 'scale-100 opacity-100' : 'scale-90 opacity-0',
        )}
        style={{
          width: size,
          height: size,
          translate: `calc(var(--lx, 0px) - ${half}) calc(var(--ly, 0px) - ${half})`,
          backgroundImage: `url(${src})`,
          backgroundSize: `calc(var(--lw, 0px) * ${(zoom * W) / w}) calc(var(--lh, 0px) * ${(zoom * H) / h})`,
          backgroundPosition: `${at('--lx', '--lw', x / w)} ${at('--ly', '--lh', y / h)}`,
        }}
      />
    </div>
  )
}
