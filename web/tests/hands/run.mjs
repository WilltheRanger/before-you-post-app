/*
  npm run hands [-- steps photo]: starts the site once, then tries every file here, or the ones named, three at a
  time, so that no more than three Chromes run at once. Everything it makes is in one folder, deleted at the end,
  also when it is stopped.
*/
import { spawn } from 'node:child_process'
import { mkdtempSync, readdirSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = fileURLToPath(new URL('.', import.meta.url))
const only = process.argv.slice(2)
const files = readdirSync(here).filter((f) => f.endsWith('.test.mjs') && (!only.length || only.some((name) => f.startsWith(name))))
const own = mkdtempSync(join(tmpdir(), 'hands-'))

/** The site from these files, set up as with a server: what it asks one is answered inside the page (server.mjs). */
async function serve() {
  process.env.VITE_API_BASE_URL = '/'
  const { createServer } = await import('vite')
  // files of its own, so that it doesn't get in the way of an `npm run dev`
  const vite = await createServer({ root: join(here, '../..'), cacheDir: join(own, 'site'), logLevel: 'error', server: { host: '127.0.0.1', port: 0, hmr: false, watch: null } })
  await vite.listen()
  const url = `http://127.0.0.1:${vite.httpServer.address().port}/`
  await vite.warmupRequest('/src/main.tsx')
  return { url, close: () => vite.close() }
}

const site = process.env.SITE ? { url: process.env.SITE, close: () => {} } : await serve()
const tests = spawn(process.execPath, ['--test', '--test-concurrency=3', ...files.map((f) => join(here, f))], { stdio: 'inherit', env: { ...process.env, SITE: site.url, HANDS: own } })
for (const stop of ['SIGINT', 'SIGTERM']) process.on(stop, () => tests.kill())
tests.on('exit', async (code) => {
  await site.close()
  rmSync(own, { recursive: true, force: true, maxRetries: 9, retryDelay: 200 })
  process.exit(files.length ? (code ?? 1) : 1)
})
