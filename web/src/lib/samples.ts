import type { Band } from '@/components/brand/band'

export type Rect = { x: number; y: number; w: number; h: number } // percent of the photo

export type Clue = {
  n: number
  type: string
  group: string
  rect?: Rect // absent for hidden data, which has no place in the picture
  fix: string
}

export type Sample = {
  id: 'porch' | 'pass' | 'screenshot'
  name: string
  mode: 'photo' | 'screenshot'
  aspect: string // CSS aspect-ratio
  slot: string // what the empty slot stands for (kept in data-slot, never shown)
  clues: Clue[]
  before: Band
  after: Band
}

export const SAMPLES: Sample[] = [
  {
    id: 'porch',
    name: 'Front porch',
    mode: 'photo',
    aspect: '4 / 5',
    slot: 'Photo, 4:5. A front porch at dusk with a brass house number by the door, a green street sign at the corner and a few towers on the skyline.',
    before: 'block',
    after: 'far',
    clues: [
      { n: 1, type: 'House number', group: 'Text', rect: { x: 60, y: 37, w: 15, h: 8 }, fix: 'Swapped for another number' },
      { n: 2, type: 'Street sign', group: 'Text', rect: { x: 8, y: 22, w: 30, h: 8 }, fix: 'Swapped for a street that isn’t near you' },
      { n: 3, type: 'Skyline', group: 'Landmarks', rect: { x: 34, y: 5, w: 60, h: 13 }, fix: 'Kept: it points to a city, not your block' },
      { n: 4, type: 'Location in the file', group: 'Hidden data', fix: 'Removed' },
    ],
  },
  {
    id: 'pass',
    name: 'Boarding pass',
    mode: 'photo',
    aspect: '4 / 5',
    slot: 'Photo, 4:5. A paper boarding pass on a café table, PDF417 barcode lower left, passenger name and booking code legible.',
    before: 'town',
    after: 'far',
    clues: [
      { n: 1, type: 'Barcode', group: 'Codes', rect: { x: 10, y: 60, w: 46, h: 18 }, fix: 'Redrawn with fake data' },
      { n: 2, type: 'Name and booking code', group: 'Text', rect: { x: 10, y: 30, w: 52, h: 10 }, fix: 'Swapped for stand-ins' },
      { n: 3, type: 'Location in the file', group: 'Hidden data', fix: 'Removed' },
    ],
  },
  {
    id: 'screenshot',
    name: 'Ride screenshot',
    mode: 'screenshot',
    aspect: '9 / 19.5',
    slot: 'Phone screenshot, 9:19.5. A ride app with a map of the pickup street, driver name and photo, and the pickup address.',
    before: 'block',
    after: 'far',
    clues: [
      { n: 1, type: 'Map', group: 'Map', rect: { x: 5, y: 8, w: 90, h: 46 }, fix: 'Replaced with a map of a decoy town' },
      { n: 2, type: 'Pickup address', group: 'Names and numbers', rect: { x: 8, y: 60, w: 70, h: 5 }, fix: 'Swapped for an address in the decoy town' },
      { n: 3, type: 'Driver name', group: 'Names and numbers', rect: { x: 8, y: 72, w: 44, h: 4 }, fix: 'Swapped for a stand-in name' },
      { n: 4, type: 'Driver photo', group: 'Photos inside', rect: { x: 74, y: 69.5, w: 16, h: 8 }, fix: 'Replaced with initials' },
    ],
  },
]

export const getSample = (id: string) => SAMPLES.find((s) => s.id === id) ?? SAMPLES[0]

export const SCAN_STEPS = [
  'Reading text',
  'Spotting signs and landmarks',
  'Asking an AI where this is',
  'Checking clues against the map',
]

export const FIX_STEPS = ['Removing hidden data', 'Filling in what gives you away', 'Attacking the fixed photo again']
