type Pointer = Pick<PointerEvent, 'type' | 'pointerType' | 'pointerId' | 'isPrimary' | 'clientX' | 'clientY'>

/*
  Who holds the light in "You be the AI" (site/you-be-the-ai.tsx). Told of every pointer event, it answers what the
  light does: it follows, or it is let go and goes back to where it waits. `off` says whether it would be off the street
  there: on the words, or out of the section.

  A mouse holds it while it is over the street. Off it, it lets go, or the light would lie at the edge of the words with
  its ring across them. From the words the mouse moves nothing, so "Show me" can send the light to a clue.

  A finger that has come down may be about to scroll the page, or only hold the phone: it takes the light once it moves
  sideways, or with a tap. The light stays where a finger leaves it, but not off the street. While one drags it, another
  one changes nothing, and can take it next.
*/
const SIDEWAYS = 8 // px

export function grip() {
  let mouse = false // it holds the light
  const down = new Map<number, { kind: string; x: number; y: number; taps: boolean }>() // the fingers on the street
  let drags: number | undefined // the one that holds it
  const gone = (id: number) => {
    down.delete(id)
    if (drags === id) drags = undefined
  }
  return (e: Pointer, off: () => boolean): 'follow' | 'rest' | undefined => {
    const { type, pointerType: kind, pointerId: id, clientX: x, clientY: y } = e
    if (kind === 'mouse') {
      const had = mouse
      mouse = type !== 'pointerleave' && type !== 'pointercancel' && !off()
      return mouse ? 'follow' : had ? 'rest' : undefined
    }
    if (type === 'pointerdown') {
      // the first finger on the screen: any other has gone without a word
      if (e.isPrimary) down.forEach((f, other) => f.kind === kind && gone(other))
      if (!off()) down.set(id, { kind, x, y, taps: true })
      return undefined
    }
    const finger = down.get(id)
    if (!finger) return undefined
    if (type === 'pointermove') {
      if (drags === undefined && Math.abs(x - finger.x) > Math.max(SIDEWAYS, Math.abs(y - finger.y))) {
        drags = id
        down.forEach((f) => (f.taps = false)) // one that has been lying there won't have tapped when it lifts
      }
      return drags === id ? 'follow' : undefined
    }
    const had = drags === id
    gone(id)
    if (had) return off() ? 'rest' : undefined
    // a tap, unless the page has taken the finger over, to scroll
    return type === 'pointerup' && finger.taps && drags === undefined && !off() ? 'follow' : undefined
  }
}

/** How far a point is from a box; 0 when it is on it. */
export const away = (x: number, y: number, [x0, y0, x1, y1]: number[]) =>
  Math.hypot(Math.max(x0 - x, 0, x - x1), Math.max(y0 - y, 0, y - y1))
