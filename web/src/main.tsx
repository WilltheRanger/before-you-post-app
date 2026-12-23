import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import { ignoreHaste } from './lib/haste'
import { refuseFiles } from './lib/stray-drop'
import { applyTheme } from './lib/theme'
import './styles/globals.css'

applyTheme()
ignoreHaste()
for (const type of ['dragover', 'drop'] as const) addEventListener(type, refuseFiles)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
