// Keep all three networks on the same WASM backend. ORT emits a warning for
// each unused Paddle converter constant. Keep errors visible on every session.
import { InferenceSession as Session } from 'onnxruntime-web/wasm'
export { env, Tensor } from 'onnxruntime-web/wasm'
export const InferenceSession = {
  create(source: Uint8Array | string, options: Session.SessionOptions = {}) {
    const config: Session.SessionOptions = { logSeverityLevel: 3, ...options }
    return typeof source === 'string' ? Session.create(source, config) : Session.create(source, config)
  },
}
