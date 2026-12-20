import * as React from 'react'
import { Accordion as AccordionPrimitive } from 'radix-ui'
import { Plus } from 'lucide-react'
import { cn } from '@/lib/utils'

export const Accordion = AccordionPrimitive.Root

export const AccordionItem = React.forwardRef<
  React.ElementRef<typeof AccordionPrimitive.Item>,
  React.ComponentPropsWithoutRef<typeof AccordionPrimitive.Item>
>(({ className, ...props }, ref) => (
  <AccordionPrimitive.Item ref={ref} className={cn('border-b border-hairline', className)} {...props} />
))
AccordionItem.displayName = 'AccordionItem'

export const AccordionTrigger = React.forwardRef<
  React.ElementRef<typeof AccordionPrimitive.Trigger>,
  React.ComponentPropsWithoutRef<typeof AccordionPrimitive.Trigger>
>(({ className, children, ...props }, ref) => (
  <AccordionPrimitive.Header className="flex">
    <AccordionPrimitive.Trigger
      ref={ref}
      className={cn(
        'group flex flex-1 items-center justify-between gap-6 py-5 text-left text-lead font-medium text-ink-1',
        'transition-colors duration-[var(--dur-press)] hover:text-brand-ink',
        className,
      )}
      {...props}
    >
      {children}
      <Plus
        aria-hidden
        className="size-[18px] shrink-0 text-ink-3 transition-transform duration-[var(--dur-menu)] ease-[var(--ease)] group-data-[state=open]:rotate-45"
        strokeWidth={1.5}
      />
    </AccordionPrimitive.Trigger>
  </AccordionPrimitive.Header>
))
AccordionTrigger.displayName = 'AccordionTrigger'

export const AccordionContent = React.forwardRef<
  React.ElementRef<typeof AccordionPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof AccordionPrimitive.Content>
>(({ className, children, ...props }, ref) => (
  <AccordionPrimitive.Content ref={ref} className="overflow-hidden text-body text-ink-2 data-[state=closed]:animate-[accordion-up_240ms_var(--ease)] data-[state=open]:animate-[accordion-down_320ms_var(--ease)]" {...props}>
    <div className={cn('max-w-[34rem] pb-6', className)}>{children}</div>
  </AccordionPrimitive.Content>
))
AccordionContent.displayName = 'AccordionContent'
