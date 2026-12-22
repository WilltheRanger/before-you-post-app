import { Toaster as Sonner } from 'sonner'

// One Toaster at the root (Sonner), styled through tokens.
export function Toaster() {
  return (
    <Sonner
      position="bottom-center"
      // above a phone's button bar, where there is one (globals.css)
      offset={{ bottom: 'var(--toast-bottom, 24px)' }}
      mobileOffset={{ bottom: 'var(--toast-bottom, 16px)' }}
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
