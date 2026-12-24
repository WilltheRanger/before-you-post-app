import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import { ignoreHaste } from './lib/haste'
import { refuseFiles } from './lib/stray-drop'
import { keepTaps } from './lib/tap'
import { applyTheme } from './lib/theme'
import './styles/globals.css'

applyTheme()
ignoreHaste()
if (CSS.supports('-webkit-touch-callout', 'none')) keepTaps() // iPhones and iPads
for (const type of ['dragover', 'drop'] as const) addEventListener(type, refuseFiles)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
