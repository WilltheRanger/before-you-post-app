import { Logo } from './logo'

export type Band = 'block' | 'town' | 'far'

// The plain answer, as a status: how close the AI's guess landed. Never the guess itself.
export const BAND_LABEL: Record<Band, string> = {
  block: 'Your block',
  town: 'Your town',
  far: 'Far off',
}

/* The wordmark is the logo set's Logo (logo.tsx): the comma mark and the name, sized in em. */
export function Wordmark({ className }: { className?: string }) {
  return <Logo className={className} />
}
