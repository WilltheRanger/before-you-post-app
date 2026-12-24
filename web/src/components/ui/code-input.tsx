import * as React from 'react'
import { OTPInput, REGEXP_ONLY_DIGITS, type SlotProps } from 'input-otp'
import { cn } from '@/lib/utils'

/*
  The six-digit code, from input-otp (MIT, the field shadcn's InputOTP wraps): one real input under
  six boxes, so typing, pasting and the phone's code autofill all work, and a screen reader hears
  one field. Three and three, with a short rule between them, as wide as the field before it.
*/
export function CodeInput({
  ref,
  value,
  onChange,
  onComplete,
  invalid = false,
  readOnly = false,
  autoFocus = false,
  id,
  describedBy,
}: {
  ref?: React.Ref<HTMLInputElement>
  value: string
  onChange: (v: string) => void
  onComplete?: (v: string) => void
  invalid?: boolean
  readOnly?: boolean // while the code is checked
  autoFocus?: boolean
  id?: string
  describedBy?: string
}) {
  // a whole code that comes in one piece, pasted or from a phone's keyboard, takes the place of what is there
  const replace = (e: React.SyntheticEvent, text: string) => {
    const v = text.replace(/\D/g, '')
    if (v.length !== 6) return
    e.preventDefault() // at the caret it would mix with the code before it
    e.stopPropagation()
    if (readOnly) return
    onChange(v)
    if (value.length === 6) onComplete?.(v) // the library reports only a code that becomes whole
  }
  const by = React.useRef('') // mouse, touch or pen; nothing for a press on the label, or a screen reader's
  // typing goes on behind the last digit, and starts a whole code over
  const goOn = (field: HTMLInputElement) => field.setSelectionRange(value.length % 6, value.length)
  // the real digits lie squeezed together under the first box, so the browser takes every press for one behind the last
  const toBox = ({ currentTarget: field, clientX }: React.MouseEvent<HTMLInputElement>) => {
    const { left, width } = field.getBoundingClientRect()
    if (Math.abs(left + width / 2 - clientX) < 2) return goOn(field) // voice control presses the very middle, and means the whole field
    const [, ...later] = field.closest('[data-input-otp-container]')!.querySelectorAll('[data-box]')
    const i = Math.min(later.filter((box) => box.getBoundingClientRect().left <= clientX).length, value.length)
    field.setSelectionRange(i, Math.min(i + 1, value.length))
  }
  return (
    <OTPInput
      ref={ref}
      id={id}
      maxLength={6}
      value={value}
      onFocus={(e) => goOn(e.currentTarget)} // the library would have the last digit of a whole code typed over
      onPointerDown={(e) => (by.current = e.pointerType)}
      onPointerCancel={() => (by.current = '')}
      onMouseDown={(e) => {
        if (by.current !== 'mouse' || e.button) return
        e.preventDefault()
        e.currentTarget.focus()
        toBox(e)
      }}
      // a finger's press counts once it ends: until then it can become a scroll, or a long press to paste
      onClick={(e) => {
        if (by.current && by.current !== 'mouse') toBox(e)
        by.current = ''
      }}
      onPasteCapture={(e) => replace(e, e.clipboardData.getData('text/plain'))}
      onBeforeInput={(e) => {
        replace(e, e.data)
        if (/\D/.test(e.data)) e.preventDefault() // the library turns a letter down too late: the place is lost
      }}
      onInput={({ currentTarget: field }) => {
        const at = field.selectionStart!
        // a digit taken out of the middle takes those behind it along: in other boxes they would be another code
        if (field.value.length < value.length) field.value = field.value.slice(0, at)
        // typed or filled in over another, a code is done with its last digit
        else if (at === 6 && value.length === 6 && !readOnly && !/\D/.test(field.value)) onComplete?.(field.value)
      }}
      onChange={(v) => !readOnly && onChange(v)}
      onComplete={onComplete}
      pattern={REGEXP_ONLY_DIGITS}
      inputMode="numeric"
      autoComplete="one-time-code"
      autoFocus={autoFocus}
      aria-readonly={readOnly || undefined} // the field itself isn't: a phone would put its keyboard away
      aria-invalid={invalid || undefined}
      aria-describedby={describedBy}
      containerClassName={cn('flex items-center gap-2', readOnly && 'opacity-60')}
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
      data-box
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
