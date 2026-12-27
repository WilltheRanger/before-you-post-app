import type { Band } from '@/components/brand/band'
import type { FlowCtx } from '@/components/product/flow'
import { alike, inView, leftIn, MAX, yours, yoursLead, yoursTitle } from './outcome'
import { liveSteps } from './samples'

const ANSWER: Record<Band, string> = { block: 'your block', town: 'your town', far: 'far off' }

/*
  What a screen reader is told while a photo is worked on: each part of the work as it starts, then how it ended,
  in the words of the labels on the photo, or of the headline where there is no score. The parts of a sample with
  prepared answers take under a second each, so those are one message.
*/
export function spoken({ step, progress, sample, own, recorded, level }: Pick<FlowCtx, 'step' | 'progress' | 'sample' | 'own' | 'recorded' | 'level'>): string {
  const live = own ?? recorded
  const word = sample.mode === 'screenshot' ? 'screenshot' : 'photo'
  const whose = live ? 'The AI’s answer' : 'The prepared answer'
  const { before } = sample
  switch (step) {
    case 'consent':
      return level === 'max' && !own?.why ? MAX : '' // after a refusal the reason is said
    case 'scan':
      if (!live) return `Checking the ${word}`
      return liveSteps(live.clues.some((c) => !inView(c)), live.again)[Math.min(progress, 2)]
    case 'found':
      return before ? `${whose}: ${ANSWER[before]}` : ''
    case 'fixing':
      return `Fixing the ${word}`
    case 'result':
    case 'miss':
    case 'unscored': {
      if (sample.clues.some(yours)) return `${yoursTitle(sample.clues)}. ${yoursLead(sample.clues)}`
      const after = step === 'miss' && !own ? 'town' : sample.after
      if (after && alike(sample.clues)) return `Done. ${whose}: ${ANSWER[after]}.`
      if (after) return `Done. ${whose}: ${before ? `${ANSWER[before]} for the original, ` : ''}${ANSWER[after]} for the fixed ${word}.`
      if (step === 'miss') return `Done. This ${word} still gives the place away.`
      const left = leftIn(sample.clues)
      return `Done. ${left ? `${left} can still give the place away. ` : ''}This ${word} has no score.`
    }
    case 'unknown':
      return own?.demo ? 'Test run complete' : `${own?.why || 'The check didn’t finish.'} This ${word} hasn’t passed.`
    default:
      return ''
  }
}
