import * as React from 'react'
import { Switch as SwitchPrimitive } from 'radix-ui'
import { cn } from '@/lib/utils'

export const Switch = React.forwardRef<
  React.ElementRef<typeof SwitchPrimitive.Root>,
  React.ComponentPropsWithoutRef<typeof SwitchPrimitive.Root>
>(({ className, ...props }, ref) => (
  <SwitchPrimitive.Root
    ref={ref}
    className={cn(
      'relative inline-flex h-6 w-10 shrink-0 items-center rounded-full bg-sunken shadow-[inset_0_0_0_1.5px_var(--ink-3)] data-[state=checked]:shadow-none',
      'transition-colors duration-[var(--dur-press)] ease-[var(--ease)] data-[state=checked]:bg-brand',
      className,
    )}
    {...props}
  >
    <SwitchPrimitive.Thumb
      className={cn(
        'block size-5 translate-x-0.5 rounded-full bg-white shadow-[0_1px_2px_var(--shadow-3)]',
        'transition-transform duration-[var(--dur-press)] ease-[var(--ease)] data-[state=checked]:translate-x-[18px]',
      )}
    />
  </SwitchPrimitive.Root>
))
Switch.displayName = 'Switch'
