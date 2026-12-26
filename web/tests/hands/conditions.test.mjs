import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open, wait } from './browser.mjs'

/* What visitors bring along: a browser that translates, high contrast, larger letters, a printer, another app's own browser. */

const LISTED = `document.querySelectorAll('[aria-label=Clues] li').length > 0`
const ANSWER = `!!document.querySelector('main [role=slider]')` // only an answer has a divider
const press = async (page, what, phone) => {
  await page.until(`!!__at(${JSON.stringify(what)}) && !document.getAnimations().some((a) => a.playState === 'running' && a.effect.getTiming().iterations === 1)`)
  const { cx, cy } = await page.at(what)
  await (phone ? page.finger.tap : page.mouse.click)(cx, cy)
}
/** A photo of one's own, on its way to an answer. */
const send = async (page, phone, words = 'Agree and fix') => {
  await page.pick()
  await press(page, words, phone)
  await page.until(`!__at(${JSON.stringify(words)})`)
}

/** Puts other words in the place of every text, as Chrome's translator does: in two <font>, and the text itself is gone. Here the other language is capitals. */
const TRANSLATE = `(() => {
  const swap = (text) => {
    if (!text.data.trim() || !text.parentElement || text.parentElement.closest('font, style, [translate=no]')) return
    const [outer, inner] = [document.createElement('font'), document.createElement('font')]
    inner.textContent = text.data.toUpperCase()
    outer.append(inner)
    text.replaceWith(outer)
  }
  const all = (node) => {
    const texts = node.nodeType === 3 ? [node] : []
    for (const walk = document.createTreeWalker(node, NodeFilter.SHOW_TEXT); walk.nextNode(); ) texts.push(walk.currentNode)
    texts.forEach(swap)
  }
  all(document.body)
  new MutationObserver((news) => news.forEach(({ target, addedNodes }) => (addedNodes.length ? addedNodes.forEach(all) : all(target)))).observe(document.body, { childList: true, subtree: true, characterData: true })
})()`

test('translated by the browser, the words beside the photo go on with the game', async (t) => {
  const page = await open(t, '#/', { still: true })
  await page.js(TRANSLATE)
  await page.show('#game')
  const says = (words) => page.until(`document.querySelector('#game').innerText.replace(/\\s+/g, ' ').includes('${words}')`, 12000)
  for (const [n, close] of [[1, 'RIGHT TOWN'], [2, 'RIGHT STREET'], [3, 'RIGHT STREET'], [4, 'RIGHT DOOR']]) {
    await press(page, 'SHOW ME ONE')
    await says(`CLUES FOUND: ${n} OF 4`)
    await says(`HOW CLOSE YOU ARE : ${close}`)
    await wait(800) // a second press in the same place isn't for the next clue
  }
  await says('NOW WATCH THE CLUES CHANGE')
  await says('NEXT PHOTO')
  assert.match(await page.js(`document.querySelector('#game h2 + p').innerText`), /^SAME PHOTO, WITH THE CLUES SWAPPED\.\s+TRY TO FIND THE HOUSE NOW\.$/)
  assert.deepEqual(page.errors, [])
})

test('translated by the browser, the count beside the running step goes on', async (t) => {
  const page = await open(t, '#/check', { server: { pace: 400 } })
  await page.js(TRANSLATE)
  await send(page, false, 'AGREE AND FIX')
  const counts = await page.frames(`document.querySelector('[role=progressbar] .tabular')?.innerText`, () => page.until(ANSWER, 15000))
  assert.deepEqual([...new Set(counts.filter(Boolean))], ['1 OF 3', '2 OF 3', '3 OF 3'])
  assert.deepEqual(page.errors, [])
})

test('translated by the browser, the line under the form changes with the form', async (t) => {
  const page = await open(t, '#/login')
  await page.js(TRANSLATE)
  await press(page, 'CREATE AN ACCOUNT')
  await page.until(`location.hash === '#/signup'`)
  await page.until(`/HAVE AN ACCOUNT\\?\\s+LOG IN/.test(document.querySelector('main').innerText)`)
  assert.equal(await page.js(`document.querySelector('main').innerText.includes('NEW HERE')`), false)
})

test('translated by the browser, the page stays whole when the camera is refused', async (t) => {
  const page = await open(t, '#/check', { phone: true })
  await page.js(TRANSLATE)
  await page.js(`navigator.mediaDevices.getUserMedia = () => new Promise((_, no) => setTimeout(() => no(new DOMException('', 'NotAllowedError')), 900))`)
  await press(page, 'TAKE A PHOTO', true)
  await page.until(`document.querySelector('main').innerText.includes('CHOOSE FROM YOUR PHOTOS')`)
  assert.deepEqual(page.errors, [])
})

test('translated by the browser, each saved photo has its own date, and the one that still tells the place can be left', async (t) => {
  const page = await open(t, '#/photos', { saved: 3, server: { still: 0 } })
  await page.js(TRANSLATE)
  await press(page, 'main li button')
  const SAVED = `document.querySelector('[role=dialog] h2 + p')?.innerText`
  await page.until(`${SAVED}?.startsWith('SAVED')`)
  const dates = [await page.js(SAVED)]
  for (let n = 1; n < 3; n++) {
    await page.keys.press('ArrowRight')
    await page.until(`location.hash.endsWith('p${n}')`)
    await wait(300)
    dates.push(await page.js(SAVED))
  }
  assert.match(dates[0], /IT STILL GIVES THE PLACE AWAY/)
  assert.doesNotMatch(dates[1] + dates[2], /STILL/)
  assert.equal(new Set(dates).size, 3, dates.join(' | '))
  assert.deepEqual(page.errors, [])
})

test('in high contrast the code has six boxes with each digit once, what lies over the page an edge, and the work on a photo its bar', async (t) => {
  const page = await open(t, '#/login', { contrast: true })
  await press(page, 'input[type=email]')
  await page.keys.type('ana@example.com')
  await page.keys.press('Enter')
  await page.until(`!!document.querySelector('[data-box]') && document.activeElement.matches('[data-input-otp]')`)
  await page.keys.type('12')
  assert.deepEqual(await page.js(`[...document.querySelectorAll('[data-box]')].map((e) => getComputedStyle(e).outlineStyle)`), Array(6).fill('solid'))
  assert.equal(await page.js(`getComputedStyle(document.querySelector('[data-input-otp]')).color`), 'rgba(0, 0, 0, 0)', 'the field itself shows its digits too')
  await page.keys.type('3456')
  const edge = (over) => page.until(`getComputedStyle(document.querySelector('${over}') ?? document.body).outlineStyle === 'solid'`)
  await edge('[data-sonner-toast]')
  await press(page, '[aria-haspopup=menu]')
  await edge('[role=menu]')
  await page.keys.press('Escape')
  await page.js(`location.hash = '#/check?sample=porch'`)
  await page.until(LISTED)
  const how = await page.js(`(() => {
    const part = document.querySelector('[role=progressbar] > div > span')
    return [getComputedStyle(part).outlineStyle, getComputedStyle(part.lastElementChild).backgroundColor === getComputedStyle(document.body).color]
  })()`)
  assert.deepEqual(how, ['solid', true], 'nobody sees how far the work is')
})

test('in high contrast what marks a clue is still seen on the photos of the landing page', async (t) => {
  const page = await open(t, '#/', { contrast: true })
  await page.show('#game')
  await press(page, 'Show me one')
  await page.until(`!!document.querySelector('#game .find-mark')`)
  // the outline in the game, and the names on the first screen, in the steps and on the note to an AI
  const lost = await page.js(`['#game .find-mark', '[data-hero-photo] [data-whole]', '#how [data-whole]', '[aria-labelledby=note-title] [data-whole]'].filter((marks) => {
    const found = [...document.querySelectorAll(marks)]
    return !found.length || found.some((e) => getComputedStyle(e).boxShadow === 'none' && getComputedStyle(e).backgroundColor === 'rgba(0, 0, 0, 0)')
  })`)
  assert.deepEqual(lost, [])
})

test('a sample that a link opens in a tab behind waits until somebody looks', async (t) => {
  const page = await open(t)
  await page.behind()
  await page.js(`location.hash = '#/check?sample=porch'`)
  await page.until(`!!document.querySelector('[role=progressbar]')`)
  await wait(3500)
  assert.equal(await page.js(LISTED), false)
  await page.front()
  await page.until(LISTED)
})

test('in another app’s own browser on Android a download promises nothing, and the photo isn’t dropped without a question', async (t) => {
  const page = await open(t, '#/check', { phone: true, server: { pace: 60 } })
  await page.js(`Object.defineProperties(navigator, { userAgent: { value: 'Mozilla/5.0 (Linux; Android 15; Pixel 9; wv) Chrome/143.0' }, canShare: { value: undefined } })`)
  await send(page, true)
  await page.until(ANSWER)
  const said = (words) => page.until(`[...document.querySelectorAll('[data-sonner-toast]')].some((e) => e.innerText.startsWith('${words}'))`)
  await press(page, 'Download fixed photo', true)
  await said('This app may not save photos')
  await press(page, 'Another photo', true)
  await said('Your fixed photo isn’t saved')
  assert.equal(await page.js(ANSWER), true)
})

for (const [address, further] of [['#/', '#how'], ['#/settings', 'main section:last-of-type']])
  test(`on paper the bar of ${address} stays at the top, wherever the page was scrolled to`, async (t) => {
    const page = await open(t, address, { height: 400 })
    await page.show(further)
    assert.ok((await page.js('scrollY')) > 0)
    await page.paper()
    const { y } = await page.at('header')
    assert.equal(y + (await page.js('scrollY')), 0)
  })

test('with larger letters in the browser both answers on the photo are whole in the window', async (t) => {
  const page = await open(t, '#/check', { server: { pace: 60 } })
  await page.js(`document.documentElement.style.fontSize = '24px'`)
  await send(page)
  await page.until(ANSWER)
  const ends = await page.js(`[...document.querySelectorAll('.vt-stage [data-corner]')].map((e) => Math.round(e.getBoundingClientRect().bottom))`)
  assert.deepEqual(ends, [812, 812])
})

test('on a very narrow phone the account button stays in the window', async (t) => {
  const page = await open(t, '#/settings', { phone: true, width: 390, height: 600, email: 'ana@example.com' })
  for (const width of [360, 320, 300, 277]) {
    await page.turn(width, 600)
    await wait(200)
    const { x, w } = await page.at('[aria-haspopup=menu]')
    assert.ok(x + w <= width && (await page.js('document.documentElement.scrollWidth')) <= width, `it ends at ${x + w} of ${width}`)
  }
})
