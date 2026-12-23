import { fileURLToPath } from 'node:url'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

/** The app's components as the page first draws them, before any effect has run. `gone` is a file that can't be had. */
export async function components(t, gone) {
  const vite = await createServer({
    root: fileURLToPath(new URL('..', import.meta.url)),
    configFile: false, // it has the server write into node_modules, where the other tests' servers would be in its way
    resolve: { alias: { '@': fileURLToPath(new URL('../src', import.meta.url)) } },
    plugins: gone && [{ name: 'gone', load: (id) => (id.endsWith(gone) ? Promise.reject(new Error('404')) : null) }],
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    optimizeDeps: { noDiscovery: true, include: [] },
    appType: 'custom',
    logLevel: gone ? 'silent' : 'error',
  })
  t.after(() => vite.close())
  return {
    load: (path) => vite.ssrLoadModule(`/src/${path}`),
    html: (component, props, ...children) => renderToStaticMarkup(createElement(component, props, ...children)),
  }
}

/** The words a screen reader finds on a page: a picture is its name, and nothing that is hidden from it counts. */
export function heard(html) {
  const words = []
  const inside = [] // for each open element: does it silence what it holds?
  for (const [, end, tag, attributes, text] of html.matchAll(/<(\/?)([a-zA-Z0-9]+)([^>]*)>|([^<]+)/g)) {
    const silent = inside.includes(true)
    if (text) {
      if (!silent) words.push(text)
    } else if (end) inside.pop()
    else {
      const picture = /\brole="img"/.test(attributes)
      if (picture && !silent) words.push(`[${/\baria-label="([^"]*)"/.exec(attributes)?.[1] ?? 'no name'}]`)
      if (!/^(img|input|br|hr)$/.test(tag)) inside.push(picture || /\baria-hidden="true"/.test(attributes))
    }
  }
  return words.join(' ')
}
