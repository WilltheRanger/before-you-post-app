import { Toaster as Sonner } from 'sonner'

export { toast } from 'sonner'

// One Toaster at the root (Sonner), styled through tokens.
export function Toaster() {
  return (
    <Sonner
      // on the photo, or beside the start's column: never over the words and buttons it is about
      position="bottom-left"
      // above the label in the photo's corner, and above a phone's button bar (lib/toast.ts)
      offset={{ bottom: 'var(--above-label, var(--toast-bottom, 52px))' }}
      mobileOffset={{ bottom: 'var(--toast-bottom, 16px)' }}
      toastOptions={{
        className: 'text-balance min-[601px]:!w-max min-[601px]:!max-w-[280px]',
        style: {
          background: 'var(--ink-1)',
          color: 'var(--page)',
          border: 'none',
          borderRadius: '12px',
          fontFamily: 'var(--font-sans)',
          fontSize: '16px',
        },
      }}
    />
  )
}
