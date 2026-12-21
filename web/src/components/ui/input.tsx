import * as React from 'react'
import { cn } from '@/lib/utils'

/* A text field: white, a hairline edge, a blue ring when it has focus, red when it is wrong. */
export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => (
    <input
      ref={ref}
      className={cn(
        'h-12 w-full rounded-lg bg-surface px-4 text-body text-ink-1 placeholder:text-ink-3',
        'shadow-[inset_0_0_0_1px_var(--hairline-strong)] transition-shadow duration-[var(--dur-press)] ease-[var(--ease)]',
        'focus-visible:shadow-[inset_0_0_0_1.5px_var(--brand),0_0_0_3px_var(--brand-tint)] focus-visible:outline-none',
        'aria-[invalid=true]:shadow-[inset_0_0_0_1.5px_var(--danger-ink)]',
        'disabled:bg-raised disabled:text-ink-2',
        className,
      )}
      {...props}
    />
  ),
)
Input.displayName = 'Input'
