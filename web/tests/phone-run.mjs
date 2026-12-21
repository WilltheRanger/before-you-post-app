// Playwright CLI run-code entry point. Use a fresh session opened at the
// local Vite origin. See docs/photo-fixer.md. No photo or reading is logged.
async (page) => {
  const origin = await page.evaluate(() => location.origin)
  if (!/^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin)) throw new Error('Open the local app first')
  const cases = [
    'town',
    'junction',
    'sky',
    'off',
    'amber',
    'mono',
    'night',
    'bin',
    'meter',
    'parcel',
    'mailbox',
    'paint',
    'crossing',
    'panel',
    'ticket',
    'qr',
    'large',
    'texture',
  ]
  const context = page.context()
  let external = 0,
    writes = 0,
    downloads = 0,
    errors = 0
  const request = (req) => {
    if (req.method() !== 'GET') writes++
    const url = req.url()
    if (/^https?:/.test(url) && !url.startsWith(origin + '/')) external++
    if (url.split('?')[0] === origin + '/town.onnx') downloads++
  }
  const error = () => errors++
  const failed = [],
    missed = []
  context.on('request', request)
  page.on('pageerror', error)
  try {
    for (const level of ['default', 'max']) {
      for (const name of cases) {
        const test = name + (level === 'max' ? '&max' : '')
        try {
          await page.goto(origin + '/tests/phone.html?mode=' + test)
          const status = page.locator('output').filter({ hasText: /^(PASS|FAIL)/ })
          await status.waitFor({ timeout: 75000 })
          if (!(await status.innerText()).startsWith('PASS')) failed.push(test)
          if (await status.getAttribute('data-missed')) missed.push(test)
        } catch {
          failed.push(test)
        }
      }
    }
  } finally {
    context.off('request', request)
    page.off('pageerror', error)
  }
  const report = { checks: cases.length * 2, failed, missed, errors, external, writes, downloads }
  if (failed.length || errors || external || writes) throw new Error(JSON.stringify(report))
  return report
}
