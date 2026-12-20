import { clsx, type ClassValue } from 'clsx'
import { extendTailwindMerge } from 'tailwind-merge'

// Our type scale has named sizes (globals.css @theme). Without this, tailwind-merge reads
// `text-lead` as a color and drops a real color class like `text-brand` next to it.
const twMerge = extendTailwindMerge({
  extend: {
    theme: { text: ['small', 'body', 'lead', 'section', 'display'] },
  },
})

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}
