import { cn } from '@/lib/utils'

/*
  The logo: a map pin bent into a comma. Three arcs on a 96-unit grid (ball r 22, tail r 62 and r 32)
  and a hole of r 8. The viewBox is cropped to the shape, so the mark lines up with the text by its box.
  Colour comes from --logo: #3a5bff on light, #7d93ff on dark. Without the token it falls back to blue.
*/
const COMMA = 'M70 29A22 22 0 1 0 31.077 43.057A32 32 0 0 1 27.053 88A62 62 0 0 0 70 29Z'
const HOLE = 'M56 29A8 8 0 0 0 40 29A8 8 0 0 0 56 29Z'

/* Under 24 px tall the hole closes up: pass small and it is left out. */
export function LogoMark({ className, small = false, title }: { className?: string; small?: boolean; title?: string }) {
  return (
    <svg
      viewBox="26 7 44 81"
      className={cn('h-6 w-auto shrink-0', className)}
      fill="currentColor"
      role={title ? 'img' : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
    >
      <path d={small ? COMMA : COMMA + HOLE} fillRule="evenodd" />
    </svg>
  )
}

/*
  Mark and name together. Sizes are in em, so it follows the text size it is given:
  mark 1.9 x the cap height, gap 0.62 x the cap height (Inter's cap height is 0.7275 em).
  align-top: sitting on a line of text it hung 2 px high in every header, beside words set in the middle.
*/
export function Logo({ className }: { className?: string }) {
  return (
    <span
      translate="no"
      className={cn(
        'inline-flex items-center gap-[0.451em] align-top text-lead font-semibold leading-none tracking-[-0.01em] text-ink-1',
        className,
      )}
    >
      <LogoMark className="h-[1.382em] text-[var(--logo,#3a5bff)]" />
      Before You Post
    </span>
  )
}
