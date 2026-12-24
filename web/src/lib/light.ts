type Pointer = Pick<PointerEvent, 'type' | 'pointerType' | 'pointerId' | 'clientX' | 'clientY'>

/*
  Who holds the light in "You be the AI" (site/you-be-the-ai.tsx). Told of every pointer event, it answers what the
  light does: it follows, or it is let go and goes back to where it waits. `off` says whether it would be off the street
  there: on the words, or out of the section.

  A mouse holds it while it is over the street. Off it, it lets go, or the light would lie at the edge of the words with
  its ring across them. From the words the mouse moves nothing, so "Show me" can send the light to a clue.

  A finger that has just come down may be about to scroll the page: it takes the light once it moves sideways or lifts.
  The light stays where a finger leaves it, but not off the street. Another finger there changes nothing.
*/
export function grip() {
  let mouse = false // it holds the light
  let finger: { id: number; x: number; y: number; drags: boolean } | undefined // the last one that came down on the street
  return (e: Pointer, off: () => boolean): 'follow' | 'rest' | undefined => {
    if (e.pointerType === 'mouse') {
      const had = mouse
      mouse = e.type !== 'pointerleave' && e.type !== 'pointercancel' && !off()
      return mouse ? 'follow' : had ? 'rest' : undefined
    }
    if (e.type === 'pointerdown') {
      if (!off()) finger = { id: e.pointerId, x: e.clientX, y: e.clientY, drags: false }
      return undefined
    }
    if (e.pointerId !== finger?.id) return undefined
    if (e.type === 'pointermove') {
      finger.drags ||= Math.abs(e.clientX - finger.x) > Math.abs(e.clientY - finger.y)
      return finger.drags ? 'follow' : undefined
    }
    const { drags } = finger
    finger = undefined
    if (drags) return off() ? 'rest' : undefined
    // a tap, unless the page has taken the finger over, to scroll
    return e.type === 'pointerup' && !off() ? 'follow' : undefined
  }
}

/** How far a point is from a box; 0 when it is on it. */
export const away = (x: number, y: number, [x0, y0, x1, y1]: number[]) =>
  Math.hypot(Math.max(x0 - x, 0, x - x1), Math.max(y0 - y, 0, y - y1))
