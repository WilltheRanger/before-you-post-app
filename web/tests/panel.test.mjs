import assert from 'node:assert/strict'
import test from 'node:test'
import { createElement } from 'react'
import { components, heard } from './render.mjs'

globalThis.matchMedia ??= () => ({ matches: false, addEventListener() {}, removeEventListener() {} })

/** What the buttons on a page say. */
const buttons = (page) => [...page.matchAll(/<button[^>]*>(.*?)<\/button>/g)].map(([, inside]) => inside.replace(/<[^>]+>/g, ''))

test('a photo that broke can be tried again, unless no photo gets a check before tomorrow', async (t) => {
  const { load, html } = await components(t)
  const { Panel } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { getSample } = await load('lib/samples.ts')
  const { refused } = await load('lib/api.ts')
  const after = (status) => {
    const { message, over } = refused(new Response('', { status }))
    const own = { scored: true, clues: [], shares: false, why: message, over: over ? message : undefined }
    const page = html(Panel, { ctx: staticCtx({ sample: getSample('porch'), step: 'unknown', own }) })
    assert.ok(page.includes(message))
    return buttons(page)
  }
  assert.deepEqual(after(500), ['Try again', 'Choose another photo'])
  // the day's limits are for everybody together, so another photo would end here too
  assert.deepEqual(after(503), ['Back to the start'])
})

test('an answer whose stronger level met the day’s limit says so, and leads back to the start', async (t) => {
  const { load, html } = await components(t)
  const { Panel } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { getSample } = await load('lib/samples.ts')
  const { PART_OF_VIEW, refused } = await load('lib/api.ts')
  const porch = getSample('porch')
  const view = { ...porch, clues: [porch.clues[0], { ...porch.clues[3], fix: PART_OF_VIEW }] }
  const { message } = refused(new Response('', { status: 503 }))
  /** The lead, and the buttons that lead on. */
  const ending = (step, sample, over) => {
    const own = { scored: true, clues: [], shares: false, accounts: false, over }
    const page = html(Panel, { ctx: staticCtx({ sample, step, level: 'normal', own }) })
    return [heard(page), buttons(page).filter((b) => !/^(Save|Download)/.test(b))]
  }
  for (const [step, sample, next] of [
    ['miss', porch, ['Try Strong', 'Choose another photo']],
    ['miss', view, ['Try Strong', 'Choose another photo']],
    ['unscored', view, ['Try Strong', 'Choose another photo']],
  ]) {
    const [words, on] = ending(step, sample)
    assert.match(words, /Strong changes/)
    assert.deepEqual(on, next)
    const [then, back] = ending(step, sample, message)
    assert.ok(then.includes(message) && !then.includes('Strong'), then)
    assert.deepEqual(back, ['Back to the start'])
  }
  assert.deepEqual(ending('result', view)[1], ['Choose another photo'])
  assert.deepEqual(ending('result', view, message)[1], ['Back to the start'])
})

test('every ending with a copy of their photo lets them take it, and keep it in an account where there are any', async (t) => {
  const { load, html } = await components(t)
  const { CompactContext, Panel } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { getSample } = await load('lib/samples.ts')
  const porch = getSample('porch')
  /** The buttons that do something with the copy. */
  const taking = (step, own, phone, clues = porch.clues) => {
    const ctx = staticCtx({ sample: { ...porch, clues }, step, own: own && { scored: true, clues: [], ...own } })
    return buttons(html(CompactContext.Provider, { value: phone }, createElement(Panel, { ctx }))).filter((b) => /^(Save|Share|Download)/.test(b))
  }
  for (const [step, computer, phone] of [
    ['result', 'Download fixed photo', 'Share fixed photo'],
    ['unscored', 'Download fixed photo', 'Share fixed photo'],
    ['miss', 'Download this copy anyway', 'Share anyway'],
  ]) {
    for (const level of [{}, { over: 'We’re out of checks for now. Try again tomorrow.' }])
      for (const accounts of [true, false]) {
        const account = accounts ? ['Save to your account'] : []
        assert.deepEqual(taking(step, { ...level, accounts, shares: false }, false), [...account, computer])
        // many share sheets have nothing that saves a photo, so a phone can download it too
        assert.deepEqual(taking(step, { ...level, accounts, shares: true }, true), ['Download', ...account, phone])
      }
    // a photo without a clue in the list has them as well
    assert.equal(taking(step, { shares: true }, true, []).length, 3)
    // a sample is nobody's photo
    assert.deepEqual(taking(step, undefined, true), [])
  }
  // a check that didn't finish leaves no copy
  assert.deepEqual(taking('unknown', { shares: true }, true), [])
})

test('a sample says whether our server fixed it or its answers were prepared, and only an AI’s answer is called one', async (t) => {
  const { load, html } = await components(t)
  const { Panel, StartScreen } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { SAMPLES } = await load('lib/samples.ts')
  const { played } = await load('lib/recording.ts')
  const { spoken } = await load('lib/spoken.ts')
  const start = { ctx: staticCtx({ sample: SAMPLES[0], step: 'start' }) }
  const kinds = SAMPLES.map((s) => (s.recording ? 'Recorded run' : 'Prepared answers'))
  assert.deepEqual(new Set(kinds).size, 2)
  // where a sample is picked, on a computer and on a phone
  for (const page of [html(StartScreen, start), html(Panel, start)]) assert.deepEqual(heard(page).match(/Recorded run|Prepared answers/g), kinds)
  for (const s of SAMPLES) {
    const recorded = s.recording && { on: s.recording.on, clues: [] }
    const ctx = staticCtx({ sample: s.recording ? played(s, s.recording).sample : s, step: 'result', recorded })
    const page = heard(html(Panel, { ctx }))
    for (const words of [/The AI couldn’t place it/, /Recorded on /, /isn’t a distance or a promise/]) assert.equal(words.test(page), !!recorded, `${s.id}: ${words}`)
    assert.equal(/answers were prepared/.test(page), !recorded, s.id)
    assert.equal(/The AI’s answer/.test(spoken(ctx)), !!recorded, s.id)
    if (!recorded) assert.match(heard(html(Panel, { ctx: staticCtx({ sample: s, step: 'found' }) })), /Prepared answers: /)
  }
})

test('what left the device can be read after every answer', async (t) => {
  const { load, html } = await components(t)
  const { CompactContext, Panel } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { getSample } = await load('lib/samples.ts')
  const porch = getSample('porch')
  const own = { scored: true, clues: [], shares: false, accounts: false, sent: { size: [1650, 2048], located: false, saved: [] } }
  for (const phone of [false, true])
    for (const step of ['result', 'unscored', 'miss'])
      for (const clues of [porch.clues, []]) {
        const ctx = staticCtx({ sample: { ...porch, clues }, step, own })
        const page = html(CompactContext.Provider, { value: phone }, createElement(Panel, { ctx }))
        const links = buttons(page).filter((b) => b === 'What left this device')
        assert.equal(links.length, 1, `${step} on a ${phone ? 'phone' : 'computer'}, ${clues.length} clues`)
      }
})

test('on a phone the small print is right above the button bar, however short the page, because messages count on it', async (t) => {
  const { load, html } = await components(t)
  const { CompactContext, Panel } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { getSample } = await load('lib/samples.ts')
  const own = { scored: true, clues: [], shares: true, sent: { size: [2048, 1152], located: false, saved: [] } }
  for (const [step, first] of [['result', 'What left'], ['unscored', 'What left'], ['miss', 'Another photo']]) {
    const page = html(CompactContext.Provider, { value: true }, createElement(Panel, { ctx: staticCtx({ sample: getSample('porch'), step, own }) }))
    // the box round the list takes the room that is left over, and the small print goes to its foot
    assert.match(page, new RegExp(`<div class="[^"]*\\bgrow\\b[^"]*">.*<div class="[^"]*\\bmt-auto\\b[^"]*"><button[^>]*>${first}`), step)
    assert.equal(page.match(/ data-keep="/g).length, 1) // the quiet buttons, which messages look for
  }
})

test('a photo nothing was changed in is not called fixed', async (t) => {
  const { load, html } = await components(t)
  const { Panel } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { getSample } = await load('lib/samples.ts')
  const { PART_OF_VIEW } = await load('lib/api.ts')
  const porch = getSample('porch')
  const [sign] = porch.clues
  const first = (clues, step, shares) =>
    buttons(html(Panel, { ctx: staticCtx({ sample: { ...porch, clues }, step, own: { scored: true, clues: [], shares } }) })).find((b) => /^(Share|Download) /.test(b))
  for (const step of ['result', 'unscored']) {
    assert.equal(first([sign], step, false), 'Download fixed photo')
    assert.equal(first([{ n: 1, type: 'Location in the file', group: 'Hidden data', fix: 'Removed' }], step, false), 'Download fixed photo')
    for (const clues of [[], [{ ...sign, fix: PART_OF_VIEW }]]) {
      assert.equal(first(clues, step, false), 'Download this copy')
      assert.equal(first(clues, step, true), 'Share this copy')
    }
  }
})

test('a photo with nothing to swap is checked as it is, and the wait says so', async (t) => {
  const { load, html } = await components(t)
  const { Panel, Stage } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { getSample } = await load('lib/samples.ts')
  const { track } = await load('lib/api.ts')
  /** The running step, the label on the photo, and whether the list's place is held by words or by empty frames. */
  const wait = (clues, progress, again) => {
    const own = { scored: true, shares: false, clues: track([], { type: 'found', clues }), again }
    const ctx = staticCtx({ sample: getSample('porch'), step: 'scan', progress, own })
    const page = html(Panel, { ctx })
    const list = /Nothing to swap so far/.test(page) ? 'none' : /aria-label="Clues"/.test(page) ? 'list' : ''
    return [/aria-valuetext="([^"]*)"/.exec(page)[1], /(Checking|Fixing)$/.exec(heard(html(Stage, { ctx })))?.[1], list]
  }
  const sign = { kind: 'street_sign', box: [0.1, 0.1, 0.3, 0.2] }
  const hills = { kind: 'vegetation', box: [0, 0.4, 1, 0.7], stays: true }

  assert.deepEqual(wait([], 0), ['Finding what gives you away', 'Checking', 'list'])
  assert.deepEqual(wait([sign], 1), ['Swapping each clue', 'Fixing', 'list'])
  assert.deepEqual(wait([sign], 2), ['Checking the fixed photo again', 'Checking', 'list'])
  // the name is the same to the end, so it doesn't change for the last half second
  for (const progress of [1, 2, 3]) {
    assert.deepEqual(wait([], progress), ['Checking the photo as it is', 'Checking', 'none'])
    // what Normal leaves in is no work either
    assert.deepEqual(wait([hills], progress), ['Checking the photo as it is', 'Checking', 'list'])
  }
  // the first look can break and the check still find something: then there is a clue, if not yet which
  assert.deepEqual(wait([], 2, true), ['Swapping what still showed', 'Fixing', 'list'])
})

test('each button of an ending does what it says', async (t) => {
  const { load, html } = await components(t)
  const { CompactContext, Panel } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { getSample } = await load('lib/samples.ts')
  const words = (x) => (Array.isArray(x) ? x.map(words).join('') : typeof x === 'string' ? x : x?.props ? words(x.props.children) : '')
  /** The buttons in what Panel gives back, each with what pressing it asks the page for. */
  const presses = (step, level, shares) => {
    const found = []
    let does
    const say = (what) => (...which) => (does = [what, ...which].join(' '))
    const own = { scored: true, clues: [], shares }
    const ctx = staticCtx({ sample: getSample('porch'), step, level, own, share: say('share'), download: say('download'), go: say('go') })
    const look = (x) => {
      if (Array.isArray(x)) return x.forEach(look)
      if (!x?.props) return
      does = 'nothing'
      if (x.props.onClick) x.props.onClick(), found.push(`${words(x).trim()}: ${does}`)
      Object.values(x.props).forEach(look)
    }
    html(CompactContext.Provider, { value: shares }, createElement(() => (look(Panel({ ctx })), null)))
    return found.sort()
  }
  assert.deepEqual(presses('miss', 'normal', false), ['Choose another photo: go start', 'Download this copy anyway: download', 'Try Strong: go scan strong'])
  assert.deepEqual(presses('miss', 'max', true), ['Another photo: go start', 'Download: download', 'Share anyway: share'])
  assert.deepEqual(presses('result', 'normal', false), ['Choose another photo: go start', 'Download fixed photo: download'])
  assert.deepEqual(presses('unscored', 'normal', true), ['Another photo: go start', 'Download: download', 'Share fixed photo: share'])
})
