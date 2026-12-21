import type { Preferences } from './repair.ts'
import type { Checks, Result } from './loop.ts'
import type { Live, Box, Change } from './regions.ts'

export type Start = {
  type: 'start'
  file: File
  adult: boolean
  camera: boolean
  base: string
  options: Preferences
}
export type Check = { type: 'check'; consent: boolean; editConsent: boolean; options: Checks }
export type Action = Check | { type: 'crop' } | { type: 'touchUp'; box: Box } | { type: 'undo' }
export type RequestMessage = Start | Action | { type: 'access'; value: Live | string | null }
export type Review = {
  type: 'result'
  jpeg: Blob
  width: number
  height: number
  changes: Change[]
  status: Result['state']
  band: Result['band']
  crop: Box | null
  neural: boolean
  cropped: boolean
  submitted: boolean
  canCheck: boolean
  canUndo: boolean
}
export type Message =
  | Review
  | { type: 'progress'; stage: number }
  | { type: 'access'; request: 'position' | 'token' }
  | { type: 'error'; reason: 'scene' | 'process' | 'size' | 'consent' }
  | { type: 'unchanged' }
