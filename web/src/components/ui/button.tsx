import * as React from 'react'
import { Slot } from 'radix-ui'
import { cva, type VariantProps } from 'class-variance-authority'
import { cn } from '@/lib/utils'

// Thin token wrapper over a native button with Radix Slot for links (shadcn's Button pattern).
const buttonVariants = cva(
  'inline-flex shrink-0 select-none items-center justify-center gap-2 whitespace-nowrap rounded-md font-medium ' +
    'transition-[background-color,color,box-shadow,translate,scale] duration-[var(--dur-press)] ease-[var(--ease)] ' +
    'active:translate-y-0 active:scale-[0.97] disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-[18px] [&_svg]:shrink-0 ' +
    // it rises and shrinks under the hand, so for as long it can still be hit where its edge was
    'relative hover:after:absolute hover:after:inset-0 hover:after:-bottom-px active:after:absolute active:after:-inset-x-[1.6%] active:after:-inset-y-0.5 ' +
    // the words are medium, so every icon beside them gets the same slightly heavier line
    '[&_svg]:[stroke-width:1.75]',
  {
    variants: {
      variant: {
        // disabled reads as "not yet": a plain surface step, not a washed-out blue
        primary:
          'bg-brand text-white shadow-[0_1px_2px_var(--shadow-1)] hover:-translate-y-px hover:bg-brand-hover hover:shadow-[0_1px_2px_var(--shadow-1),0_6px_14px_-8px_var(--shadow-3)] disabled:bg-sunken disabled:text-ink-3 disabled:opacity-100 disabled:shadow-none',
        // white on a colour block, accent text, a faint lift
        onBlock:
          'bg-surface text-brand-ink shadow-[var(--shadow-card)] hover:-translate-y-px hover:text-ink-1 hover:shadow-[var(--shadow-float)]',
        secondary: 'bg-surface text-ink-1 shadow-[inset_0_0_0_1px_var(--hairline-strong)] hover:-translate-y-px hover:bg-raised hover:shadow-[inset_0_0_0_1px_var(--hairline-strong),0_6px_14px_-8px_var(--shadow-2)]',
        ghost: 'text-ink-2 hover:bg-raised hover:text-ink-1',
        // deleting for good: the one red button, only inside a confirmation
        danger:
          'bg-[var(--destructive)] text-white shadow-[0_1px_2px_var(--shadow-1)] hover:bg-[color-mix(in_oklab,var(--destructive),black_12%)]',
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
    // a link lines up with the words around it; set after the size, whose padding would win
    compoundVariants: [{ variant: 'link', class: 'px-0' }],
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
    // draggable: when the hand slips, a link is dragged and the press is lost
    // tabIndex: without one, Safari gives a pressed button no focus, and a closed sheet has nothing to give it back to
    const native = asChild ? { draggable: false } : { tabIndex: 0 }
    return <Comp ref={ref} {...native} className={cn(buttonVariants({ variant, size }), className)} {...props} />
  },
)
Button.displayName = 'Button'
