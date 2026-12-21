// Install the browser assets once, on our own origin. Never fetch a model
// from a third party while handling a photo. Keep each Pages file under 25 MiB.
import { createHash } from 'node:crypto'
import { mkdir, readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { join } from 'node:path'
import { setTimeout as pause } from 'node:timers/promises'
import { install } from './install.mjs'

const root = fileURLToPath(new URL('../public/models/', import.meta.url))
const stage = fileURLToPath(new URL('../.vite/assets/', import.meta.url))
const paddle = 'https://paddle-model-ecology.bj.bcebos.com/paddlex/official_inference_model/paddle3.0.0/'
const assets = [
  [
    ['det.tar'],
    paddle + 'PP-OCRv5_mobile_det_onnx_infer.tar',
    '781056046c9ed77a15c94681605db6a0f62317c2e9cce6931c71da2478d4bc30',
  ],
  [
    ['rec.tar'],
    paddle + 'PP-OCRv5_mobile_rec_onnx_infer.tar',
    'f7e792bc836f36e7ef895ad47c426d75b0b75b1650caa6d63fe9418441ffba8c',
  ],
  [
    ['fill.0', 'fill.1'],
    'https://huggingface.co/andraniksargsyan/migan/resolve/406830d0fa60666da0071c342ad2fbc8f30c5c64/migan_pipeline_v2.onnx',
    '6f1f3530a1a2324b19752018ce756088b07973cda8d7d890034ace5c8a48c40b',
  ],
]

const digest = (bytes) => createHash('sha256').update(bytes).digest('hex')

async function download(url, name) {
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(120000) })
      if (response.ok) return Buffer.from(await response.arrayBuffer())
      await response.body?.cancel()
      if (response.status < 500 && response.status !== 429) break
    } catch {
      // First-time model downloads can be interrupted. Do not retry a
      // completed file that failed its integrity check below.
    }
    if (attempt < 2) await pause(1000 * (attempt + 1))
  }
  throw new Error('Model download failed: ' + name)
}

await mkdir(root, { recursive: true })
for (const name of ['ort-wasm-simd-threaded.mjs', 'ort-wasm-simd-threaded.wasm', 'zxing_full.wasm']) {
  const module = name.startsWith('zxing') ? 'zxing-wasm/full/' : 'onnxruntime-web/'
  const bytes = await readFile(fileURLToPath(import.meta.resolve(module + name)))
  await install(join(root, name), bytes, stage)
}
await Promise.all(
  assets.map(async ([names, url, expected]) => {
    const files = names.map((name) => join(root, name))
    const cached = await Promise.all(files.map((path) => readFile(path).catch(() => Buffer.alloc(0))))
    if (cached.every((b) => b.length) && digest(Buffer.concat(cached)) === expected) return
    console.log('Preparing phone model', names[0])
    const data = await download(url, names[0])
    if (digest(data) !== expected) throw new Error('Model checksum mismatch: ' + names[0])
    const part = Math.ceil(data.length / files.length)
    for (const [i, file] of files.entries()) await install(file, data.subarray(i * part, (i + 1) * part), stage)
  }),
)

// Ship the licences with the static files, including projects whose npm
// packages omit them and the weights installed separately from npm.
const license = (name) => readFile(new URL('../node_modules/' + name + '/LICENSE', import.meta.url), 'utf8')
const mit = await license('zxing-wasm')
const notices = [
  'Before You Post • on-device photo tools',
  'PaddleOCR.js and PP-OCRv5 mobile models • PaddlePaddle Authors\nOpenCV.js and the TechStark distribution\nZXing-C++ (included in zxing-wasm)',
  'DINOv2 ViT-S/14 • Meta AI, Apache License 2.0 • https://github.com/facebookresearch/dinov2',
  'The town model adapts DINOv2 Small from https://huggingface.co/facebook/dinov2-small with fixed input positions, compressed weights, selected rows of its ImageNet classifier and a custom segmentation head.',
  await license('@techstark/opencv-js'),
  'exifr',
  await license('exifr'),
  'zxing-wasm',
  mit,
  'ONNX Runtime Web',
  mit.replace('Copyright (c) 2023 Ze-Zheng Wu', 'Copyright (c) Microsoft Corporation'),
  'MI-GAN v2 model weights',
  mit.replace('Copyright (c) 2023 Ze-Zheng Wu', 'Copyright (c) 2024 Picsart AI Research (PAIR)'),
  'Town detail graph • MobileNetV3 features trained with SAM 3 masks from TNauen/Sam3-ImageNet-Segmentations and public Open Images training data.',
  'Open Images annotations © Google LLC, CC BY 4.0 • https://storage.googleapis.com/openimages/web/factsfigures_v7.html • https://creativecommons.org/licenses/by/4.0/',
  'Training labels were filtered, resized and regrouped. See training/README.md for sources, changes and limits.',
]
await install(join(root, 'NOTICE.txt'), Buffer.from(notices.join('\n\n') + '\n'), stage)
