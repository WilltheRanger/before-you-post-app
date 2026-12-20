import { cn } from '@/lib/utils'

/*
  The one place the signature gradient appears: a line crossing the photo while the AI reads it,
  with a faint trail behind it. Transform only; under reduced motion it isn't drawn at all.
*/
export function ScanSweep({ className }: { className?: string }) {
  return (
    <div aria-hidden className={cn('pointer-events-none absolute inset-0 overflow-hidden motion-reduce:hidden', className)}>
      <div className="absolute inset-x-0 top-0 h-[28%] animate-[scan-sweep_1900ms_var(--ease-sweep)_infinite]">
        <div className="absolute inset-0 bg-[image:var(--signature)] opacity-30 [mask-image:linear-gradient(to_bottom,transparent,black)]" />
        <div className="absolute inset-x-0 bottom-0 h-[3px] bg-[image:var(--signature)]" />
      </div>
    </div>
  )
}
