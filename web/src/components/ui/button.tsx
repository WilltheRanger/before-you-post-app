import * as React from 'react'
import { Slot } from 'radix-ui'
import { cva, type VariantProps } from 'class-variance-authority'
import { cn } from '@/lib/utils'

// Thin token wrapper over a native button with Radix Slot for links (shadcn's Button pattern).
const buttonVariants = cva(
  'inline-flex shrink-0 select-none items-center justify-center gap-2 whitespace-nowrap rounded-md font-medium ' +
    'transition-[background-color,color,box-shadow,transform] duration-[var(--dur-press)] ease-[var(--ease)] ' +
    'active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-[18px] [&_svg]:shrink-0',
  {
    variants: {
      variant: {
        // disabled reads as "not yet": a plain surface step, not a washed-out green
        primary: 'bg-brand text-white hover:bg-brand-hover disabled:bg-sunken disabled:text-ink-3 disabled:opacity-100',
        // Signal's hero button: white on the color block, accent text, a faint lift
        onBlock:
          'bg-surface text-brand shadow-[0_1px_2px_rgb(26_27_23/0.06),0_2px_6px_rgb(26_27_23/0.05)] hover:text-brand-hover hover:shadow-[0_1px_2px_rgb(26_27_23/0.08),0_4px_12px_rgb(26_27_23/0.08)]',
        secondary: 'bg-surface text-ink-1 shadow-[inset_0_0_0_1px_var(--hairline-strong)] hover:bg-raised',
        ghost: 'text-ink-2 hover:bg-raised hover:text-ink-1',
        link: 'h-auto rounded-sm px-0 text-ink-2 underline decoration-hairline-strong underline-offset-4 hover:text-ink-1 hover:decoration-ink-3 active:scale-100',
      },
      size: {
        sm: 'h-9 px-4 text-body',
        md: 'h-11 px-5 text-base',
        // marketing actions on the color blocks, like signal.org's hero button
        lg: 'h-12 px-6 text-lead',
        // full-width actions inside the app: tall enough to hit, body-size words
        tall: 'h-12 px-5 text-body',
      },
    },
    defaultVariants: { variant: 'primary', size: 'md' },
  },
)

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot.Root : 'button'
    return <Comp ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props} />
  },
)
Button.displayName = 'Button'
