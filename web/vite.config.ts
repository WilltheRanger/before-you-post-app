import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath } from 'node:url'

// base './' so the static build also works from a sub-path (preview artifact, Cloudflare Pages)
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, fileURLToPath(new URL('.', import.meta.url)), 'VITE_')
  return {
    base: './',
    plugins: [react(), tailwindcss()],
    // used only inside a worker, where the dev server finds it too late and reloads the page
    optimizeDeps: { include: ['libheif-js/libheif-wasm/libheif.js'] },
    resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
    define: {
      // The share preview's picture (index.html) wants a full address: set VITE_SITE_URL, with a
      // trailing slash, once the site has its domain. Unset, the picture is linked from beside the page.
      'import.meta.env.VITE_SITE_URL': JSON.stringify(env.VITE_SITE_URL ?? ''),
    },
  }
})
