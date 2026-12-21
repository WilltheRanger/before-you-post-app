import { readFile } from 'node:fs/promises'

// Every clue kind the check server can name, read from its own list so the two can't drift apart.
const source = await readFile(new URL('../../pilot/byp/providers/base.py', import.meta.url), 'utf8')
const list = source.match(/^CLUE_KINDS = \(([\s\S]*?)^\)/m)[1]
export const serverKinds = [...list.matchAll(/^\s+"(\w+)"/gm)].map((m) => m[1])
