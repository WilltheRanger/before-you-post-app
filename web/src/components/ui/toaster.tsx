import { Toaster as Sonner } from 'sonner'

// One Toaster at the root (Sonner), styled through tokens.
export function Toaster() {
  return (
    <Sonner
      position="bottom-center"
      toastOptions={{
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
