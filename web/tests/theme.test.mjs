import assert from 'node:assert/strict'
import test from 'node:test'

// the page and the browser's storage, as far as the theme uses them
const html = { dataset: {} }
const bar = { setAttribute: (name, colour) => void (bar[name] = colour) }
globalThis.document = { documentElement: html, querySelector: () => bar }
const kept = new Map()
let reads = true
let writes = true
const unless = (works, run) => (...args) => {
  if (!works()) throw new Error('blocked')
  return run(...args)
}
Object.defineProperty(globalThis, 'localStorage', {
  configurable: true,
  value: {
    getItem: unless(() => reads, (key) => kept.get(key) ?? null),
    setItem: unless(() => writes, (key, value) => void kept.set(key, String(value))),
    removeItem: unless(() => writes, (key) => void kept.delete(key)),
  },
})

const { applyTheme } = await import('../src/lib/theme.ts')
const shown = () => html.dataset.theme ?? 'light'

test('the page opens light unless dark was picked on this device', () => {
  applyTheme()
  assert.equal(shown(), 'light')
  assert.equal(bar.content, '#F6F9FC')
  for (const old of ['system', 'DARK', '']) {
    kept.set('byp-theme', old)
    applyTheme()
    assert.equal(shown(), 'light', old)
  }
  kept.set('byp-theme', 'dark')
  applyTheme()
  assert.equal(shown(), 'dark')
  assert.equal(bar.content, '#0A2540')
  applyTheme('light')
  assert.equal(kept.has('byp-theme'), false)
})

test('with storage blocked the page opens light, and a picked theme holds for the visit', () => {
  reads = writes = false
  applyTheme()
  assert.equal(shown(), 'light')
  applyTheme('dark')
  // the next page that offers the switch reads the choice again
  applyTheme()
  assert.equal(shown(), 'dark')
  applyTheme('light')
  applyTheme()
  assert.equal(shown(), 'light')
})

test('a theme that storage would not keep holds too, until storage works again', () => {
  reads = true
  writes = false
  applyTheme('dark')
  applyTheme()
  assert.equal(shown(), 'dark')
  writes = true
  applyTheme('dark')
  assert.equal(kept.get('byp-theme'), 'dark')
  // another tab picked light
  kept.delete('byp-theme')
  applyTheme()
  assert.equal(shown(), 'light')
})
