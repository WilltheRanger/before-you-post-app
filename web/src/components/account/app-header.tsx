import type { ReactNode } from 'react'
import { Link } from 'wouter'
import { Wordmark } from '@/components/brand/band'

/*
  The app's header, as on the check page: the wordmark home on the left, the page's own controls on
  the right, a hairline under it.
*/
export function AppHeader({ right }: { right?: ReactNode }) {
  return (
    <header className="sticky top-0 z-20 bg-page shadow-[0_1px_0_var(--hairline)]">
      <div className="mx-auto flex h-16 max-w-[1344px] items-center justify-between gap-3 px-4 md:px-12">
        <Link href="/" className="rounded-md" aria-label="Before You Post, home">
          <Wordmark />
        </Link>
        <div className="flex items-center gap-2">{right}</div>
      </div>
    </header>
  )
}
