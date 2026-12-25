/*
  Behind a menu, a sheet or a question the page is locked, and the lock (react-remove-scroll 2.7.2, its issue 174)
  cancels every movement of a finger that has nothing to scroll. An iPhone counts the roll of a tap by half a pixel as
  one, and a tap with a cancelled movement is no click: the button does nothing. So the lock hears of a finger only
  once it has gone further than a tap does. Other browsers keep such small movements to themselves.
*/
const ROLL = 10 // px

/** Safari and every other browser on an iPhone or iPad. */
export const isIPhone = () => CSS.supports('-webkit-touch-callout', 'none')

export function keepTaps(page: EventTarget = window) {
  let from: { x: number; y: number } | undefined
  const hear = (type: string, on: (e: TouchEvent) => void) => page.addEventListener(type, on as EventListener, { capture: true, passive: true })
  hear('touchstart', ({ touches: [touch, second] }) => {
    from = second ? undefined : { x: touch.clientX, y: touch.clientY }
  })
  hear('touchmove', (e) => {
    const { clientX, clientY } = e.touches[0]
    if (from && Math.hypot(clientX - from.x, clientY - from.y) > ROLL) from = undefined
    if (from && document.body.hasAttribute('data-scroll-locked')) e.stopPropagation()
  })
}
