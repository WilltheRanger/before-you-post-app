import assert from 'node:assert/strict'
import test from 'node:test'
import { components } from './render.mjs'

/*
  An iPhone 17 with the login sheet open, as measured: the page is laid out 714 px tall and stays that way under a
  keyboard. What changes is the part that can be seen: how tall it is, and how far Safari has moved the page for it.
  The sheet needs 366 px, and its field is 170 px down in it.
*/
async function phone(t) {
  const heard = new Map()
  const seen = {
    offsetTop: 0,
    height: 714,
    scale: 1,
    addEventListener: (type, then) => heard.set(type, then),
    removeEventListener: (type, then) => heard.get(type) === then && heard.delete(type),
  }
  const content = { scrollTop: 0 }
  const input = { getBoundingClientRect: () => ({ bottom: sheet.getBoundingClientRect().top + 170 + 48 - content.scrollTop }) }
  const sheet = {
    style: {
      setProperty(name, value) {
        this[name] = value
      },
    },
    lastElementChild: content,
    querySelector: () => input,
    get offsetHeight() {
      return Math.min(366, parseFloat(this.style.maxHeight) || 690)
    },
    get offsetTop() {
      return 714 - this.offsetHeight - (parseFloat(this.style.bottom) || 0)
    },
    getBoundingClientRect() {
      const top = this.offsetTop - seen.offsetTop
      return { top, bottom: top + this.offsetHeight }
    },
  }
  globalThis.window = { visualViewport: seen }
  t.after(() => delete globalThis.window)
  const { standOnKeyboard } = await (await components(t)).load('lib/above-keyboard.ts')
  const leave = standOnKeyboard(sheet)
  return {
    heard,
    leave,
    slides: () => sheet.style['--initial-transform'],
    /** the seen part changes; back comes where the sheet and its field are in it */
    after(change, event = 'resize') {
      Object.assign(seen, change)
      heard.get(event)()
      const { top, bottom } = sheet.getBoundingClientRect()
      return { top, bottom, field: input.getBoundingClientRect().bottom }
    },
  }
}

test('a sheet stands on the keyboard, however far the phone has moved the page', async (t) => {
  const { after, slides } = await phone(t)
  assert.deepEqual(after({ offsetTop: 152, height: 377 }), { top: 11, bottom: 377, field: 229 }) // the email field was tapped
  assert.equal(slides(), 'calc(100% + 185px)') // closed now, it slides all the way out
  assert.deepEqual(after({ offsetTop: 0, height: 404 }), { top: 38, bottom: 404, field: 256 }) // then the code, with its own keys
  assert.deepEqual(after({ offsetTop: 0, height: 714 }), { top: 348, bottom: 714, field: 566 }) // the keyboard was closed
  // and opened again. Safari has moved the page all the way by itself: the boxes used to be above the screen
  assert.deepEqual(after({ offsetTop: 310, height: 404 }), { top: 38, bottom: 404, field: 256 })
  assert.deepEqual(after({ offsetTop: 120 }, 'scroll'), { top: 38, bottom: 404, field: 256 })
  assert.equal(after({ offsetTop: 0, height: 713.6 }).bottom, 714) // no thin line of the page left under it
})

test('what has no room above the keyboard scrolls, but never the field that is typed into', async (t) => {
  const { after } = await phone(t)
  assert.deepEqual(after({ offsetTop: 0, height: 260 }), { top: 0, bottom: 260, field: 218 }) // from its title on
  assert.deepEqual(after({ offsetTop: 0, height: 150 }), { top: 0, bottom: 150, field: 138 }) // a phone on its side
  assert.deepEqual(after({ offsetTop: 0, height: 714 }).top, 348) // as tall as before
})

test('zooming into the page leaves the sheet where it is, and a closed one listens no more', async (t) => {
  const { after, leave, heard } = await phone(t)
  assert.equal(after({ scale: 2, offsetTop: 100, height: 357 }).bottom, 614) // as far down the page as before
  leave()
  assert.equal(heard.size, 0)
})

test('a browser that doesn’t tell which part is seen is left alone', async (t) => {
  await phone(t)
  globalThis.window = {}
  const { standOnKeyboard } = await (await components(t)).load('lib/above-keyboard.ts')
  assert.equal(standOnKeyboard({}), undefined)
})
