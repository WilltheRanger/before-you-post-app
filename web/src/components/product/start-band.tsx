import * as React from 'react'

/*
  The start's band, the owner's grain pick (Dec 20): navy to the brand blue at 160 degrees with
  film grain, from the top of the page down to an edge that rises 6 degrees across the page, like
  the landing's bands. The edge crosses the middle of the page 24 px under the drop card, so it
  passes behind the card's lower right corner and stays clear of "Or try a sample" at any width.
  It is placed from the card, so the top is measured: the band starts at the top of the page
  whatever sits above the card.
*/
export function StartBand({ gap = 24 }: { gap?: number }) {
  const ref = React.useRef<HTMLDivElement>(null)
  React.useLayoutEffect(() => {
    const band = ref.current
    const anchor = band?.parentElement
    const column = anchor?.parentElement
    if (!band || !anchor || !column) return
    const place = () => {
      band.style.top = `${-Math.round(anchor.getBoundingClientRect().top + window.scrollY)}px`
    }
    place()
    const ro = new ResizeObserver(place)
    ro.observe(column)
    window.addEventListener('resize', place)
    return () => {
      ro.disconnect()
      window.removeEventListener('resize', place)
    }
  }, [])
  return (
    <div
      ref={ref}
      aria-hidden
      className="grain pointer-events-none absolute left-[calc(50%-50vw)] -z-10 w-screen [--grain:0.3]"
      // gap: how far under the card the edge crosses the middle of the page (less than 0 runs it behind the card)
      style={{
        bottom: `calc(${-gap}px - 5.255vw)`,
        backgroundImage: 'var(--start-gradient)',
        clipPath: 'polygon(0 0, 100% 0, 100% calc(100% - 10.51vw), 0 100%)',
      }}
    />
  )
}
