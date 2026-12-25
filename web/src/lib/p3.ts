/*
  Pixels in Display P3, as iPhones save them, turned into sRGB. Only Firefox needs it: it takes them for sRGB
  whatever ImageData says (so far in every version, unless a hidden setting is on).
*/
const LIGHT = Float32Array.from({ length: 256 }, (_, v) => (v > 10 ? ((v / 255 + 0.055) / 1.055) ** 2.4 : v / 3294.6))
const value = (light: number) => 255 * (light > 0.0031308 ? 1.055 * light ** (1 / 2.4) - 0.055 : 12.92 * light)

export function toSrgb(pixels: Uint8ClampedArray) {
  for (let i = 0; i < pixels.length; i += 4) {
    const r = LIGHT[pixels[i]]
    const g = LIGHT[pixels[i + 1]]
    const b = LIGHT[pixels[i + 2]]
    pixels[i] = value(1.2249 * r - 0.2249 * g)
    pixels[i + 1] = value(1.0421 * g - 0.0421 * r)
    pixels[i + 2] = value(1.0983 * b - 0.0786 * g - 0.0196 * r)
  }
}
