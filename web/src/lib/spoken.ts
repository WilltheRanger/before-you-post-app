import type { Band } from '@/components/brand/band'
import type { FlowCtx } from '@/components/product/flow'
import { leftIn } from './outcome'
import { AGAIN, LIVE_STEPS } from './samples'

const ANSWER: Record<Band, string> = { block: 'your block', town: 'your town', far: 'far off' }

/*
  What a screen reader is told while a photo is worked on: each part of the work as it starts, then how it ended,
  in the words of the labels on the photo, or of the headline where there is no score. The parts of a sample with
  prepared answers take under a second each, so those are one message.
*/
export function spoken({ step, progress, sample, own, recorded }: Pick<FlowCtx, 'step' | 'progress' | 'sample' | 'own' | 'recorded'>): string {
  const live = own ?? recorded
  const word = sample.mode === 'screenshot' ? 'screenshot' : 'photo'
  const { before } = sample
  switch (step) {
    case 'scan':
      if (!live) return `Checking the ${word}`
      return live.again ? AGAIN : LIVE_STEPS[Math.min(progress, LIVE_STEPS.length - 1)]
    case 'found':
      return before ? `The AI’s answer: ${ANSWER[before]}` : ''
    case 'fixing':
      return `Fixing the ${word}`
    case 'result':
    case 'miss':
    case 'unscored': {
      const after = step === 'miss' && !own ? 'town' : sample.after
      if (after) return `Done. The AI’s answer: ${before ? `${ANSWER[before]} for the original, ` : ''}${ANSWER[after]} for the fixed ${word}.`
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
