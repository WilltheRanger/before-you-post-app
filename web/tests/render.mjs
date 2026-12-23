import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

/** The app's components as the page first draws them, before any effect has run. */
export async function components(t) {
  const vite = await createServer({
    root: new URL('..', import.meta.url).pathname.replace(/^\/(\w:)/, '$1'),
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    optimizeDeps: { noDiscovery: true, include: [] },
    appType: 'custom',
    logLevel: 'error',
  })
  t.after(() => vite.close())
  return {
    load: (path) => vite.ssrLoadModule(`/src/${path}`),
    html: (component, props, ...children) => renderToStaticMarkup(createElement(component, props, ...children)),
  }
}
