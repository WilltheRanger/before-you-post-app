/*
  A new page or step takes away what the keyboard was on. It goes on from the new heading, which a screen reader
  reads out. Somebody who is on something that is still there, a field or a menu, stays on it.
*/
export function toHeading() {
  if (document.activeElement && document.activeElement !== document.body) return
  const heading = document.querySelector<HTMLElement>('main h1')
  if (!heading) return
  heading.tabIndex = -1
  heading.style.outline = 'none' // there is nothing to press here
  heading.focus({ preventScroll: true })
}
