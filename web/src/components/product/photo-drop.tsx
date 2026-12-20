import * as React from 'react'
import { ImagePlus } from 'lucide-react'
import { cn } from '@/lib/utils'

const MAX_MB = 40
const isPhoto = (f: File) => f.type.startsWith('image/') || /\.(heic|heif)$/i.test(f.name)
const PROBLEM = {
  type: 'That isn’t a photo. Try a JPEG, HEIC or PNG.',
  size: `That photo is over ${MAX_MB} MB.`,
} as const

/*
  The desktop start screen's drop zone (phones keep "Take a photo"). Drop a photo on it, or anywhere
  on the page, or click it to choose one. It is a label round a native file input, so Tab reaches
  it, Enter or Space opens the file picker, and the focus ring shows on the whole zone. While a file
  is dragged over the page the zone lights up in the brand blue. Anything that isn't a photo, or is
  too big, gets one line saying so. Modelled on 21st.dev's File Dropzone (joyco), without an
  animation library. The wireframe has no checker behind it yet, so a photo moves on the way
  "Choose from your photos" does.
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
      className={cn(
        'group grid aspect-[4/5] w-full cursor-pointer place-items-center rounded-xl bg-raised text-center',
        'shadow-[inset_0_0_0_1.5px_var(--hairline-strong)] transition-[background-color,box-shadow] duration-[var(--dur-press)] ease-[var(--ease)]',
        'hover:shadow-[inset_0_0_0_1.5px_var(--ink-3)]',
        'has-[:focus-visible]:shadow-[inset_0_0_0_1.5px_var(--hairline-strong),0_0_0_2px_var(--page),0_0_0_4px_var(--brand)]',
        'data-[over]:bg-[color-mix(in_oklab,var(--brand)_7%,var(--raised))] data-[over]:shadow-[inset_0_0_0_2px_var(--brand)]',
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
      <div className="flex flex-col items-center gap-3 px-8">
        <ImagePlus
          className="size-8 text-ink-3 transition-[translate,color] duration-[var(--dur-menu)] ease-[var(--ease)] group-data-[over]:-translate-y-1 group-data-[over]:text-brand motion-reduce:transition-none"
          strokeWidth={1.5}
          aria-hidden
        />
        <p className="text-lead text-ink-1">Drop a photo here</p>
        <p id={hintId} aria-live="polite" className={cn('text-small', problem ? 'font-medium text-ink-1' : 'text-ink-3')}>
          {problem ? PROBLEM[problem] : 'JPEG, HEIC or PNG, straight from your camera'}
        </p>
      </div>
    </label>
  )
}
