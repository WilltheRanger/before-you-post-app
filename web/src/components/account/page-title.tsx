import * as React from 'react'
import { CompactContext, PageHeadingContext } from '@/components/product/layout-context'
import { cn } from '@/lib/utils'

/* The size of a page's title in the app: 24 on a phone, 40 on a desktop. */
export const titleSize = (compact: boolean) =>
  cn('font-semibold text-ink-1', compact ? 'text-[24px] leading-[30px] tracking-[-0.01em]' : 'text-section')

/* An account page's title and the one line under it. */
export function PageTitle({ title, lead }: { title: string; lead: string }) {
  const compact = React.useContext(CompactContext)
  const Heading = React.useContext(PageHeadingContext) ? 'h1' : 'h2'
  return (
    <div className="flex flex-col gap-2">
      <Heading className={titleSize(compact)}>{title}</Heading>
      <p className="text-pretty break-words text-body text-ink-2">{lead}</p>
    </div>
  )
}
