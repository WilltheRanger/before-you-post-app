/*
  A phone's keyboard lies over the lower part of the page, and that's where a sheet hangs. So while there is one, the
  sheet stands on it and gets no taller than what can still be seen.

  The drawer (vaul) has this too, but doesn't count how far an iPhone has moved the page by itself: when the keyboard
  came a second time, the boxes for the code were above the screen. And it kept the height it had measured, so a longer
  step lost its last row.
*/
export function standOnKeyboard(sheet: HTMLElement) {
  const seen = window.visualViewport
  if (!seen) return
  const place = () => {
    if (seen.scale > 1.01) return // zoomed in: the page is looked at in parts, and the sheet belongs to it
    // where the page ends as it's laid out, which no keyboard changes
    const end = sheet.offsetTop + sheet.offsetHeight + (parseFloat(sheet.style.bottom) || 0)
    const up = Math.max(0, Math.round(end - seen.offsetTop - seen.height))
    sheet.style.bottom = `${up}px`
    sheet.style.setProperty('--initial-transform', `calc(100% + ${up}px)`) // how far the drawer slides it
    sheet.style.maxHeight = `${Math.min(Math.floor(seen.height), end - 24)}px`
    // what has no room then scrolls, but the field with the caret stays in sight
    const field = sheet.querySelector('input:focus')
    const below = field ? field.getBoundingClientRect().bottom + 12 - sheet.getBoundingClientRect().bottom : 0
    if (below > 0) sheet.lastElementChild!.scrollTop += below
  }
  const first = setTimeout(place) // a phone was turned, and its keyboard is up already
  seen.addEventListener('resize', place)
  seen.addEventListener('scroll', place)
  return () => {
    clearTimeout(first)
    seen.removeEventListener('resize', place)
    seen.removeEventListener('scroll', place)
  }
}
