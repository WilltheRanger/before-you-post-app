import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open, wait } from './browser.mjs'

const ANSWER = `!!document.querySelector('main [role=slider]')` // only an answer has a divider
const LISTED = `document.querySelectorAll('[aria-label=Clues] li').length === 3`
const MARKED = `[...document.querySelectorAll('.vt-stage div')].some((e) => e.style.boxShadow.includes('3px var(--marker-halo)'))`
const RESTS = `!document.getAnimations().some((a) => a.playState === 'running')`

const press = async (page, words, phone) => {
  const { cx, cy } = await page.at(words)
  await (phone ? page.finger.tap : page.mouse.click)(cx, cy)
}
/** A photo of one's own on its way to an answer. */
const agree = async (page, phone) => {
  await page.pick()
  await page.until(`!!__at('Agree and fix') && ${RESTS}`)
  await press(page, 'Agree and fix', phone)
  await page.until(`!__at('Agree and fix')`)
}

for (const phone of [false, true])
  test(`${phone ? 'a finger' : 'a mouse'} is heard from the first moment of every step`, async (t) => {
    const page = await open(t, '#/check', { phone, server: { pace: 60 } })
    const { cx, cy } = await page.at('Close')
    const under = await page.frames(`__under(${cx}, ${cy})`, async () => {
      await agree(page, phone)
      await page.until(LISTED)
      if (phone) await page.js('scrollTo(0, 90)') // the answer brings the page back to its top
      const { x, w } = await page.at('.vt-stage')
      if (!phone) await page.mouse.glide([x + w * 0.7, 300])
      await page.until(ANSWER)
      if (phone) return page.finger.pull([x + w * 0.7, 300], [w * -0.5, 0], { ms: 200 })
      await page.mouse.press()
      await page.mouse.glide([x + w * 0.2, 300])
      await page.mouse.release()
    })
    const at = await page.js(`+document.querySelector('main [role=slider]').getAttribute('aria-valuenow')`)
    assert.ok(Math.abs(at - 20) < 2, `the divider was pulled to 20% and is at ${at}%`)
    // four changes, and in one frame of each the old step has its picture taken
    const deaf = under.filter((name) => name !== 'Close').length
    assert.ok(deaf < 9, `nothing hears a press on "Close" in ${deaf} of ${under.length} frames`)
  })

test('a tap that was meant for the step before sends no photo, neither the first time nor again', async (t) => {
  const page = await open(t, '#/check', { phone: true, server: { answer: 'failed', pace: 60 } })
  await page.pick()
  for (const button of ['Agree and fix', 'Try Strong']) {
    await page.hold('button') // the wait before it hears a press, so that a slow computer taps in time
    await page.until(`!!__at('${button}')`)
    await press(page, button, true)
    await wait(300)
    assert.ok(await page.at(button), `"${button}" was pressed`)
    await page.hold()
    await page.until(RESTS)
    await press(page, button, true)
    await page.until(`!__at('${button}')`)
  }
})

test('a stronger level that breaks brings the answer back as it was, and the next try takes the message about it down', async (t) => {
  const page = await open(t, '#/check', { phone: true, height: 664, server: { answer: 'failed', pace: 60 } })
  await agree(page, true)
  await page.until(`${ANSWER} && ${RESTS}`)
  const clues = () => page.js(`document.querySelector('[aria-label=Clues]').innerText`)
  const before = await clues()
  await page.js(`server.fails = { '/v1/fix': 500 }`)
  await press(page, 'Try Strong', true)
  const told = `[...document.querySelectorAll('[data-sonner-toast]')].some((e) => e.innerText.startsWith('Strong didn’t work'))`
  await page.until(`${told} && ${ANSWER} && ${RESTS}`)
  assert.equal(await clues(), before)
  await page.js('server.fails = {}')
  await press(page, 'Try Strong', true)
  await page.until(`!${told}`, 1500)
})

for (const phone of [false, true])
  test(`choosing Max moves nothing that is under ${phone ? 'the finger' : 'the mouse'}`, async (t) => {
    const page = await open(t, '#/check', { phone })
    await page.pick()
    await page.until(`!!__at('Agree and fix') && ${RESTS}`)
    const where = async () => [(await page.at('[role=radiogroup]')).y, (await page.at('Agree and fix')).y]
    const before = await where()
    await press(page, 'Max', phone)
    await page.until(`document.querySelector('main').innerText.includes('It may look edited') && ${RESTS}`)
    assert.deepEqual(await where(), before)
  })

test('why a photo was turned away stands by the button until the next try', async (t) => {
  const page = await open(t, '#/check', { phone: true, height: 664, server: { fails: { '/v1/fix': 429 }, wait: 1500 } })
  await agree(page, true)
  await page.until(`document.querySelector('.vt-panel [role=alert]')?.innerText.includes('limit')`)
  await page.until(RESTS)
  const { y, h } = await page.at('Agree and fix')
  assert.ok(y + h <= 664, `the button ends at ${y + h}`)
  await page.js('server.fails = {}')
  await press(page, 'Agree and fix', true)
  await page.until(`${ANSWER} && !document.querySelector('[role=alert]')`, 15000) // a whole fix, which takes 6 seconds here
})

test('whoever looks closely at the photo, zoomed in with two fingers, still sees it when the answer comes', async (t) => {
  const page = await open(t, '#/check', { phone: true, height: 664, server: { pace: 700 } })
  await agree(page, true)
  await page.until(`!(${ANSWER}) && ${LISTED}`)
  await wait(400)
  await page.finger.spread(150, 200)
  const view = () => page.js('[visualViewport.scale, visualViewport.pageLeft, visualViewport.pageTop].map(Math.round)')
  const closely = await view()
  assert.ok(closely[0] > 1, 'they haven’t zoomed')
  assert.equal(await page.js(ANSWER), false, 'the answer came before they had zoomed')
  await page.until(ANSWER)
  await wait(600)
  assert.deepEqual(await view(), closely)
  // an iPhone says how much is seen, and that it changes as Safari's bars come and go
  await page.js(`(Object.defineProperty(window, 'innerWidth', { value: Math.round(innerWidth / visualViewport.scale) }), dispatchEvent(new Event('resize')))`)
  await wait(300)
  assert.deepEqual(await view(), closely)
})

test('where only the height of the window changes, the page stays where it is', async (t) => {
  // on a computer the scrollbar that came with the answer has made it narrower meanwhile
  const computer = await open(t, '#/check', { width: 760, height: 700, server: { pace: 60 } })
  await agree(computer)
  await computer.until(`${ANSWER} && ${RESTS}`)
  await computer.js(`scrollTo({ top: 150, behavior: 'instant' })`)
  await computer.turn(760, 660)
  await wait(400)
  assert.equal(await computer.js('scrollY'), 150)
  // and a phone was turned while somebody looked closely
  const phone = await open(t, '#/check', { phone: true, height: 664, server: { pace: 60 } })
  await agree(phone, true)
  await phone.until(`${ANSWER} && ${RESTS}`)
  await phone.finger.spread(150, 200)
  await phone.turn(700, 390)
  assert.ok((await phone.js('visualViewport.scale')) > 1.3, 'they haven’t zoomed')
  for (let i = 0; i < 3 && (await phone.js('visualViewport.scale')) > 1; i++) await phone.finger.spread(300, 150, { back: true })
  assert.equal(await phone.js('visualViewport.scale'), 1)
  await phone.until(`new Promise((rests) => { const from = scrollY; setTimeout(() => rests(scrollY === from), 250) })`) // two fingers leave it gliding
  await phone.js(`scrollTo({ top: 60, behavior: 'instant' })`)
  await phone.turn(700, 340)
  await wait(400)
  assert.equal(await phone.js('scrollY'), 60)
  await phone.turn(390, 664)
  await wait(400)
  assert.notEqual(await phone.js('scrollY'), 0, 'turned back, it is at the top')
})

test('the keyboard stays on "Not now" when the window gets narrower and the two buttons change sides', async (t) => {
  const page = await open(t, '#/check', { width: 1024, height: 640 })
  await page.pick()
  await page.until(`!!__at('Not now') && ${RESTS}`)
  await page.js(`[...document.querySelectorAll('button')].find((b) => b.innerText === 'Not now').focus()`)
  for (const [width, height] of [[853, 533], [1280, 800], [853, 533]]) {
    await page.turn(width, height)
    await wait(300)
    assert.equal(await page.js('document.activeElement.innerText'), 'Not now', `${width} px wide`)
  }
})

// the second is an iPad mini, and a location saved in the file makes the words a line longer
for (const [width, height, place] of [[1024, 728, false], [1133, 668, true]])
  test(`on a tablet held sideways the button to agree is whole in the window beside a wide photo${place ? ' with a location' : ''}`, async (t) => {
    const page = await open(t, '#/check', { width, height })
    await page.pick(1600, 1200, { place })
    await page.until(`!!__at('Agree and fix') && ${RESTS}`)
    assert.equal(await page.js(`document.querySelector('main').innerText.includes('The location saved in the file')`), place)
    const { y, h } = await page.at('Agree and fix')
    assert.ok(y + h <= height, `it ends at ${y + h}`)
  })

test('in a low window an answer shows its labels, its headline, the reason and its whole buttons', async (t) => {
  const page = await open(t, '#/check', { width: 640, height: 340, server: { answer: 'failed', pace: 60 } })
  await agree(page)
  await page.until(`${ANSWER} && ${RESTS}`)
  const [headline, reason, button] = [await page.at('main h1'), await page.at('main h1 + p'), await page.at('Try Strong')]
  assert.deepEqual([await page.under(headline.x + 9, headline.cy), await page.under(reason.x + 9, reason.y + 12)], ['H1', 'P'])
  assert.ok(button.y + button.h <= 340, `the button ends at ${button.y + button.h}`)
  const labels = `[...document.querySelectorAll('.vt-stage [data-corner]')].filter((e) => e.checkVisibility({ opacityProperty: true })).length`
  assert.equal(await page.js(labels), 2, 'the photo is too narrow for the answers before and after')
})

test('a clue is only marked while the mouse is on its row', async (t) => {
  const page = await open(t, '#/check', { server: { answer: 'failed', pace: 300 } })
  await agree(page)
  await page.until(LISTED)
  const row = await page.at('[aria-label=Clues] li')
  await page.mouse.glide([row.cx, row.cy])
  await page.until(MARKED)
  await page.until(`${ANSWER} && ${RESTS}`) // it took the list away from under the mouse
  await press(page, 'Try Strong')
  await page.mouse.glide([1400, 200])
  await page.until(`!(${ANSWER}) && ${LISTED}`)
  assert.equal(await page.js(MARKED), false)
})
