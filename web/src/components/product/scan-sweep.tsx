import { cn } from '@/lib/utils'

/*
  A line crossing the photo while the AI reads it, with a faint trail behind it, in the marks' colours:
  white on a photo, ink on a light screenshot. Transform only; under reduced motion it isn't drawn at all.
*/
export function ScanSweep({ className }: { className?: string }) {
  return (
    <div aria-hidden className={cn('pointer-events-none absolute inset-0 overflow-hidden motion-reduce:hidden', className)}>
      <div className="absolute inset-x-0 top-0 h-[28%] animate-[scan-sweep_1900ms_var(--ease-sweep)_infinite]">
        <div className="absolute inset-0 bg-marker opacity-15 [mask-image:linear-gradient(to_bottom,transparent,black)]" />
        <div className="absolute inset-x-0 bottom-0 h-[2px] bg-marker shadow-[0_0_0_1px_var(--marker-halo)]" />
      </div>
    </div>
  )
}
