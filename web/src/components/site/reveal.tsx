import * as React from 'react'
import { cn } from '@/lib/utils'

/*
  Scroll reveal: a 16px rise and fade, once. Only what starts below the fold is hidden, so nothing
  in the first view ever blinks, and nothing is hidden under reduced motion.
*/
export function Reveal({
  as = 'div',
  delay = 0,
  margin = '0px 0px -8% 0px',
  className,
  children,
  ...rest
}: { as?: 'div' | 'li'; delay?: number; margin?: string } & React.HTMLAttributes<HTMLElement>) {
  const ref = React.useRef<HTMLElement>(null)
  const [state, setState] = React.useState<'idle' | 'hidden' | 'shown'>('idle')

  React.useLayoutEffect(() => {
    const el = ref.current
    if (!el || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    if (el.getBoundingClientRect().top < window.innerHeight * 0.92) return
    setState('hidden')
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setState('shown')
          io.disconnect()
        }
      },
      { rootMargin: margin },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [margin])

  return React.createElement(
    as,
    {
      ref,
      'data-reveal': state === 'idle' ? undefined : state,
      style: delay ? ({ '--reveal-delay': `${delay}ms` } as React.CSSProperties) : undefined,
      className: cn(className),
      ...rest,
    },
    children,
  )
}
