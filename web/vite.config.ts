import { defineConfig, loadEnv, type ViteDevServer, type PreviewServer } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath } from 'node:url'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'

const isolation = {
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cross-Origin-Embedder-Policy': 'require-corp',
  'Referrer-Policy': 'no-referrer',
}

// Vite's normal response headers skip conditional 304 responses. WebKit
// checks the worker policy on revalidation, including a second photo.
function isolate(server: ViteDevServer | PreviewServer) {
  server.middlewares.use((_request, response, next) => {
    for (const [name, value] of Object.entries(isolation)) response.setHeader(name, value)
    next()
  })
}

// base './' so the static build also works from a sub-path (preview artifact, Cloudflare Pages)
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, fileURLToPath(new URL('.', import.meta.url)), 'VITE_')
  const town = readFileSync(new URL('./public/town.onnx', import.meta.url))
  return {
    base: './',
    plugins: [
      react(),
      tailwindcss(),
      { name: 'isolated-workers', configureServer: isolate, configurePreviewServer: isolate },
    ],
    resolve: {
      alias: [
        { find: '@', replacement: fileURLToPath(new URL('./src', import.meta.url)) },
        // One WASM runtime shared by the OCR, segmentation and inpainting graphs.
        {
          find: /^onnxruntime-web$/,
          replacement: fileURLToPath(new URL('./src/worker/runtime.ts', import.meta.url)),
        },
      ],
    },
    worker: { format: 'es' },
    // The worker first loads after selection. Prepare its imports at startup
    // so Vite doesn't discover them mid-edit and reload the very first photo.
    optimizeDeps: {
      include: ['@paddleocr/paddleocr-js', '@techstark/opencv-js', 'onnxruntime-web/wasm', 'zxing-wasm', 'exifr'],
    },
    define: {
      'import.meta.env.TOWN_SHA256': JSON.stringify(createHash('sha256').update(town).digest('base64')),
      // The share preview's picture (index.html) wants a full address: set VITE_SITE_URL, with a
      // trailing slash, once the site has its domain. Unset, the picture is linked from beside the page.
      'import.meta.env.VITE_SITE_URL': JSON.stringify(env.VITE_SITE_URL ?? ''),
    },
  }
})
