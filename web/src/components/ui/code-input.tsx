import { OTPInput, REGEXP_ONLY_DIGITS, type SlotProps } from 'input-otp'
import { cn } from '@/lib/utils'

/*
  The six-digit code, from input-otp (MIT, the field shadcn's InputOTP wraps): one real input under
  six boxes, so typing, pasting and the phone's code autofill all work, and a screen reader hears
  one field. Three and three, with a short rule between them, as wide as the field before it.
*/
export function CodeInput({
  value,
  onChange,
  onComplete,
  invalid = false,
  readOnly = false,
  autoFocus = false,
  id,
  describedBy,
}: {
  value: string
  onChange: (v: string) => void
  onComplete?: (v: string) => void
  invalid?: boolean
  readOnly?: boolean // while the code is checked: a field that is switched off loses the keyboard
  autoFocus?: boolean
  id?: string
  describedBy?: string
}) {
  // The library reports a code that becomes whole, so not one that takes the place of another
  const replace = (v: string) => {
    onChange(v)
    if (value.length === 6) onComplete?.(v)
  }
  return (
    <OTPInput
      id={id}
      maxLength={6}
      value={value}
      onChange={(v) => {
        const others = [...v].filter((digit, i) => digit !== value[i]).length
        // filled in by the phone. Typing over a code changes one digit at a time, and isn't done after the first
        if (v.length === 6 && others > 1) replace(v)
        else onChange(v)
      }}
      onPasteCapture={(e) => {
        const pasted = e.clipboardData.getData('text/plain').replace(/\D/g, '')
        if (readOnly || pasted.length !== 6) return
        e.preventDefault() // at the caret it would mix with the code before it
        e.stopPropagation()
        replace(pasted)
      }}
      onComplete={onComplete}
      pattern={REGEXP_ONLY_DIGITS}
      inputMode="numeric"
      autoComplete="one-time-code"
      autoFocus={autoFocus}
      readOnly={readOnly}
      aria-invalid={invalid || undefined}
      aria-describedby={describedBy}
      containerClassName="flex items-center gap-2 has-[input:read-only]:opacity-60"
      render={({ slots }) => (
        <>
          <div className="flex flex-1 gap-2">
            {slots.slice(0, 3).map((s, i) => (
              <Slot key={i} {...s} invalid={invalid} />
            ))}
          </div>
          <span aria-hidden className="h-px w-3 shrink-0 bg-ink-3" />
          <div className="flex flex-1 gap-2">
            {slots.slice(3).map((s, i) => (
              <Slot key={i} {...s} invalid={invalid} />
            ))}
          </div>
        </>
      )}
    />
  )
}

function Slot({ char, isActive, hasFakeCaret, invalid }: SlotProps & { invalid: boolean }) {
  return (
    <div
      className={cn(
        'tabular relative grid h-14 min-w-0 flex-1 place-items-center rounded-lg bg-surface text-[24px] font-semibold leading-none text-ink-1',
        'shadow-[inset_0_0_0_1px_var(--edge)] transition-shadow duration-[var(--dur-press)] ease-[var(--ease)]',
        invalid && 'shadow-[inset_0_0_0_1.5px_var(--danger-ink)]',
        isActive && 'shadow-[inset_0_0_0_1.5px_var(--focus),0_0_0_3px_var(--brand-tint)]',
        isActive && invalid && 'shadow-[inset_0_0_0_1.5px_var(--danger-ink),0_0_0_3px_var(--brand-tint)]',
      )}
    >
      {char}
      {hasFakeCaret ? <span aria-hidden className="code-caret h-6 w-px bg-ink-1" /> : null}
    </div>
  )
}
