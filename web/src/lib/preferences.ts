import type { StepId } from '@/components/product/flow'
import { isLevel, type Level } from '@/components/product/privacy-level'
import { createStore, isRecord } from './store'

/*
  Settings that belong to this device, not to an account, so they work without logging in:
  screen security (originals stay off screen unless held) and the privacy level new photos start on.
*/
export type Prefs = {
  screenSecurity: boolean
  level: Level
}

const DEFAULTS: Prefs = { screenSecurity: false, level: 'normal' }

const prefs = createStore<Prefs>('byp-prefs', DEFAULTS, (raw) =>
  isRecord(raw)
    ? {
        screenSecurity: raw.screenSecurity === true,
        level: typeof raw.level === 'string' && isLevel(raw.level) ? raw.level : 'normal',
      }
    : DEFAULTS,
)

export const readPrefs = prefs.read
export const setPrefs = (change: Partial<Prefs>) => prefs.write({ ...prefs.read(), ...change })
export const usePrefs = prefs.use

/* The level at a step. Every photo starts on the person's own, the one a link asks for or the one picked in Settings:
   a stronger one was only for the photo it was tried on. */
export const levelAt = (step: StepId, asked: string | null, now?: Level): Level =>
  step !== 'start' && now ? now : isLevel(asked) ? asked : readPrefs().level
