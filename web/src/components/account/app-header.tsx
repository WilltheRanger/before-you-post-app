import type { ReactNode } from 'react'
import { Link } from 'wouter'
import { Wordmark } from '@/components/brand/band'
import { cn } from '@/lib/utils'

/*
  The app's header, as on the check page: the wordmark home on the left, the page's own controls on
  the right, a hairline under it. Over a photo that starts right under it there is no line.
*/
export function AppHeader({ right, bleed = false }: { right?: ReactNode; bleed?: boolean }) {
  return (
    <header className={cn('sticky top-0 z-20 bg-page', !bleed && 'shadow-[0_1px_0_var(--hairline)]')}>
      <div className="mx-auto flex h-16 max-w-[1344px] items-center justify-between gap-2 px-4 md:px-12">
        <Link href="/" className="-my-2.5 whitespace-nowrap rounded-md py-2.5" aria-label="Before You Post, home">
          {/* smaller where the account button beside it needs the room */}
          <Wordmark className="max-[349px]:text-body" />
        </Link>
        <div className="flex items-center gap-2">{right}</div>
      </div>
    </header>
  )
}
