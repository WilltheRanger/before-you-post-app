import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { basename, join } from 'node:path'
import test from 'node:test'

// the tokens as globals.css sets them: all of them for light, then what dark changes
const css = readFileSync(new URL('../src/styles/globals.css', import.meta.url), 'utf8')
  .replace(/\r/g, '')
  .replace(/\/\*[^]*?\*\//g, '')
function tokens(selector) {
  const from = css.indexOf(`${selector} {`)
  assert.notEqual(from, -1, selector)
  return Object.fromEntries([...css.slice(from, css.indexOf('\n}', from)).matchAll(/(--[\w-]+):\s*([^;]+);/g)].map((m) => m.slice(1)))
}
const light = tokens(':root')
const dark = { ...light, ...tokens(":root[data-theme='dark'],\n.scheme-night"), ...tokens(":root[data-theme='dark']") }
const THEMES = Object.entries({ light, dark })

// a token, or a colour as it is, as red, green, blue and alpha
function colour(theme, name) {
  let value = name.startsWith('--') ? theme[name] : name
  while (value?.startsWith('var(')) value = theme[value.slice(4, -1)]
  const hex = /^#([\da-f]{2})([\da-f]{2})([\da-f]{2})$/i.exec(value)
  if (hex) return [...hex.slice(1).map((v) => parseInt(v, 16)), 1]
  const rgb = /^rgb\((\d+) (\d+) (\d+) \/ ([\d.]+)\)$/.exec(value)
  assert.ok(rgb, `${name} is ${value}`)
  return rgb.slice(1).map(Number)
}

// contrast as WCAG 2.2 defines it, of a colour laid over the one behind it
const linear = (v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4)
const luminance = ([r, g, b]) => 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)
const over = ([r, g, b, a], back) => [r, g, b].map((v, i) => v * a + back[i] * (1 - a))
function ratio(a, b) {
  const [dim, bright] = [luminance(a), luminance(b)].sort((x, y) => x - y)
  return (bright + 0.05) / (dim + 0.05)
}
function contrast(theme, top, under) {
  const back = colour(theme, under)
  return ratio(over(colour(theme, top), back), back)
}
function atLeast(least, pairs) {
  for (const [name, theme] of THEMES)
    for (const [top, ...surfaces] of pairs)
      for (const under of surfaces) {
        const got = contrast(theme, top, under)
        assert.ok(got >= least, `${top} on ${under}, ${name}: ${got.toFixed(2)}, needs ${least}`)
      }
}

test('words can be read on every surface that carries them', () => {
  atLeast(4.5, [
    ['--ink-1', '--page', '--card-surface', '--raised', '--sunken', '--panel-blue'],
    ['--ink-2', '--page', '--card-surface', '--raised', '--sunken', '--panel-blue'],
    ['--ink-3', '--page', '--card-surface', '--raised', '--pill-track'],
    ['--brand-ink', '--page', '--card-surface'],
    ['--danger-ink', '--page', '--card-surface'],
    ['#ffffff', '--brand', '--brand-hover', '--destructive'],
  ])
})

test("a field's outline and the focus ring can be seen on every surface", () => {
  atLeast(3, [
    ['--edge', '--page', '--card-surface', '--raised', '--panel-blue'],
    ['--focus', '--page', '--card-surface', '--raised', '--sunken', '--panel-blue', '--slot'],
  ])
})

test('the grain bands leave their words readable and the button the brightest thing', () => {
  const stops = THEMES.flatMap(([, theme]) => theme['--start-gradient'].match(/#[\da-f]{6}/gi))
  atLeast(5, ['#ffffff', '--dusk-ink', '--night-ink-1'].map((words) => [words, ...stops]))
  atLeast(1.5, [['--brand', ...stops]])
})

test("the menu bar's words can be read over black, and over white where it is dark", () => {
  const overDark = { ...light, ...tokens(":root:not([data-theme='dark']) .scheme-night") }
  for (const [theme, words, behind] of [[light, '--ink-1', '#000000'], [overDark, '--night-ink-1', '#ffffff']]) {
    const got = ratio(colour(theme, words), over(colour(theme, '--glass'), colour(theme, behind)))
    assert.ok(got >= 4.5, `${words} over ${behind}: ${got.toFixed(2)}, needs 4.5`)
  }
})

test('the results can be read on their band, which has the dark colours on a light page too', () => {
  for (const [name, { '--night': band }] of THEMES)
    for (const [least, tops] of [
      [4.5, ['--ink-1', '--ink-2']], // the words
      [3, ['--found', '--change']], // the dots
    ])
      for (const top of tops) {
        const got = contrast(dark, top, band)
        assert.ok(got >= least, `${top} on the band, ${name}: ${got.toFixed(2)}, needs ${least}`)
      }
})

const src = join(import.meta.dirname, '../src')
const source = (file) => readFileSync(join(src, file), 'utf8')

test('a focus ring takes --focus, because the accent is too dark for one in dark mode', () => {
  const files = readdirSync(src, { recursive: true }).filter((f) => f.endsWith('.tsx'))
  const without = files.flatMap((f) => {
    const rings = source(f).match(/focus-visible:shadow-\[[^\]]*\]/g) ?? []
    return rings.filter((ring) => !ring.includes('var(--focus)')).map(() => basename(f))
  })
  // these two lie on a fill of their own: the slider's white handle and the ink label "Hold to see original"
  assert.deepEqual(without.sort(), ['compare-handle.tsx', 'guard.tsx'])
})

test('the keyboard can be seen on what is already chosen', () => {
  // both have a shadow of their own once chosen, and it would lie over the ring
  assert.match(source('components/account/settings.tsx'), /focus-visible:data-\[state=checked\]:shadow-\[[^\]]*var\(--focus\)/)
  assert.match(source('components/account/saved.tsx'), /i\.id === item\.id\s*\? '[^']* focus-visible:shadow-\[[^\]]*var\(--focus\)/)
})

test("Windows' high contrast mode, which drops fills and shadows, still shows the controls", () => {
  const forced = css.split('@media (forced-colors: active)')[1] ?? ''
  for (const what of ['input', "[role='switch'] > span", "[aria-checked='true']", '[aria-current]', ':focus-visible'])
    assert.ok(forced.includes(`  ${what}`), `nothing for ${what}`)
})
