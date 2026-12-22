import * as React from 'react'
import { cn } from '@/lib/utils'

/*
  An answer set as large as the scene: "Hot" in the night sky, "Far off" on its wall. When the text
  changes, the new word's letters rise one after another and the old word sinks; an empty text just
  lets it sink. A picture of the answer, so it is hidden from screen readers: whoever draws it says
  the answer in words too. `hang` pulls the first letter's side space back to the margin.
*/
export function BigWord({ text, hang, right = false, className }: { text: string; hang?: string; right?: boolean; className?: string }) {
  const [words, setWords] = React.useState([{ id: 0, text, hang, className }])
  React.useEffect(() => {
    setWords((w) => {
      const last = w[w.length - 1]
      return last.text === text ? w : [last, { id: last.id + 1, text, hang, className }]
    })
  }, [text, hang, className])
  const last = words[words.length - 1].id
  return (
    <div aria-hidden className="relative">
      {words.map((w) => (
        <div
          key={w.id}
          className={cn('big-word absolute top-0 whitespace-nowrap font-semibold leading-[0.9] tracking-[-0.055em] text-white', right ? 'right-0' : 'left-0', w.className)}
          data-out={w.id === last ? undefined : ''}
        >
          {[...w.text].map((ch, i) => (
            <span key={i} className="inline-block whitespace-pre" style={{ animationDelay: `${i * 42}ms`, marginLeft: i ? undefined : w.hang }}>
              {ch}
            </span>
          ))}
        </div>
      ))}
    </div>
  )
}
