import { drawAnswer, type FixProgress, type FixResponse } from './api.ts'
import type { Sample } from './samples'

/*
  What our server answered about one of the samples, kept by pilot/scripts/live_test.py --record: every line
  in its order, and the photo it sent back. A sample with a recording plays it through the screens a photo of
  the person's own goes through, so they see what really happened to it without sending anything.
*/
type Result = { type: 'result' } & Omit<FixResponse, 'request_id' | 'photo'>

export type Recording = {
  on: string // the day it was made, as the screens say it
  lines: (FixProgress | Result)[]
  photo: string // the fixed photo
}

// Time to follow each line, in ms before it. The server itself takes about a minute.
const PAUSE = { found: 1800, checking: 1500, again: 1500, fixed: 650, result: 1300 }

/* Plays the lines one after the other. False when somebody left before the end. */
export async function play(
  { lines }: Recording,
  onProgress: (p: FixProgress) => void,
  signal: AbortSignal,
  wait = (ms: number) => new Promise((done) => setTimeout(done, ms)),
) {
  for (const line of lines) {
    await wait(PAUSE[line.type])
    if (signal.aborted) return false
    if (line.type !== 'result') onProgress(line)
  }
  return true
}

/* The sample as the server left it, read like an answer about anybody's photo: a pass has to add up here too. */
export function played(sample: Sample, { lines, photo }: Recording) {
  const result = lines.find((line) => line.type === 'result')!
  return drawAnswer({ ...sample, clues: [] }, result, photo, false)
}
