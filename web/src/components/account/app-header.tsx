import type { ReactNode } from 'react'
import { Link } from 'wouter'
import { Wordmark } from '@/components/brand/band'
import { cn } from '@/lib/utils'

/*
  The app's header, as on the check page: the wordmark home on the left, the page's own controls on
  the right, a hairline under it. On the grain band (the log in pages) it has no fill and light
  words, and scrolls away with the band.
*/
export function AppHeader({ right, onBand = false }: { right?: ReactNode; onBand?: boolean }) {
  return (
    <header
      className={cn(
        'sticky top-0 z-20 bg-page shadow-[0_1px_0_var(--hairline)]',
        onBand && 'scheme-night relative bg-transparent shadow-none',
      )}
    >
      <div className="mx-auto flex h-16 max-w-[1344px] items-center justify-between gap-3 px-4 md:px-12">
        <Link href="/" className="rounded-md" aria-label="Before You Post, home">
          <Wordmark />
        </Link>
        <div className="flex items-center gap-2">{right}</div>
      </div>
    </header>
  )
}
