import { useEffect, type RefObject } from 'react'

/** What moves by itself in an element stands still while nobody can see it: `--run` is `running` or `paused` there, for its animations. */
export function useRunInSight(ref: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const el = ref.current
    if (!el) return
    // it can have come and gone since it was last heard of: the last word counts
    const io = new IntersectionObserver((news) => el.style.setProperty('--run', news[news.length - 1].isIntersecting ? 'running' : 'paused'))
    io.observe(el)
    return () => io.disconnect()
  }, [ref])
}
