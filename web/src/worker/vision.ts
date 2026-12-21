import { PaddleOCR } from '@paddleocr/paddleocr-js'
import cv from '@techstark/opencv-js'
import * as ort from 'onnxruntime-web'
import { prepareZXingModule, readBarcodes } from 'zxing-wasm'
import { canvas, draw, read } from './canvas.ts'
import { bounds, classify, hard, unique, type Box, type Hit, type Point } from './regions.ts'
import { components, contextual, townWindows } from './town.ts'
import { inputSide } from './town-masks.ts'
import { townWeights } from './model-cache.ts'
import { crossing, recheckSide, sideReading } from './crossing.ts'
import { visualCodes } from './codes.ts'
import { withoutCommon } from './common.ts'

export const dummyCode = 'DEMO ONLY - LOCATION WITHHELD'
const whole: Box = [0, 0, 1, 1]
const tiles: Box[] = [
  [0, 0, 0.58, 0.58],
  [0.42, 0, 1, 0.58],
  [0, 0.42, 0.58, 1],
  [0.42, 0.42, 1, 1],
]

export async function loadVision(base: string) {
  const path = new URL('models/', base)
  if (path.origin !== location.origin) throw new Error('models')
  prepareZXingModule({ overrides: { locateFile: () => path.href + 'zxing_full.wasm' } })
  const runtime = {
    backend: 'wasm',
    numThreads: crossOriginIsolated ? Math.min(navigator.hardwareConcurrency || 1, 2) : 1,
    wasmPaths: path.href,
    proxy: false,
  }
  ort.env.wasm.wasmPaths = runtime.wasmPaths
  ort.env.wasm.numThreads = runtime.numThreads
  ort.env.logLevel = 'error'
  const reader = await PaddleOCR.create({
    textDetectionModelName: 'PP-OCRv5_mobile_det',
    textDetectionModelAsset: { url: path.href + 'det.tar' },
    textRecognitionModelName: 'PP-OCRv5_mobile_rec',
    textRecognitionModelAsset: { url: path.href + 'rec.tar' },
    textRecognitionBatchSize: 6,
    ortOptions: runtime,
    worker: false,
  })

  async function recognize(image: ImageData, [l, t, r, b]: Box, threshold = 0.43) {
    const input = cv.matFromArray(image.height, image.width, cv.CV_8UC4, image.data)
    try {
      const [result] = await reader.predict(input, {
        textDetLimitType: 'max',
        textDetLimitSideLen: 960,
        textDetBoxThresh: 0.48,
        textDetUnclipRatio: 1.55,
        textRecScoreThresh: threshold,
      })
      return result.items.flatMap(({ text, poly }): Hit[] => {
        if (!text.trim() || poly.length !== 4 || /^[A-Za-z\p{P}\p{S}]$/u.test(text.trim())) return []
        const quad: Point[] = poly.map(([x, y]) => [
          l + ((r - l) * x) / image.width,
          t + ((b - t) * y) / image.height,
        ])
        return [{ kind: classify(text), box: bounds(quad), quad, text: text.trim() }]
      })
    } finally {
      input.delete()
    }
  }

  // One worker handles a single original and at most one crop. Remember
  // only the view geometry to repeat the same read on the final JPEG.
  const views = new Map<string, Point[]>()
  async function scan(image: ImageData, zoom: boolean) {
    const { width: w, height: h } = image
    const codes = await readBarcodes(image, { tryHarder: true, maxNumberOfSymbols: 24 })
    const hits: Hit[] = codes.map(({ position: p, text, format }) => {
      const quad: Point[] = [p.topLeft, p.topRight, p.bottomRight, p.bottomLeft].map(({ x, y }) => [x / w, y / h])
      // Never retain barcode contents, even in the worker.
      return {
        kind: format === 'PDF417' ? 'boarding_pass' : 'qr_code',
        box: bounds(quad),
        quad,
        text: text === dummyCode ? dummyCode : undefined,
      }
    })
    hits.push(...(await recognize(image, whole)))
    if (zoom) {
      const src = draw(image)
      // Magnify overlapping tiles so a tiny sign is recognisable even after
      // the detector downsizes its input. Always include the entire frame too.
      const scale = Math.min(2, 960 / (0.58 * Math.max(w, h)))
      const tile = canvas(Math.round(w * 0.58 * scale), Math.round(h * 0.58 * scale))
      tile.imageSmoothingQuality = 'high'
      for (const box of tiles) {
        const [x, y] = box
        tile.drawImage(src.canvas, x * w, y * h, 0.58 * w, 0.58 * h, 0, 0, tile.canvas.width, tile.canvas.height)
        hits.push(...(await recognize(read(tile), box)))
      }
    }
    if (
      !codes.length &&
      (hits.length >= 6 || hits.some((h) => /boarding|flight|passenger|ticket|seat|gate/i.test(h.text ?? '')))
    )
      hits.push(...visualCodes(image))
    const lines = unique(withoutCommon(hits))
    const key = w + 'x' + h
    const known = views.get(key)
    if (known) {
      const more = withoutCommon(await recognize(straighten(image, known), whole))
      return unique([...lines, ...recheckSide(known, more)])
    }
    if (!codes.length && lines.length < 6) {
      const view = crossing(image, lines)
      if (view) {
        const words = withoutCommon(await recognize(straighten(image, view), whole, 0.65))
        const side = sideReading(view, words)
        if (side || words.some((r) => hard(r.kind))) {
          views.set(key, view)
          if (side) lines.push(side)
          else lines.push(...recheckSide(view, words))
        }
      }
    }
    return lines
  }

  async function town(image: ImageData) {
    const input = canvas(inputSide, inputSide)
    const { width: w, height: h } = image
    const src = draw(image).canvas
    input.imageSmoothingQuality = 'high'
    const graph = await townWeights(base, import.meta.env.TOWN_SHA256)
    const session = await ort.InferenceSession.create(graph, {
      executionProviders: ['wasm'],
    })
    const plane = inputSide ** 2,
      rgb = new Float32Array(3 * plane)
    async function predict([l, t, r, b]: Box) {
      input.drawImage(src, l * w, t * h, (r - l) * w, (b - t) * h, 0, 0, inputSide, inputSide)
      const pixels = read(input).data
      for (let j = 0; j < plane; j++) for (let k = 0; k < 3; k++) rgb[k * plane + j] = pixels[4 * j + k] / 255
      return session.run({ image: new ort.Tensor('float32', rgb, [1, 3, inputSide, inputSide]) })
    }
    function planeData(tensor: ort.Tensor, channels = 6) {
      if (tensor?.dims.join(',') !== `1,${channels},64,64` || !(tensor.data instanceof Float32Array))
        throw new Error('Invalid town model')
      return tensor.data
    }
    try {
      const result = await predict(whole)
      const first = planeData(result.masks)
      if (result.patch || result.local || result.scene || result.recognition) {
        if (result.scene?.dims.join(',') !== '1,5' || !(result.scene.data instanceof Float32Array))
          throw new Error('Invalid town model')
        const recognition =
          result.recognition && planeData(result.recognition, result.recognition.dims[1] === 5 ? 5 : 6)
        return contextual(
          first,
          planeData(result.patch),
          planeData(result.local),
          result.scene.data,
          recognition,
          rgb,
        )
      }
      if (!first.subarray(64 * 64).some((p) => p > 0.6)) return []
      const windows = []
      for (const box of townWindows) windows.push(planeData((await predict(box)).masks))
      return components(first, windows)
    } finally {
      await session.release()
    }
  }

  return { scan, town }
}
export type Vision = Awaited<ReturnType<typeof loadVision>>

// Invert the two axes of the sign. Stretch the foreshortened horizontal
// axis for recognition only. Edits always use the original pixels.
function straighten(image: ImageData, view: Point[]) {
  const [a, b, , d] = view.map(([x, y]) => [x * image.width, y * image.height])
  const ux = b[0] - a[0],
    uy = b[1] - a[1],
    vx = d[0] - a[0],
    vy = d[1] - a[1]
  const det = ux * vy - uy * vx
  const height = 96,
    width = Math.min(640, Math.max(96, Math.round((2.5 * height * det) / (vx * vx + vy * vy))))
  const ctx = canvas(width, height)
  ctx.imageSmoothingQuality = 'high'
  ctx.setTransform(
    (width * vy) / det,
    (-height * uy) / det,
    (-width * vx) / det,
    (height * ux) / det,
    (width * (vx * a[1] - vy * a[0])) / det,
    (height * (uy * a[0] - ux * a[1])) / det,
  )
  ctx.drawImage(draw(image).canvas, 0, 0)
  return read(ctx)
}
