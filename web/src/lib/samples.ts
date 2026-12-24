import type { Band } from '@/components/brand/band'
import porchPhoto from '@/assets/photos/porch.webp'
import passPhoto from '@/assets/photos/pass.webp'
import passFixedPhoto from '@/assets/photos/pass-fixed.webp'
import porchAnswer from '@/assets/recordings/porch.json'
import porchAnswerPhoto from '@/assets/recordings/porch.webp'
import type { Recording } from './recording'

// percent of the photo; r turns the box (degrees) around its centre, for text on a tilted page
// r: turn in degrees; b: where the number badge sits (default top left), to keep badges off the text and apart
// b: where the number badge sits. 'out' is just past the right edge, clear of the text a thin box holds.
export type Rect = { x: number; y: number; w: number; h: number; r?: number; b?: 'tl' | 'tr' | 'bl' | 'br' | 'l' | 'r' | 'out' | 'out-top' }

export type Clue = {
  n: number
  type: string
  group: string
  rect?: Rect // absent for hidden data, which has no place in the picture
  fix: string
  changed?: boolean // while the server works on a photo: this one has been swapped
  still?: boolean // it was swapped, and the last attack still pointed at it
  key?: number // which one of an answer's clues it is, whatever number the list gives it
}

export type Sample = {
  id: 'porch' | 'pass' | 'screenshot' | 'upload' // upload: the user's own photo, checked live (api.ts)
  name: string
  mode: 'photo' | 'screenshot'
  aspect: string // CSS aspect-ratio
  size?: [number, number] // the photo's pixels; samples are 928 by 1152
  slot: string // what the photo shows; also its alt text
  hint: string // what an AI reads in it, under its name in the phone start's list
  photo?: { original: string; fixed: string } // sample photos: AI-made, fictional places and people
  screen?: 'ride' // the ride sample is a screenshot drawn in code (ride-screen.tsx), not a photo
  clues: Clue[]
  // how close an AI got, before and after the fix; an upload has them once the server says
  before?: Band
  after?: Band
  full?: Sample // the answer as it came, where the person has put some of its clues back since (put-back.ts)
  // What our server really answered about it, which the app then plays, and whose photo the landing page draws.
  // A sample without one has prepared answers, the ones above.
  recording?: Recording
}
type Example = Sample & Required<Pick<Sample, 'before' | 'after'>>

export const SAMPLES: Example[] = [
  {
    id: 'porch',
    name: 'Front porch',
    hint: 'House number, street signs, skyline',
    mode: 'photo',
    aspect: '4 / 5',
    slot: 'A front porch at dusk with a house number by the door, two green street signs at the corner and a few towers on the skyline',
    photo: { original: porchPhoto, fixed: porchAnswerPhoto },
    before: 'town',
    after: 'far',
    clues: [
      { n: 1, type: 'House number', group: 'Text', rect: { x: 70.6, y: 47.4, w: 8.9, h: 4.2 }, fix: 'Another number' },
      { n: 2, type: 'Street sign', group: 'Text', rect: { x: 2, y: 20.2, w: 36.2, h: 7.9 }, fix: 'Another street name' },
      // the small blade under the main sign: with it, the two names give away the corner
      { n: 3, type: 'Cross street', group: 'Text', rect: { x: 16.9, y: 27.3, w: 5.7, h: 6.7, b: 'r' }, fix: 'Another street name' },
      { n: 4, type: 'Skyline', group: 'Landmarks', rect: { x: 26, y: 44.8, w: 16.6, h: 6.9 }, fix: 'Trees' },
      { n: 5, type: 'Location in the file', group: 'Hidden data', fix: 'Removed' },
    ],
    recording: { ...(porchAnswer as unknown as Pick<Recording, 'on' | 'lines'>), photo: porchAnswerPhoto },
  },
  {
    id: 'pass',
    name: 'Boarding pass',
    hint: 'Name, route, booking code, barcode',
    mode: 'photo',
    aspect: '4 / 5',
    slot: 'A paper boarding pass next to a coffee on a café table, with the passenger name, the route, the booking code and a barcode legible',
    photo: { original: passPhoto, fixed: passFixedPhoto },
    before: 'town',
    after: 'far',
    clues: [
      { n: 1, type: 'Barcode', group: 'Codes', rect: { x: 11.5, y: 65, w: 31.8, h: 10.2, r: 25.2, b: 'l' }, fix: 'Redrawn with fake data' },
      { n: 2, type: 'Passenger name', group: 'Text', rect: { x: 34, y: 44, w: 15.7, h: 2.7, r: 16.5, b: 'out' }, fix: 'A stand-in name' },
      { n: 3, type: 'Flight route', group: 'Text', rect: { x: 32.8, y: 48.7, w: 22.4, h: 5.3, r: 16.5, b: 'out' }, fix: 'A route far from you' },
      // the flight number and date together look up the real route, so they change with it; the
      // two sit on a line flatter than the page's print (13.5°), which keeps the box off FLIGHT:
      { n: 4, type: 'Flight and date', group: 'Text', rect: { x: 25.9, y: 54.3, w: 29.1, h: 2.9, r: 13.5, b: 'out' }, fix: 'A made-up flight' },
      { n: 5, type: 'Booking code', group: 'Text', rect: { x: 32.7, y: 63.4, w: 11.1, h: 3, r: 17.5, b: 'out' }, fix: 'A stand-in code' },
      { n: 6, type: 'Location in the file', group: 'Hidden data', fix: 'Removed' },
    ],
  },
  {
    id: 'screenshot',
    name: 'Ride screenshot',
    hint: 'Map, pickup address, driver, plate',
    mode: 'screenshot',
    aspect: '390 / 844',
    screen: 'ride',
    slot: 'Phone screenshot, 9:19.5. A ride app with a map of the pickup street, driver name and photo, and the pickup address.',
    before: 'block',
    after: 'far',
    clues: [
      // rects measured on the drawn screenshot (ride-screen.tsx, 390 × 844); the address box also fits
      // the fixed version's longer address, and the badges sit past the ends of the card's lines
      { n: 1, type: 'Map', group: 'Map', rect: { x: 3.1, y: 7.3, w: 93.8, h: 44.6 }, fix: 'A map of a decoy town' },
      { n: 2, type: 'Pickup address', group: 'Names and numbers', rect: { x: 19.5, y: 72, w: 42, h: 3.4, b: 'out' }, fix: 'An address in the decoy town' },
      { n: 3, type: 'Driver name', group: 'Names and numbers', rect: { x: 21.5, y: 77.2, w: 19.4, h: 3.4, b: 'out-top' }, fix: 'A stand-in name' },
      { n: 4, type: 'Car plate', group: 'Names and numbers', rect: { x: 42, y: 80.2, w: 18.6, h: 3.1, b: 'out' }, fix: 'A stand-in plate' },
      { n: 5, type: 'Driver photo', group: 'Photos inside', rect: { x: 5.4, y: 77.2, w: 13.8, h: 6.4 }, fix: 'Replaced with initials' },
    ],
  },
]

export const getSample = (id: string) => SAMPLES.find((s) => s.id === id) ?? SAMPLES[0]

export const SCAN_STEPS = [
  'Reading text',
  'Spotting signs and landmarks',
  'Judging if the clues can be searched',
  'Checking clues against the map',
]

// the person's own photo: what the server says it is doing, as it says it (api.ts, FixProgress)
export const LIVE_STEPS = ['Finding what gives you away', 'Swapping each clue', 'Checking the fixed photo again']
// the last step's name while the server swaps what that attack still found
const AGAIN = 'Swapping what still showed'
// with nothing to swap, the photo is checked as it came, and that is the rest of the wait
const AS_IT_IS = 'Checking the photo as it is'
/** The names, once the server has said whether there is something to `swap`. */
export const liveSteps = (swap: boolean, again?: boolean) => [
  LIVE_STEPS[0],
  swap ? LIVE_STEPS[1] : AS_IT_IS,
  again ? AGAIN : swap ? LIVE_STEPS[2] : AS_IT_IS,
]
// how many seconds each step usually takes, which is the pace its bar moves at until the server says it is done
export const LIVE_USUAL = [12, 28, 8]

export const FIX_STEPS = ['Removing hidden data', 'Filling in what gives you away', 'Checking the fixed photo again']
