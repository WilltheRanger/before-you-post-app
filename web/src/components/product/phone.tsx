import * as React from 'react'
import { BatteryFull, ChevronLeft, SignalHigh, Wifi } from 'lucide-react'
import { cn } from '@/lib/utils'

/* A phone drawn in code: 390 × 844 screen, scaled as a whole so the UI inside stays real. */
export function PhoneFrame({
  children,
  scale = 1,
  className,
  label,
}: {
  children: React.ReactNode
  scale?: number
  className?: string
  label?: string
}) {
  const W = 390 + 24
  const H = 844 + 24
  return (
    <div
      className={cn('relative shrink-0', className)}
      style={{ width: W * scale, height: H * scale }}
      role="group"
      aria-label={label}
    >
      <div
        className="absolute left-0 top-0 origin-top-left rounded-[60px] bg-bezel p-3 shadow-[0_24px_48px_-16px_var(--shadow-3)]"
        style={{ width: W, height: H, transform: `scale(${scale})` }}
      >
        <div className="relative flex h-[844px] w-[390px] flex-col overflow-hidden rounded-[48px] bg-page">
          <div aria-hidden className="absolute left-1/2 top-3 z-20 h-[34px] w-[120px] -translate-x-1/2 rounded-full bg-black" />
          {children}
        </div>
      </div>
    </div>
  )
}

export function StatusBar({ className }: { className?: string }) {
  return (
    <div aria-hidden className={cn('flex h-[54px] shrink-0 items-center justify-between px-8 pt-1 text-[16px] font-semibold text-ink-1', className)}>
      <span className="tabular w-[54px] text-center">9:41</span>
      <span className="flex items-center gap-1.5">
        <SignalHigh className="size-[18px]" strokeWidth={2} />
        <Wifi className="size-[17px]" strokeWidth={2} />
        <BatteryFull className="size-[22px]" strokeWidth={1.75} />
      </span>
    </div>
  )
}

export function AppBar({ title, back = true, right }: { title?: string; back?: boolean; right?: React.ReactNode }) {
  return (
    <div className="grid h-11 shrink-0 grid-cols-[44px_1fr_44px] items-center px-2">
      {back ? (
        <span className="grid size-11 place-items-center text-ink-2">
          <ChevronLeft className="size-6" strokeWidth={1.75} aria-label="Back" />
        </span>
      ) : (
        <span />
      )}
      <span className="truncate text-center text-[length:var(--bar-title,15px)] font-medium text-ink-1">{title}</span>
      <span className="grid place-items-center">{right}</span>
    </div>
  )
}
