import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open } from './browser.mjs'

const ANSWER = `!!document.querySelector('main [role=slider]')` // only an answer has a divider
const LISTED = `document.querySelectorAll('[aria-label=Clues] li').length === 3`
const MARKED = `[...document.querySelectorAll('.vt-stage div')].some((e) => e.style.background === 'var(--marker-halo)')`
const RESTS = `!document.getAnimations().some((a) => a.playState === 'running')`

// as our server answers: a check whose name the site knows, and a photo without the colour profile Chrome puts into it
const PLAIN = `(() => {
  const { encode } = TextEncoder.prototype
  const plain = (photo) => {
    const raw = atob(photo), at = raw.indexOf('ICC_PROFILE') - 4
    return at < 0 ? photo : btoa(raw.slice(0, at) + raw.slice(at + 2 + raw.charCodeAt(at + 2) * 256 + raw.charCodeAt(at + 3)))
  }
  TextEncoder.prototype.encode = function (line) {
    return encode.call(this, line.replace('"tested_against":"made-up"', '"tested_against":"search"').replace(/(?<=base64,)[^"]+/, plain))
  }
})()`

const press = async (page, words, phone) => {
  const { cx, cy } = await page.at(words)
  await (phone ? page.finger.tap : page.mouse.click)(cx, cy)
}
/** A photo of one's own on its way to an answer. `ready`: when "Agree and fix" is pressed. */
const agree = async (page, { phone, ready = RESTS } = {}) => {
  await page.js(PLAIN)
  await page.pick()
  await page.until(`!!__at('Agree and fix') && ${ready}`)
  await press(page, 'Agree and fix', phone)
  await page.until(`!__at('Agree and fix')`)
}

for (const phone of [false, true])
  test(`${phone ? 'a finger' : 'a mouse'} is heard from the first moment of every step`, async (t) => {
    const page = await open(t, '#/check', { phone, server: { pace: 60 } })
    const { cx, cy } = await page.at('Close')
    const under = await page.frames(`__under(${cx}, ${cy})`, async () => {
      await agree(page, { phone, ready: true })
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

test('in a low window an answer shows its headline, the reason and its whole buttons', async (t) => {
  const page = await open(t, '#/check', { width: 640, height: 340, server: { answer: 'failed', pace: 60 } })
  await agree(page)
  await page.until(`${ANSWER} && ${RESTS}`)
  const [headline, reason, button] = [await page.at('main h1'), await page.at('main h1 + p'), await page.at('Try Strong')]
  assert.deepEqual([await page.under(headline.x + 9, headline.cy), await page.under(reason.x + 9, reason.y + 12)], ['H1', 'P'])
  assert.ok(button.y + button.h <= 340, `the button ends at ${button.y + button.h}`)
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
