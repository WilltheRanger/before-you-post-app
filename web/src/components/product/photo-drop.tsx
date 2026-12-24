import * as React from 'react'
import { ImagePlus } from 'lucide-react'
import { MAX_MB } from '@/lib/photo'
import { cn } from '@/lib/utils'

const isPhoto = (f: File) => f.type.startsWith('image/') || /\.(heic|heif)$/i.test(f.name)
const PROBLEM = {
  type: 'That isn’t a photo. Try a JPEG, HEIC or PNG.',
  size: `That photo is over ${MAX_MB} MB.`,
} as const

/*
  The desktop start screen's one way in, besides the samples (phones keep "Take a photo"). Drop a
  photo on it, or anywhere on the page, or click it to choose one: it is both the drop area and the
  file picker's button, so there is no second "Choose" button beside it (owner, Dec 20: the big
  zone, "Take a photo" and "Choose from your photos" all did the same job). It is a label round a
  native file input, so Tab reaches it, Enter or Space opens the picker, and the focus ring shows on
  the whole card. A modest white card, never a grey slab, with a field's outline: its lower right
  corner lies past the band, on a page almost as white. While a file is dragged over the page it lights
  up in the brand blue. Anything that isn't a photo, or is too big, gets one line saying so. Modelled on
  21st.dev's File Dropzone (joyco), without an animation library. Choosing a file sends nothing: the
  next step says what will be sent and asks.
*/
export function PhotoDrop({ onPhoto, className }: { onPhoto: (file: File) => void; className?: string }) {
  const [over, setOver] = React.useState(false)
  const [problem, setProblem] = React.useState<keyof typeof PROBLEM | null>(null)
  const hintId = React.useId()

  const take = (files: FileList | null | undefined) => {
    const f = files?.[0]
    if (!f) return
    if (!isPhoto(f)) return setProblem('type')
    if (f.size > MAX_MB * 1024 * 1024) return setProblem('size')
    setProblem(null)
    onPhoto(f)
  }
  const takeRef = React.useRef(take)
  takeRef.current = take

  // The whole page takes a dropped photo, so a near miss never opens the file in the tab instead.
  React.useEffect(() => {
    let depth = 0
    const files = (e: DragEvent) => !!e.dataTransfer && Array.from(e.dataTransfer.types).includes('Files')
    const enter = (e: DragEvent) => {
      if (!files(e)) return
      depth += 1
      setOver(true)
    }
    const leave = (e: DragEvent) => {
      if (!files(e)) return
      depth = Math.max(0, depth - 1)
      if (depth === 0) setOver(false)
    }
    const dragOver = (e: DragEvent) => {
      if (!files(e)) return
      e.preventDefault()
      if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy'
    }
    const drop = (e: DragEvent) => {
      if (!files(e)) return
      e.preventDefault()
      depth = 0
      setOver(false)
      takeRef.current(e.dataTransfer?.files)
    }
    window.addEventListener('dragenter', enter)
    window.addEventListener('dragleave', leave)
    window.addEventListener('dragover', dragOver)
    window.addEventListener('drop', drop)
    return () => {
      window.removeEventListener('dragenter', enter)
      window.removeEventListener('dragleave', leave)
      window.removeEventListener('dragover', dragOver)
      window.removeEventListener('drop', drop)
    }
  }, [])

  return (
    <label
      data-over={over || undefined}
      // a label lets a click go by when the hand slips (Chrome once a word is marked, Firefox from 3 px on), so pass it on here
      onClick={(e) => {
        const field = e.currentTarget.control
        if (e.target === field) return
        e.preventDefault()
        field?.click()
      }}
      className={cn(
        'group flex w-full cursor-pointer select-none flex-col items-center gap-3 rounded-2xl bg-[var(--drop)] px-8 py-11 text-center',
        // at night the card and the band behind it are two dark blues, so it takes a lighter one
        '[--drop:var(--card-surface)] [[data-theme=dark]_&]:[--drop:var(--slot)]',
        'shadow-[inset_0_0_0_1px_var(--edge),var(--shadow-card)] transition-[background-color,box-shadow] duration-[var(--dur-press)] ease-[var(--ease)]',
        'hover:shadow-[inset_0_0_0_1px_var(--ink-2),var(--shadow-float)]',
        // inside the card: a blue ring round it would be lost on the blue band
        'has-[:focus-visible]:shadow-[inset_0_0_0_3px_var(--brand-ink),var(--shadow-card)]',
        'data-[over]:bg-[color-mix(in_oklab,var(--brand)_6%,var(--drop))] data-[over]:shadow-[inset_0_0_0_2px_var(--brand-ink),var(--shadow-float)]',
        className,
      )}
    >
      <input
        type="file"
        accept="image/*,.heic,.heif"
        aria-describedby={hintId}
        className="sr-only"
        onChange={(e) => {
          take(e.target.files)
          e.target.value = ''
        }}
      />
      <ImagePlus
        className="size-7 text-ink-3 transition-[translate,color] duration-[var(--dur-menu)] ease-[var(--ease)] group-data-[over]:-translate-y-1 group-data-[over]:text-brand-ink motion-reduce:transition-none"
        strokeWidth={1.5}
        aria-hidden
      />
      <p className="text-lead text-ink-1">
        Drop a photo here or{' '}
        <span className="text-brand-ink underline decoration-[color-mix(in_oklab,var(--brand-ink),transparent_60%)] underline-offset-4 group-hover:decoration-current">choose one</span>
      </p>
      <p id={hintId} aria-live="polite" className={cn('-mt-1 text-small', problem ? 'font-medium text-ink-1' : 'text-ink-3 [[data-theme=dark]_&]:text-ink-2')}>
        {problem ? PROBLEM[problem] : 'JPEG, HEIC or PNG'}
      </p>
      <p className="-mt-1 text-small text-ink-2">Your photo stays on this device until you agree</p>
    </label>
  )
}
