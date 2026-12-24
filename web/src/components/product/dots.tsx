import { cn } from '@/lib/utils'

/* Signal's typing indicator, used only while a check is really running. */
export function Dots({ className }: { className?: string }) {
  return (
    <span aria-hidden className={cn('inline-flex items-center gap-[3px]', className)}>
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="size-[5px] rounded-full bg-current forced-colors:bg-[CanvasText]"
          style={{ animation: `dot-step 1.2s var(--ease) ${i * 160}ms infinite var(--run, running)` }}
        />
      ))}
    </span>
  )
}
