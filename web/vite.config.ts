import { defineConfig, loadEnv, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath } from 'node:url'
import { contentPolicy } from './content-policy.ts'

// Only for a build that is connected to a server: without one the app plays its samples and sends nothing.
const lockPage = (api = ''): Plugin => ({
  name: 'lock-page',
  apply: 'build',
  transformIndexHtml: {
    order: 'pre', // the page as it was written: a script that the build puts in stays locked out
    handler: (html) =>
      api
        ? [
            {
              tag: 'meta',
              attrs: { 'http-equiv': 'Content-Security-Policy', content: contentPolicy(api, html) },
              injectTo: 'head-prepend',
            },
          ]
        : [],
  },
})

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, fileURLToPath(new URL('.', import.meta.url)), 'VITE_')
  const site = (env.VITE_SITE_URL ?? '').replace(/([^/])$/, '$1/') // the last slash is added if it is left off
  return {
    // The static host sends the page for every address, so a deeper one like /check/ needs full paths to the files.
    // Without the site's address the build works from wherever it is put (a preview, a sub-path).
    base: site ? new URL(site).pathname : './',
    plugins: [react(), tailwindcss(), lockPage(env.VITE_API_BASE_URL)],
    // used only inside a worker, where the dev server finds it too late and reloads the page
    optimizeDeps: { include: ['libheif-js/libheif-wasm/libheif.js'] },
    resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
    define: {
      // The share preview's picture (index.html) wants a full address: set VITE_SITE_URL once the site
      // has its domain. Unset, the picture is linked from beside the page.
      'import.meta.env.VITE_SITE_URL': JSON.stringify(site),
    },
  }
})
