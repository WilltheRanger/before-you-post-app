/*
  A mouse, a finger and a keyboard for the page, in the Chrome of this computer: its own input path, so scrolling,
  hover and touch behave as they do for a person. No packages. Chrome has no window here, reaches nothing but the
  site, can't download, and its profile is deleted afterwards. `npm run hands` (run.mjs) starts the site.
*/
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { drawPhoto, savePhotos, standIn } from './server.mjs'

export const wait = (ms) => new Promise((done) => setTimeout(done, ms))

const CHROME = [
  process.env.CHROME,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
]
const KEYS = { Backspace: 8, Tab: 9, Enter: 13, Escape: 27, ' ': 32, PageUp: 33, PageDown: 34, End: 35, Home: 36, ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40 }
// how a camera saves the place in a file: a list with one entry, which leads to the place's own list. Made up: 10° 30' N, 20° 15' E
const PLACE = Buffer.from(
  'ffe10088' + '457869660000' + '4d4d002a00000008' + '0001' + '88250004000000010000001a' + '00000000' +
    '0004' + '00010002000000024e000000' + '000200050000000300000050' + '000300020000000245000000' + '000400050000000300000068' + '00000000' +
    '0000000a000000010000001e000000010000000000000001' + '00000014000000010000000f000000010000000000000001',
  'hex',
)

/**
 * A page of the site on a computer or a phone, in a Chrome of its own until the test is over.
 * still: reduced motion · contrast: high contrast · server: what the stand-in for our server does (server.mjs) · email: logged in with it ·
 * saved: with this many saved photos.
 */
export async function open(t, address = '#/', { phone = false, width = phone ? 390 : 1440, height = phone ? 844 : 812, dark = false, still = false, contrast = false, server, saved = 0, email = saved ? 'ana@example.com' : '' } = {}) {
  const site = process.env.SITE
  if (!site) throw new Error('No site to try. `npm run hands` starts one, and SITE=http://localhost:5173/ is one that is running')
  const chrome = CHROME.find((path) => path && existsSync(path))
  if (!chrome) throw new Error('No Chrome found. Say where it is: CHROME=/path/to/chrome')
  const own = mkdtempSync(join(process.env.HANDS ?? tmpdir(), 'hands-chrome-'))
  const flags = ['--headless=new', '--remote-debugging-port=0', '--no-first-run', '--no-default-browser-check', '--mute-audio', `--user-data-dir=${own}`, `--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE ${new URL(site).hostname}`]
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
  const errors = []
  let id = 0
  let loaded
  socket.onmessage = ({ data }) => {
    const { id, method, params, result, error } = JSON.parse(data)
    if (method === 'Page.loadEventFired') loaded?.()
    if (method === 'Runtime.exceptionThrown') errors.push(params.exceptionDetails.exception?.description ?? params.exceptionDetails.text)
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
  await send('Runtime.enable')
  const turn = (width, height) => send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: phone ? 2 : 1, mobile: phone })
  await turn(width, height)
  if (phone) await send('Emulation.setTouchEmulationEnabled', { enabled: true })
  if (still || contrast) await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: still ? 'reduce' : '' }, { name: 'forced-colors', value: contrast ? 'active' : '' }] })
  await send('Page.addScriptToEvaluateOnNewDocument', { source: standIn({ ...server, dark, email }) })
  const there = new Promise((done) => (loaded = done))
  await send('Page.navigate', { url: new URL(address, site).href })
  const late = setTimeout(loaded, 20000)
  await there
  clearTimeout(late)
  if (saved) await js(savePhotos(saved, email))

  const until = async (expression, ms = 6000) => {
    for (const end = Date.now() + ms; Date.now() < end; await wait(20)) if (await js(expression)) return
    throw new Error(`After ${ms} ms it still isn't so: ${expression}`)
  }
  await until(`[...document.querySelectorAll('main h1')].some((e) => e.getClientRects().length)`, 20000) // a page's own code can come late
  await wait(900)
  const scrolled = async (gesture) => {
    const before = await js('scrollY')
    await gesture()
    await wait(300)
    return Math.round((await js('scrollY')) - before)
  }

  const at = { x: 0, y: 0 }
  let down = false
  const mouseEvent = (type, more) => send('Input.dispatchMouseEvent', { type, x: at.x, y: at.y, buttons: down ? 1 : 0, ...more })
  const glide = async (...points) => {
    for (const [x, y, ms = 300] of points) {
      const from = { ...at }
      for (let t0 = performance.now(), u = 0; u < 1; await wait(8)) {
        u = Math.min(1, (performance.now() - t0) / ms)
        const e = u * u * (3 - 2 * u)
        at.x = from.x + (x - from.x) * e
        at.y = from.y + (y - from.y) * e
        await mouseEvent('mouseMoved', { button: down ? 'left' : 'none' })
      }
    }
  }
  const press = async () => {
    down = true
    await mouseEvent('mousePressed', { button: 'left', clickCount: 1 })
  }
  const release = async () => {
    down = false
    await mouseEvent('mouseReleased', { button: 'left', clickCount: 1 })
  }

  // steps: [ms from the start, kind, ...points]. Each says when it happened, so a computer that is busy doesn't make the finger slower.
  const touch = async (steps) => {
    const t0 = Date.now()
    const heard = []
    for (const [ms, type, ...points] of steps) {
      await wait(Math.max(0, t0 + ms - Date.now()))
      heard.push(send('Input.dispatchTouchEvent', { type, timestamp: (t0 + ms) / 1000, touchPoints: points.map(([x, y, id], i) => ({ x, y, id: id ?? i, radiusX: 11, radiusY: 11 })) }))
    }
    await Promise.all(heard)
  }

  return {
    js,
    errors,
    until,
    /** Gives the window another size, as when a phone or tablet is turned. */
    turn,
    /** Opens another tab in front of the page, and `front` takes the page back there. */
    behind: async () => {
      await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: 'PUT' })
      await until('document.hidden')
    },
    front: () => send('Page.bringToFront'),
    /** Shows the page as it goes to the printer. */
    paper: () => send('Emulation.setEmulatedMedia', { media: 'print' }),
    /** Stops the animations of a selector's elements, also of those that are still to come. Without one they go on. */
    hold: (selector) => js(`(() => { document.getElementById('hold')?.remove(); ${selector ? `document.head.append(Object.assign(document.createElement('style'), { id: 'hold', textContent: '${selector} { animation-play-state: paused !important }' }))` : ''} })()`),
    /** Puts an element `top` px below the top of the window. */
    show: async (selector, top = 0) => {
      await js(`scrollTo({ top: document.querySelector(${JSON.stringify(selector)}).getBoundingClientRect().top + scrollY - ${top}, behavior: 'instant' })`)
      await wait(300)
    },
    /** Where the first visible element of a selector is in the window, or the button, link, field or heading with these words. */
    at: (what) => js(`__at(${JSON.stringify(what)})`),
    /** The name of what a press there would reach, or the tag of what lies there if it isn't a control. */
    under: (x, y) => js(`__under(${x}, ${y})`),
    /** The value of an expression after every frame the browser painted while something is done. */
    frames: async (expression, gesture) => {
      await js(`(() => {
        window.__seen = []
        let on = true
        window.__stop = () => { on = false; return __seen }
        const painted = new MessageChannel()
        painted.port1.onmessage = () => __seen.push(${expression})
        const next = () => { if (on) painted.port2.postMessage(0), requestAnimationFrame(next) }
        requestAnimationFrame(next)
      })()`)
      await gesture()
      return js('__stop()')
    },
    /** Puts a made-up photo into the page's file field, as if somebody had picked it. place: with a location saved in it. */
    pick: async (w = 1200, h = 1500, { place } = {}) => {
      const file = join(own, 'photo.jpg')
      const photo = Buffer.from(await js(drawPhoto(w, h)), 'base64')
      writeFileSync(file, place ? Buffer.concat([photo.subarray(0, 2), PLACE, photo.subarray(2)]) : photo)
      const { result } = await send('Runtime.evaluate', { expression: `document.querySelector('input[type=file]')` })
      await send('DOM.setFileInputFiles', { files: [file], objectId: result.objectId })
    },
    mouse: {
      /** Goes through the points as a hand does, slow at both ends. A point's third number is how long it takes, in ms. */
      glide,
      press,
      release,
      /** slip: how far the hand slides while the button is down. */
      click: async (x, y, slip = 0) => {
        await glide([x, y, 60])
        await press()
        if (slip) await glide([x + slip, y, 50])
        await release()
        await wait(60)
      },
      drag: async ([x, y], ...points) => {
        await glide([x, y, 120])
        await press()
        await glide(...points)
        await release()
      },
      wheel: (dy) =>
        scrolled(async () => {
          for (let i = 0; i < 8; i++, await wait(16)) await mouseEvent('mouseWheel', { deltaX: 0, deltaY: dy / 8 })
        }),
    },
    /** What a finger does; each says how far the page scrolled. A finger is never quite still nor quite straight, so it starts with a pixel to the side. */
    finger: {
      tap: (x, y, ms = 70) => scrolled(() => touch([[0, 'touchStart', [x, y]], [ms / 2, 'touchMove', [x + 1, y]], [ms, 'touchEnd']])),
      /** It lies still for `rest` ms first. */
      pull: ([x, y], [dx, dy], { ms = 420, rest = 0 } = {}) =>
        scrolled(async () => {
          const n = Math.round(ms / 12)
          const moves = Array.from({ length: n }, (_, i) => [rest + 12 + ((i + 1) * ms) / n, 'touchMove', [x + (dx * (i + 1)) / n, y + (dy * (i + 1)) / n]])
          await touch([[0, 'touchStart', [x, y]], [rest + 6, 'touchMove', [x + 1, y]], ...moves, [rest + ms + 16, 'touchEnd']])
        }),
      /** Several of them, step by step: [ms from the start, 'touchStart' | 'touchMove' | 'touchEnd', ...points], a point as [x, y, which finger]. An end lifts the ones it names, or all of them. */
      play: (...steps) => scrolled(() => touch(steps)),
      /** With a second one, going apart or together again. */
      spread: (x, y, { back = false } = {}) =>
        scrolled(async () => {
          const both = (i) => [[x - i * 3, y - i * 2], [x + 60 + i * 3, y + 60 + i * 2]]
          const way = Array.from({ length: 20 }, (_, i) => both(back ? 19 - i : i))
          await touch([[0, 'touchStart', way[0][0]], [20, 'touchStart', ...way[0]], ...way.map((two, i) => [40 + i * 12, 'touchMove', ...two]), [290, 'touchEnd']])
        }),
    },
    keys: {
      press: async (key, { shift = false } = {}) => {
        const e = { key, code: key === ' ' ? 'Space' : key, windowsVirtualKeyCode: KEYS[key], modifiers: shift ? 8 : 0 }
        const text = { Enter: '\r', ' ': ' ' }[key]
        await send('Input.dispatchKeyEvent', { type: text ? 'keyDown' : 'rawKeyDown', text, ...e })
        await send('Input.dispatchKeyEvent', { type: 'keyUp', ...e })
        await wait(50)
      },
      type: async (text) => {
        for (const key of text) {
          await send('Input.dispatchKeyEvent', { type: 'keyDown', key, text: key })
          await send('Input.dispatchKeyEvent', { type: 'keyUp', key })
          await wait(30)
        }
      },
    },
  }
}
