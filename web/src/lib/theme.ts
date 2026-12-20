import * as React from 'react'

/* The page opens light, whatever the device says. Dark is a choice in the footer (no "System" option). */
export const THEMES = ['light', 'dark'] as const
export type Theme = (typeof THEMES)[number]

const KEY = 'byp-theme'

function read(): Theme {
  try {
    const v = localStorage.getItem(KEY)
    return v === 'dark' ? 'dark' : 'light' // an old "system" choice opens light
  } catch {
    return 'light' // storage can be blocked in an embedded preview
  }
}

/* Puts the choice on <html data-theme>; light is the default and needs no attribute. */
export function applyTheme(theme: Theme = read()) {
  const root = document.documentElement
  if (theme === 'light') delete root.dataset.theme
  else root.dataset.theme = theme
  try {
    if (theme === 'light') localStorage.removeItem(KEY)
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
