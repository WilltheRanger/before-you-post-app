import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import { ignoreHaste } from './lib/haste'
import { applyTheme } from './lib/theme'
import './styles/globals.css'

applyTheme()
ignoreHaste()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
