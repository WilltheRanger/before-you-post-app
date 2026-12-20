import { cn } from '@/lib/utils'
import { Logo } from './logo'

export type Band = 'block' | 'town' | 'far'

// The plain answer, as a status: how close the AI's guess landed. Never the guess itself.
export const BAND_LABEL: Record<Band, string> = {
  block: 'Your block',
  town: 'Your town',
  far: 'Far off',
}

/*
  The band mark: one solid dot in the band's colour, like a status light. It marks which band the
  AI landed in and nothing else: no guess, no distance. (The owner found the rings icon AI-looking.)
*/
export function BandMark({ className }: { className?: string }) {
  return <span aria-hidden className={cn('inline-block size-2 shrink-0 rounded-full bg-current', className)} />
}

/* The wordmark is the logo set's Logo (logo.tsx): the comma mark and the name, sized in em. */
export function Wordmark({ className }: { className?: string }) {
  return <Logo className={className} />
}
