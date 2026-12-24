/*
  A mouse and a finger for the page, in the Chrome of this computer: its own input path, so scrolling, hover and
  touch behave as they do for a person. No packages. Chrome has no window here, reaches nothing but the site,
  can't download, and its profile is deleted afterwards.
*/
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

export const wait = (ms) => new Promise((done) => setTimeout(done, ms))

const CHROME = [
  process.env.CHROME,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
]

/** The site from these files, or the one at SITE, until the tests are over. */
export async function serve() {
  if (process.env.SITE) return { url: process.env.SITE, close: () => {} }
  // files of its own, so that it doesn't get in the way of an `npm run dev`
  const cacheDir = mkdtempSync(join(tmpdir(), 'hands-site-'))
  const vite = await createServer({ root: fileURLToPath(new URL('../..', import.meta.url)), cacheDir, logLevel: 'error', server: { host: '127.0.0.1', port: 0, hmr: false, watch: null } })
  await vite.listen()
  const close = async () => {
    await vite.close()
    rmSync(cacheDir, { recursive: true, force: true })
  }
  return { url: `http://127.0.0.1:${vite.httpServer.address().port}/`, close }
}

/** Its landing page on a computer or a phone, in a Chrome of its own until the test is over, and the hand for it. */
export async function open(t, url, { phone = false, width = phone ? 390 : 1440, height = phone ? 844 : 812 } = {}) {
  const chrome = CHROME.find((path) => path && existsSync(path))
  if (!chrome) throw new Error('No Chrome found. Say where it is: CHROME=/path/to/chrome')
  const own = mkdtempSync(join(tmpdir(), 'hands-chrome-'))
  const flags = ['--headless=new', '--remote-debugging-port=0', '--no-first-run', '--no-default-browser-check', `--user-data-dir=${own}`, `--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE ${new URL(url).hostname}`]
  const child = spawn(chrome, [...flags, 'about:blank'], { stdio: 'ignore' })
  const gone = once(child, 'exit')
  let quit = () => child.kill()
  t.after(async () => {
    quit()
    await gone
    rmSync(own, { recursive: true, force: true, maxRetries: 9, retryDelay: 100 })
  })
  const said = join(own, 'DevToolsActivePort')
  for (let i = 0; i < 100 && !existsSync(said); i++) await wait(100)
  await wait(200)
  const port = readFileSync(said, 'utf8').split('\n')[0].trim()
  const tab = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: 'PUT' })).json()
  const socket = new WebSocket(tab.webSocketDebuggerUrl)
  await new Promise((done, no) => Object.assign(socket, { onopen: done, onerror: no }))
  const asked = new Map()
  let id = 0
  let loaded
  socket.onmessage = ({ data }) => {
    const { id, method, result, error } = JSON.parse(data)
    if (method === 'Page.loadEventFired') loaded?.()
    if (!id) return
    const { done, no } = asked.get(id)
    asked.delete(id)
    if (error) no(new Error(error.message))
    else done(result)
  }
  const send = (method, params = {}) =>
    new Promise((done, no) => {
      asked.set(++id, { done, no })
      socket.send(JSON.stringify({ id, method, params }))
    })
  quit = () => send('Browser.close')
  const js = async (expression) => {
    const { result, exceptionDetails: e } = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })
    if (e) throw new Error(e.exception?.description ?? e.text)
    return result.value
  }
  await send('Browser.setDownloadBehavior', { behavior: 'deny' })
  await send('Page.enable')
  await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: phone ? 2 : 1, mobile: phone })
  if (phone) await send('Emulation.setTouchEmulationEnabled', { enabled: true })
  const there = new Promise((done) => (loaded = done))
  await send('Page.navigate', { url })
  await Promise.race([there, wait(20000)])
  await wait(900)

  const at = { x: 0, y: 0 }
  const mouseEvent = (type, more) => send('Input.dispatchMouseEvent', { type, x: at.x, y: at.y, ...more })
  const touch = (type, ...points) => send('Input.dispatchTouchEvent', { type, touchPoints: points.map(([x, y], id) => ({ x, y, id, radiusX: 11, radiusY: 11 })) })
  const scrolled = async (gesture) => {
    const before = await js('scrollY')
    await gesture()
    await wait(300)
    return Math.round((await js('scrollY')) - before)
  }
  return {
    js,
    /** Puts an element `top` px below the top of the window. */
    show: async (selector, top = 0) => {
      await js(`scrollTo({ top: document.querySelector(${JSON.stringify(selector)}).getBoundingClientRect().top + scrollY - ${top}, behavior: 'instant' })`)
      await wait(300)
    },
    mouse: {
      /** Goes through the points as a hand does, slow at both ends. A point's third number is how long it takes, in ms. */
      glide: async (...points) => {
        for (const [x, y, ms = 300] of points) {
          const from = { ...at }
          for (let t0 = performance.now(), u = 0; u < 1; await wait(8)) {
            u = Math.min(1, (performance.now() - t0) / ms)
            const e = u * u * (3 - 2 * u)
            at.x = from.x + (x - from.x) * e
            at.y = from.y + (y - from.y) * e
            await mouseEvent('mouseMoved')
          }
        }
      },
      wheel: (dy) =>
        scrolled(async () => {
          for (let i = 0; i < 8; i++, await wait(16)) await mouseEvent('mouseWheel', { deltaX: 0, deltaY: dy / 8 })
        }),
    },
    /** What a finger does; each says how far the page scrolled. */
    finger: {
      tap: (x, y) =>
        scrolled(async () => {
          await touch('touchStart', [x, y])
          await wait(60)
          await touch('touchEnd')
        }),
      /** It lies still for `rest` ms first. */
      pull: ([x, y], [dx, dy], { ms = 420, rest = 0 } = {}) =>
        scrolled(async () => {
          await touch('touchStart', [x, y])
          await wait(rest)
          for (let i = 1, n = Math.round(ms / 12); i <= n; i++, await wait(12)) await touch('touchMove', [x + (dx * i) / n, y + (dy * i) / n])
          await touch('touchEnd')
        }),
      /** With a second one, going apart. */
      spread: (x, y) =>
        scrolled(async () => {
          await touch('touchStart', [x, y])
          await touch('touchStart', [x, y], [x + 60, y + 60])
          for (let i = 1; i <= 20; i++, await wait(12)) await touch('touchMove', [x - i * 3, y - i * 2], [x + 60 + i * 3, y + 60 + i * 2])
          await touch('touchEnd')
        }),
    },
  }
}
