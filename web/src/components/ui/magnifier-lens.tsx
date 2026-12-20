import * as React from 'react'
import { cn } from '@/lib/utils'

/*
  A round lens that follows a mouse or pen over a picture and shows it closer, so anyone can look
  for seams in a fixed crop themselves. Modelled on 21st.dev's MagnifierLens (baozhouqi), without an
  animation library: the lens is one element whose background is the same picture, placed with
  CSS variables (--lx, --ly: the pointer in the picture; --lw, --lh: the picture's size on screen).
  The lens is the cursor while it shows. It only fades and grows in; it follows the pointer at once.
  On a touch screen the picture stays plain, so a finger on it still scrolls the page.
*/
export function MagnifierLens({
  src,
  alt,
  width,
  height,
  zoom = 2.5,
  size = 128,
  className,
  imgClassName,
}: {
  src: string
  alt: string
  width: number
  height: number
  zoom?: number
  size?: number
  className?: string
  imgClassName?: string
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
  return (
    <div
      ref={ref}
      onPointerEnter={track}
      onPointerMove={track}
      onPointerLeave={() => setOn(false)}
      className={cn('relative', on && 'cursor-none', className)}
    >
      <img src={src} width={width} height={height} alt={alt} loading="lazy" draggable={false} className={imgClassName} />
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
          backgroundSize: `calc(var(--lw, 0px) * ${zoom}) calc(var(--lh, 0px) * ${zoom})`,
          backgroundPosition: `calc(${half} - var(--lx, 0px) * ${zoom}) calc(${half} - var(--ly, 0px) * ${zoom})`,
        }}
      />
    </div>
  )
}
