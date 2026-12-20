import { cn } from '@/lib/utils'

/*
  A chevron that grows a tail and steps right while its link or button is hovered or focused.
  The parent needs the `group` class. Under reduced motion the change is instant.
*/
export function HoverArrow({ className }: { className?: string }) {
  return (
    <svg
      aria-hidden
      viewBox="0 0 10 10"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cn('size-3! shrink-0 overflow-visible', className)}
    >
      <path
        d="M0 5h7"
        className="opacity-0 transition-opacity duration-[var(--dur-press)] ease-[var(--ease)] group-hover:opacity-100 group-focus-visible:opacity-100"
      />
      <path
        d="M1 1l4 4-4 4"
        className="transition-transform duration-[var(--dur-press)] ease-[var(--ease)] group-hover:translate-x-[3px] group-focus-visible:translate-x-[3px]"
      />
    </svg>
  )
}
