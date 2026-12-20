import * as React from 'react'

export const THEMES = ['system', 'light', 'dark'] as const
export type Theme = (typeof THEMES)[number]

const KEY = 'byp-theme'

function read(): Theme {
  try {
    const v = localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : 'system'
  } catch {
    return 'system' // storage can be blocked in an embedded preview
  }
}

/* Puts the saved choice on <html data-theme>; "system" leaves it to prefers-color-scheme. */
export function applyTheme(theme: Theme = read()) {
  const root = document.documentElement
  if (theme === 'system') delete root.dataset.theme
  else root.dataset.theme = theme
  try {
    if (theme === 'system') localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, theme)
  } catch {
    // the choice still holds for this visit
  }
}

export function useTheme() {
  const [theme, setTheme] = React.useState<Theme>(read)
  React.useEffect(() => applyTheme(theme), [theme])
  return [theme, setTheme] as const
}
