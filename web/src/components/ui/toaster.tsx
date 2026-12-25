import { Toaster as Sonner } from 'sonner'
import { clearFoot } from '@/lib/toast'

export { toast } from 'sonner'

/* A message's words. Once they're drawn it has its height, so that's when it looks for its place. */
export const said = (words: string) => <span ref={clearFoot}>{words}</span>

// One Toaster at the root (Sonner), styled through tokens.
export function Toaster() {
  return (
    <div
      // a finger that goes on to scroll the page is taken from the message, and Sonner would wait for it to lift. How far
      // it had slipped to the side by then is no wipe
      onPointerCancel={(e) => {
        const message = (e.target as Element).closest<HTMLElement>('[data-sonner-toast]')
        message?.style.setProperty('--swipe-amount-x', '0px')
        e.target.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }))
      }}
      // a tap moves a mouse too, and Sonner would keep the message as long as that rests on it
      onTouchEnd={(e) => e.cancelable && e.preventDefault()}
    >
      <Sonner
        // on the photo, or beside the start's column: never over the words and buttons it is about
        position="bottom-left"
        // above the label in the photo's corner, and above a phone's button bar (lib/toast.ts)
        offset={{ bottom: 'var(--above-label, var(--toast-bottom, 52px))' }}
        mobileOffset={{ bottom: 'var(--above-label, var(--toast-bottom, 16px))' }}
        // over an open saved photo (50), under a sheet or a question (60)
        style={{ zIndex: 55, transition: 'bottom var(--dur-menu) var(--ease)' }}
        swipeDirections={['left', 'right']} // up and down, the finger scrolls the page
        toastOptions={{
          // in a wide window each is as wide as its words, so the one behind would stick out as an empty slab
          className:
            '!touch-pan-y text-balance focus-visible:![outline:2px_solid_var(--focus)] focus-visible:!outline-offset-2 min-[601px]:!w-max min-[601px]:!max-w-[280px] min-[601px]:data-[front=false]:data-[expanded=false]:!opacity-0',
          style: {
            background: 'var(--ink-1)',
            color: 'var(--page)',
            border: 'none',
            borderRadius: '12px',
            fontFamily: 'var(--font-sans)',
            fontSize: '16px',
          },
        }}
      />
    </div>
  )
}
