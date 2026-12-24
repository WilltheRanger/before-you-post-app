/*
  Our server, played inside the page: what the site would ask it is answered here, and nothing is sent.
  `server` in the page holds what it does, so a test can change it on the way, and what it was asked.
*/
export const standIn = (options) => `(() => {
  const server = (window.server = Object.assign({
    accounts: true, // can email a code
    known: true, // the address has an account
    code: '123456', // the only right one
    wait: 120, // ms before it answers
    fails: {}, // path: the status it refuses with
    answer: 'passed', // what becomes of a photo: passed, failed, unscored
    pace: 250, // ms between two lines about a photo
    still: undefined, // which of the saved photos still gave the place away
    asked: [],
  }, ${JSON.stringify(options)}))
  if (server.dark) localStorage.setItem('byp-theme', 'dark')
  const ends = () => Math.round(Date.now() / 1000) + 3600
  if (server.email && !sessionStorage.getItem('was-logged-in')) {
    sessionStorage.setItem('was-logged-in', '1')
    localStorage.setItem('byp-session', JSON.stringify({ email: server.email, session: 'made-up', ends: ends() }))
  }

  const nap = (ms) => new Promise((done) => setTimeout(done, ms))
  const say = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
  const CLUES = [
    { kind: 'house_number', box: [0.38, 0.6, 0.5, 0.66] },
    { kind: 'street_sign', box: [0.66, 0.1, 0.97, 0.17] },
    { kind: 'license_plate', box: [0.66, 0.8, 0.86, 0.845] },
  ]
  const AFTER = {
    passed: { band: 'far', passed: true, reasons: [], near_chance: { town: true, street: true } },
    failed: { band: 'block', passed: false, reasons: ['attacker_picked_street'], near_chance: { town: false, street: false } },
    unscored: { band: 'unknown', passed: false, reasons: ['no_location'], near_chance: { town: null, street: null } },
  }
  // Chrome puts a colour profile into the JPEG. The server never does, and the app takes nothing extra from it.
  const bare = (url) => {
    const raw = atob(url.split(',')[1])
    let at = 2
    let kept = raw.slice(0, 2)
    while (raw.charCodeAt(at + 1) !== 0xda) {
      const end = at + 2 + raw.charCodeAt(at + 2) * 256 + raw.charCodeAt(at + 3)
      if (raw.charCodeAt(at + 1) !== 0xe2) kept += raw.slice(at, end)
      at = end
    }
    return 'data:image/jpeg;base64,' + btoa(kept + raw.slice(at))
  }
  const fix = async (form) => {
    const picture = await createImageBitmap(form.get('image'))
    const canvas = Object.assign(document.createElement('canvas'), { width: picture.width, height: picture.height })
    const c = canvas.getContext('2d')
    c.drawImage(picture, 0, 0)
    c.fillStyle = '#d9c7a3'
    for (const { box: [l, t, r, b] } of CLUES) c.fillRect(l * canvas.width, t * canvas.height, (r - l) * canvas.width, (b - t) * canvas.height)
    const swapped = CLUES.map((clue) => ({ ...clue, action: 'swapped' }))
    const failed = server.answer === 'failed'
    const result = {
      type: 'result', request_id: 'made-up', photo: bare(canvas.toDataURL('image/jpeg', 0.9)),
      fixes: failed ? swapped.slice(1) : swapped,
      not_fixed: failed ? [{ ...CLUES[0], reason: 'still_found' }] : [],
      before: server.answer === 'unscored' ? null : { band: 'block' },
      after: { hidden_data: [], checklist_hits: [], tested_against: 'search', clues: [], ...AFTER[server.answer] },
    }
    const lines = [{ type: 'found', clues: CLUES }, ...CLUES.map((clue) => ({ type: 'fixed', ...clue })), { type: 'checking' }, result]
    const body = new ReadableStream({
      async start(to) {
        for (const line of lines) {
          await nap(server.pace)
          to.enqueue(new TextEncoder().encode('data: ' + JSON.stringify(line) + '\\n\\n'))
        }
        to.close()
      },
    })
    return new Response(body, { headers: { 'content-type': 'text/event-stream' } })
  }

  const real = window.fetch
  window.fetch = async (url, init) => {
    const path = new URL(String(url?.url ?? url), location.href).pathname
    if (path !== '/healthz' && !path.startsWith('/v1/')) return real(url, init)
    const body = typeof init?.body === 'string' ? JSON.parse(init.body) : init?.body
    server.asked.push(path)
    await nap(server.wait)
    if (server.fails[path]) return say({}, server.fails[path])
    if (path === '/healthz') return say({ ok: true, providers: 'live', server_fix: true, anywhere: true, turnstile: false, accounts: server.accounts })
    if (path === '/v1/login/code') return say({ sent: true })
    if (path === '/v1/login') return say(body.code === server.code ? { status: server.known ? 'ok' : 'new', session: 'made-up', ends: ends() } : { status: 'wrong' })
    if (path === '/v1/account') return say({ session: 'made-up', ends: ends() })
    if (path === '/v1/account/delete') return say({ deleted: true })
    if (path === '/v1/fix') return fix(body)
    return say({}, 404)
  }

  const inWindow = (e) => { const b = e.getBoundingClientRect(); return { x: b.x, y: b.y, w: b.width, h: b.height, cx: b.x + b.width / 2, cy: b.y + b.height / 2 } }
  const seen = (e) => { const b = e.getBoundingClientRect(), s = getComputedStyle(e); return b.width > 0 && b.height > 0 && s.visibility !== 'hidden' && +s.opacity > 0.01 }
  const name = (e) => (e.getAttribute('aria-label') || e.innerText || '').trim().replace(/\\s+/g, ' ')
  const CONTROL = 'a, button, label, input, summary, [role=button], [role=slider], [role=switch], [role=radio], [role=checkbox], [role=menuitem]'
  window.__at = (what) => {
    let all = []
    try { all = [...document.querySelectorAll(what)] } catch {}
    const e = all.find(seen) ?? [...document.querySelectorAll(CONTROL + ', h1, h2, h3')].filter(seen).find((e) => name(e) === what || name(e).startsWith(what))
    return e ? inWindow(e) : null
  }
  window.__under = (x, y) => { const e = document.elementFromPoint(x, y), c = e?.closest(CONTROL); return c ? name(c) : (e?.tagName ?? '') }
})()`

/** A made-up photo, as base64: a sky, a wall, and words where the clues above are. */
export const drawPhoto = (w, h) => `(() => {
  const canvas = Object.assign(document.createElement('canvas'), { width: ${w}, height: ${h} })
  const c = canvas.getContext('2d')
  c.fillStyle = '#9ec3e6'; c.fillRect(0, 0, ${w}, ${h})
  c.fillStyle = '#b08d6a'; c.fillRect(0, ${h * 0.4}, ${w}, ${h * 0.6})
  c.fillStyle = '#1d2b3a'; c.font = '600 ${Math.round(h * 0.05)}px sans-serif'
  c.fillText('0000', ${w * 0.38}, ${h * 0.655}); c.fillText('Made-up St', ${w * 0.67}, ${h * 0.155}); c.fillText('ABC 000', ${w * 0.66}, ${h * 0.84})
  return canvas.toDataURL('image/jpeg', 0.9).split(',')[1]
})()`

/** Puts made-up photos of several shapes into an account's saved ones. */
export const savePhotos = (n, email) => `(async () => {
  const SHAPES = [[1200, 900], [900, 1200], [1600, 900], [1000, 1000], [800, 1400], [2000, 700]]
  const db = await new Promise((done, no) => {
    const r = indexedDB.open('byp-saved-photos', 1)
    r.onupgradeneeded = () => r.result.createObjectStore('photos')
    r.onsuccess = () => done(r.result)
    r.onerror = () => no(r.error)
  })
  const list = []
  for (let i = 0; i < ${n}; i++) {
    const [width, height] = SHAPES[i % SHAPES.length]
    const canvas = Object.assign(document.createElement('canvas'), { width, height })
    const c = canvas.getContext('2d')
    c.fillStyle = 'hsl(' + ((i * 47) % 360) + ' 55% 60%)'
    c.fillRect(0, 0, width, height)
    c.fillStyle = '#fff'; c.font = '600 400px sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle'
    c.fillText(i + 1, width / 2, height / 2)
    const file = await new Promise((done) => canvas.toBlob(done, 'image/jpeg', 0.85))
    await new Promise((done, no) => {
      const t = db.transaction('photos', 'readwrite')
      t.objectStore('photos').put(file, 'p' + i)
      t.oncomplete = done
      t.onerror = () => no(t.error)
    })
    list.push({ id: 'p' + i, savedAt: Date.now() - i * 3600e3, kind: 'photo', aspect: width + ' / ' + height, after: ['far', 'town', 'block', undefined][i % 4], still: i === window.server?.still || undefined })
  }
  db.close()
  localStorage.setItem('byp-saved', JSON.stringify({ [${JSON.stringify(email)}]: list }))
  dispatchEvent(new StorageEvent('storage', { key: null }))
})()`
