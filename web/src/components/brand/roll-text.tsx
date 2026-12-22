import { useReducedMotion } from '@/lib/use-media'

/*
  Letter roll, after Signal's ciphertext-to-text reveal: when the text changes,
  the new letters rise in one after another (18 ms apart). Static under reduced motion.
*/
export function RollText({ text, stagger = 18 }: { text: string; stagger?: number }) {
  const reduced = useReducedMotion()
  if (reduced) return <span>{text}</span>
  return (
    <span key={text}>
      <span className="sr-only">{text}</span>
      {[...text].map((ch, i) => (
        <span aria-hidden key={i} className="roll-char" style={{ animationDelay: `${i * stagger}ms` }}>
          {ch}
        </span>
      ))}
    </span>
  )
}
