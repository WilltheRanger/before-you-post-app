import * as React from 'react'
import { useReducedMotion } from '@/lib/use-media'
import { cn } from '@/lib/utils'

/*
  An answer set as large as the scene: "Your town" in the night sky, "Far off" on its wall. When the
  text changes, the old letters sink at once and the new ones rise one after another; words the two
  answers start with stay where they are, so from "Your town" to "Your block" only the end changes. An
  empty text just lets it sink. A picture of the answer, so it is hidden from screen readers: whoever
  draws it says the answer in words too. `hang` pulls the first letter's side space back to the margin.
*/
type Word = { id: number; text: string; hang?: string; className?: string; kept: number }

/** How many letters two answers share at the start, in whole words. */
function shared(a: string, b: string) {
  let n = 0
  while (n < a.length && a[n] === b[n]) n++
  return n ? a.lastIndexOf(' ', n - 1) + 1 : 0
}

export function BigWord({ text, hang, right = false, className }: { text: string; hang?: string; right?: boolean; className?: string }) {
  const reduced = useReducedMotion()
  const [words, setWords] = React.useState<Word[]>([{ id: 0, text, hang, className, kept: 0 }])
  React.useEffect(() => {
    setWords((w) => {
      const last = w[w.length - 1]
      if (last.text === text) return w
      return [last, { id: last.id + 1, text, hang, className, kept: last.className === className ? shared(last.text, text) : 0 }]
    })
  }, [text, hang, className])
  return (
    // a browser that translates the page would take each letter for a word
    <div aria-hidden translate="no" className="relative">
      {words.map((w, k) => {
        const next = words[k + 1]
        return (
          <div
            key={w.id}
            className={cn('big-word absolute top-0 whitespace-nowrap font-semibold leading-[0.9] tracking-[-0.055em] text-white', right ? 'right-0' : 'left-0', w.className)}
            data-out={next ? '' : undefined}
          >
            {[...w.text].map((ch, i) => (
              <span
                key={i}
                className="inline-block whitespace-pre"
                style={{
                  // under reduced motion the letters change together: the 1ms reset in globals.css leaves their delays
                  '--i': reduced ? 0 : i - w.kept,
                  marginLeft: i ? undefined : w.hang,
                  animation: i < w.kept && !next ? 'none' : undefined,
                  visibility: next && i < next.kept ? 'hidden' : undefined,
                } as React.CSSProperties}
              >
                {ch}
              </span>
            ))}
          </div>
        )
      })}
    </div>
  )
}
