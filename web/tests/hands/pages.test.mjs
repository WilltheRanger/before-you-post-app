import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open, wait } from './browser.mjs'

// the heading of the page that can be seen. While another one is on its way, the one before may be there but hidden
const HEADING = `([...document.querySelectorAll('main h1')].find((e) => e.getClientRects().length)?.innerText ?? 'nothing')`
const shows = (words) => `${HEADING}.startsWith('${words}')`
const at = (y) => `Math.abs(scrollY - ${y}) < 2`
const arrived = (id) => `(() => { const e = document.getElementById('${id}'); return Math.abs(e.getBoundingClientRect().top - parseFloat(getComputedStyle(e).scrollMarginTop)) < 2 })()`

// with its letters in place: when the web font comes, the page below it moves a little
const start = async (t, ...how) => {
  const page = await open(t, ...how)
  await page.js('document.fonts.ready.then(() => {})')
  return page
}
const from = async (page, y) => {
  await page.js(`scrollTo({ top: ${y}, behavior: 'instant' })`)
  await page.until(at(y))
}
const click = async (page, what) => {
  const { cx, cy } = await page.at(what)
  await page.mouse.click(cx, cy)
}
const tap = async (page, what) => {
  const { cx, cy } = await page.at(what)
  await page.finger.tap(cx, cy)
}
const back = (page) => page.js('history.back()')

test('Back finds a page where it was left, in every frame, with the level that was picked there', async (t) => {
  const page = await start(t)
  const level = `document.querySelector('footer [role=radio][aria-checked=true]').innerText`
  await page.show('footer h2', 300)
  await click(page, 'footer [role=radio]:last-child')
  await page.until(`${level} === 'Max'`)
  await page.js(`void addEventListener('click', () => (window.left = Math.round(scrollY)), true)`)
  await click(page, 'footer a[href*="/check"]')
  await page.until(shows('Fix a photo'))
  assert.equal(await page.js('scrollY'), 0)
  const seen = await page.frames(`${shows('Post')} && Math.round(scrollY)`, async () => {
    await back(page)
    await page.until(`typeof __seen.at(-1) === 'number'`) // painted
  })
  assert.deepEqual([...new Set(seen)].filter((y) => y !== false), [await page.js('left')])
  assert.equal(await page.js(level), 'Max')
  await page.show('footer a[href="#/settings"]', 400)
  await click(page, 'footer a[href="#/settings"]')
  await page.until(shows('Settings'))
  await click(page, 'Strong')
  await back(page)
  await page.until(shows('Post'))
  assert.equal(await page.js(level), 'Strong') // the newer one
})

test('on the way back the start is all there in its first frame, and the bar in the colours of what is under it', async (t) => {
  const page = await start(t)
  const look = `${shows('Post')} && [Math.round(scrollY), getComputedStyle(document.querySelector('[data-nav-bar]')).backgroundColor, getComputedStyle(document.querySelector('.intro-band')).opacity].join(' ')`
  await page.until(`${look}.endsWith(' 1')`)
  const top = await page.js(look)
  for (const [y, night] of [[2400, false], [3839, true]]) { // a pale place, and the night street
    await from(page, y)
    await page.until(`document.querySelector('[data-nav-bar]').classList.contains('scheme-night') === ${night}`)
    await wait(600)
    const there = await page.js(look)
    const seen = await page.frames(look, async () => {
      await click(page, 'header a[href="#/check"]')
      await page.until(shows('Fix a photo'))
      await wait(800) // "Close" has come where the link was: sooner it would be the same press
      await click(page, 'Close')
      await page.until(shows('Post'))
      for (const heading of ['Fix a photo', 'Post']) {
        await wait(300)
        await back(page)
        await page.until(shows(heading))
      }
      await wait(300)
    })
    assert.deepEqual([...new Set(seen)].filter(Boolean).sort(), [there, top].sort())
  }
})

test('a phone that is turned keeps the bar in the colours of what is under it', async (t) => {
  const page = await start(t, '#/', { phone: true })
  const wrong = `(() => {
    const bar = document.querySelector('[data-nav-bar]')
    const { top, height } = bar.getBoundingClientRect()
    const mid = top + height / 2
    const dark = [...document.querySelectorAll('[data-nav-dark]')].some((e) => {
      const b = e.getBoundingClientRect()
      const slant = e.dataset.navDark === 'slant' ? innerWidth * 0.0525 : 0
      return b.top + slant <= mid && b.bottom - slant >= mid
    })
    return dark !== bar.classList.contains('scheme-night')
  })()`
  const edges = await page.js(`[...document.querySelectorAll('[data-nav-dark]')].flatMap((e) => { const b = e.getBoundingClientRect(); return [b.top + scrollY, b.bottom + scrollY] })`)
  for (const edge of edges.filter((y) => y > 200)) {
    await page.turn(390, 844)
    await page.js(`scrollTo({ top: ${edge - 100}, behavior: 'instant' })`)
    await wait(100)
    for (const [w, h] of [[844, 390], [390, 844]]) {
      await page.turn(w, h)
      await page.until(`innerWidth === ${w}`)
      await wait(400)
      assert.equal(await page.js(wrong), false, `${w} wide, near ${Math.round(edge)}`)
    }
  }
})

test('Back finds the place on a phone with less motion too, though the night street gets its height late', async (t) => {
  const page = await start(t, '#/', { phone: true, still: true })
  await from(page, 5000)
  await tap(page, 'Open menu')
  await page.until(`!!document.querySelector('[role=dialog]')`)
  await tap(page, '[role=dialog] a[href="#/check"]')
  await page.until(shows('Fix a photo'))
  await back(page)
  await page.until(shows('Post'))
  await wait(500)
  assert.ok(await page.js(at(5000)), `${await page.js('scrollY')}`)
})

test('between two pages there is always one to see', async (t) => {
  const page = await start(t)
  const seen = await page.frames(HEADING, async () => {
    for (const [link, heading] of [['main a[href="#/check"]', 'Fix a photo'], ['header a[href^="#/login"]', 'Log in']]) {
      await click(page, link)
      await page.until(shows(heading), 20000)
      await back(page)
      await page.until(shows('Post'))
    }
  })
  assert.ok(!seen.includes('nothing'), `${seen.filter((h) => h === 'nothing').length} of ${seen.length} frames were empty`)
})

test('in a low window the small menu can be reached whole', async (t) => {
  const page = await start(t, '#/', { phone: true, width: 568, height: 320 })
  await tap(page, 'Open menu')
  await page.until(`!!document.querySelector('[role=dialog]')`)
  await page.finger.pull([280, 270], [0, -220])
  await page.until(`document.querySelector('[role=dialog] a[href="#/check"]').getBoundingClientRect().bottom <= innerHeight`)
  await tap(page, '[role=dialog] a[href="#/check"]')
  await page.until(shows('Fix a photo'))
})

test('a section picked in the small menu takes the keyboard along, and Back returns to where the menu was', async (t) => {
  const page = await start(t, '#/', { phone: true })
  await from(page, 2400)
  await tap(page, 'Open menu')
  await page.until(`!!document.querySelector('[role=dialog]')`)
  await tap(page, '[role=dialog] a[href="#limits"]')
  await page.until(arrived('limits'))
  assert.equal(await page.js('document.activeElement.id'), 'limits')
  await page.keys.press('Tab')
  assert.ok(await page.js(`document.getElementById('limits').compareDocumentPosition(document.activeElement) & Node.DOCUMENT_POSITION_FOLLOWING`))
  await tap(page, 'Open menu') // Back closes it as well
  await page.until(`!!document.querySelector('[role=dialog]')`)
  await back(page)
  await page.until(`!document.querySelector('[role=dialog]') && ${at(2400)}`)
})

test('the name in the bar leads to the top, and Back retraces each step, however often its link was pressed', async (t) => {
  const page = await start(t)
  await from(page, 5000)
  await click(page, 'header a[href="#privacy"]')
  await click(page, 'header a[href="#privacy"]')
  await page.until(arrived('privacy'))
  const there = await page.js('scrollY')
  await click(page, 'header a[href="#/"]')
  await page.until('scrollY === 0')
  await back(page)
  await page.until(at(there))
  await back(page)
  await page.until(at(5000))
})

test('so it does in a tab that was opened at a section', async (t) => {
  const page = await start(t, '#privacy')
  await page.until(arrived('privacy'))
  await click(page, 'header a[href="#/"]')
  await page.until('scrollY === 0')
  await click(page, 'header a[href="#how"]')
  await page.until(arrived('how'))
  await back(page)
  await page.until(at(0))
  await back(page)
  await page.until(arrived('privacy'))
})

test('after Back the keyboard goes on from what is in the window, also where its middle lies between two columns', async (t) => {
  const page = await start(t, '#/screens', { width: 1024, height: 700 })
  await from(page, 1500)
  await wait(400) // its place is kept once it has come to rest
  await page.js(`location.hash = '#/settings'`)
  await page.until(shows('Settings'))
  await back(page)
  await page.until(at(1500))
  const { top, bottom } = await page.js('(({ top, bottom }) => ({ top, bottom }))(document.activeElement.getBoundingClientRect())')
  assert.ok(top < 700 && bottom > 0, `it is from ${Math.round(top)} to ${Math.round(bottom)}`)
})

test('nothing pushes the words of the footer up and leaves a light strip under them', async (t) => {
  const page = await start(t, '#/')
  await page.js(`document.querySelector('footer p:last-child').scrollIntoView({ block: 'center', behavior: 'instant' })`)
  assert.equal(await page.js(`document.querySelector('footer').scrollTop`), 0)
})

test('a flick that is still going takes no other page along, and one that starts over is at its top', async (t) => {
  const page = await start(t, '#/', { phone: true, height: 664, saved: 14 })
  const menu = async (link) => {
    await tap(page, 'Open menu')
    await page.until(`!!document.querySelector('[role=dialog]')`)
    await tap(page, `[role=dialog] a[href="${link}"]`)
  }
  await from(page, 4000)
  await menu('#/photos')
  await page.until(shows('Saved photos'))
  await page.finger.pull([200, 600], [0, -420], { ms: 80 })
  await back(page)
  await page.until(shows('Post'))
  await wait(600)
  assert.ok(await page.js(at(4000)), `${await page.js('scrollY')}`)
  await menu('#/check')
  await page.until(shows('Fix a photo'))
  assert.equal(await page.js('scrollY'), 0)
  assert.ok((await page.finger.pull([200, 600], [0, -300])) > 0)
  await wait(600)
  await back(page)
  await page.until(shows('Post'))
  await page.js('history.forward()')
  await page.until(shows('Fix a photo'))
  assert.deepEqual(await page.js(`[scrollY, document.activeElement.tagName]`), [0, 'H1'])
})
