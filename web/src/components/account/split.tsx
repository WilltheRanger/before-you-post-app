import * as React from 'react'
import { CompactContext } from '@/components/product/layout-context'
import { getSample } from '@/lib/samples'
import { cn } from '@/lib/utils'

const PHOTO = getSample('porch').photo!.fixed

/*
  The account pages with no photos of the person's own to show: log in, create an account, and saved photos while
  logged out. A fixed copy fills the window's left side, as the photo does on the check page, so from one page to
  the next only the words change. The words start at a set height rather than in the middle, so they stay put when
  the steps change length. On a phone the words come first and the photo takes what is left under them: the
  keyboard covers the photo and never the button, and a window with little left shows none. Both are one tree, words
  first: a tablet can be turned while somebody types.
*/
export function AccountSplit({ children }: { children: React.ReactNode }) {
  const compact = React.useContext(CompactContext)
  return (
    <div className={compact ? 'flex flex-1 flex-col' : 'grid flex-1 grid-cols-[auto_minmax(0,1fr)]'}>
      <div className={compact ? 'px-4 pb-8 pt-8' : 'px-8 pb-12 pt-[clamp(40px,14vh,136px)]'}>
        <div className={cn('mx-auto w-full', compact ? 'max-w-[448px]' : 'max-w-[440px]')}>{children}</div>
      </div>
      <div
        className={
          compact
            ? 'relative min-h-0 flex-1'
            : 'sticky top-16 order-first h-[calc(100dvh-4rem)] w-[min(50vw,calc((100dvh-4rem)*0.806))] self-start bg-slot'
        }
      >
        {/* on a phone as tall as the room there is, and nothing where that is under 140 px */}
        <img
          src={PHOTO}
          alt=""
          draggable={false}
          className={cn(
            'absolute inset-x-0 bottom-0 w-full select-none object-cover',
            compact ? 'h-[clamp(0px,(100%-140px)*999,100%)] object-[10%_60%]' : 'h-full object-left',
          )}
        />
      </div>
    </div>
  )
}
