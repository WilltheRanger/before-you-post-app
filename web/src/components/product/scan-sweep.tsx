import { cn } from '@/lib/utils'

/*
  A line crossing the photo while the AI reads it, with a faint trail behind it. In the app it is drawn
  in the signature gradient; on the landing, where the hero mesh already holds the gradient, in ink.
  Transform only; under reduced motion it isn't drawn at all.
*/
export function ScanSweep({ tone = 'signature', className }: { tone?: 'signature' | 'ink'; className?: string }) {
  const fill = tone === 'signature' ? 'bg-[image:var(--signature)]' : 'bg-ink-1'
  return (
    <div aria-hidden className={cn('pointer-events-none absolute inset-0 overflow-hidden motion-reduce:hidden', className)}>
      <div className="absolute inset-x-0 top-0 h-[28%] animate-[scan-sweep_1900ms_var(--ease-sweep)_infinite]">
        <div className={cn('absolute inset-0 [mask-image:linear-gradient(to_bottom,transparent,black)]', fill, tone === 'signature' ? 'opacity-30' : 'opacity-[0.07]')} />
        <div className={cn('absolute inset-x-0 bottom-0', fill, tone === 'signature' ? 'h-[3px]' : 'h-[2px] opacity-60')} />
      </div>
    </div>
  )
}
