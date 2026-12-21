// Fictional street furniture. The background and camera stay fixed so
// the worker must tell the objects apart without text or metadata.
export function curb(ctx, kind) {
  const W = 960,
    H = 720
  ctx.canvas.width = W
  ctx.canvas.height = H
  const colour = (c) => (ctx.fillStyle = c)
  const rect = (x, y, w, h, c) => {
    colour(c)
    ctx.fillRect(x, y, w, h)
  }
  const poly = (p, c) => {
    colour(c)
    ctx.beginPath()
    p.forEach(([x, y]) => ctx.lineTo(x, y))
    ctx.closePath()
    ctx.fill()
  }
  const oval = (x, y, rx, ry, c) => {
    colour(c)
    ctx.beginPath()
    ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2)
    ctx.fill()
  }
  const ramp = (x, y, dx, dy, colours) => {
    const gr = ctx.createLinearGradient(x, y, x + dx, y + dy)
    colours.forEach((c, i) => gr.addColorStop(i / (colours.length - 1), c))
    return gr
  }
  const metal = (x, y, w, h) =>
    rect(x, y, w, h, ramp(x, y, w, 0, ['#404142', '#a9b0ad', '#838989', '#4b5358', '#303335']))
  rect(0, 0, W, H, ramp(0, 0, 0, H, ['#c1d6e3', '#eef0e1']))
  rect(0, 286, W, 148, ramp(0, 286, 0, 148, ['#8b945f', '#acb06a']))
  for (let x = -40; x < W; x += 68) {
    rect(x, 240, 67, 116, '#918273')
    rect(x, 240, 66, 114, ramp(x, 240, 0, 114, ['#cabb9e', '#9b886c']))
    rect(x, 239, 68, 3, '#ebdebe')
  }
  rect(0, 420, W, 142, ramp(0, 420, 0, 142, ['#dbd0b9', '#ccc2b1']))
  for (const x of [-50, 250, 550, 850])
    poly(
      [
        [x, 420],
        [x + 1, 420],
        [x * 1.35 - 142, 562],
        [x * 1.35 - 145, 562],
      ],
      '#ada897',
    )
  rect(0, 563, W, 32, ramp(0, 563, 0, 32, ['#9a948b', '#999389', '#67635d']))
  rect(0, 596, W, 124, ramp(0, 596, 0, 124, ['#636769', '#747577']))
  if (kind === 'bin') {
    oval(505, 486, 144, 19, 'rgba(33,32,27,.24)')
    oval(426, 466, 29, 33, '#242528')
    oval(550, 460, 27, 32, '#25272a')
    poly(
      [
        [368, 239],
        [548, 247],
        [536, 484],
        [394, 470],
      ],
      ramp(374, 263, 169, 0, ['#1e5a4a', '#367660', '#308165', '#2c7458', '#255b46']),
    )
    poly(
      [
        [548, 247],
        [589, 226],
        [568, 457],
        [536, 484],
      ],
      '#153e31',
    )
    for (const x of [392, 525])
      poly(
        [
          [x, 256],
          [x + 9, 256],
          [x + (x < 500 ? 24 : -2), 466],
          [x + (x < 500 ? 17 : -10), 466],
        ],
        '#205843',
      )
    poly(
      [
        [368, 239],
        [548, 247],
        [548, 268],
        [370, 260],
      ],
      '#163a2d',
    )
    poly(
      [
        [355, 220],
        [551, 229],
        [551, 251],
        [355, 241],
      ],
      '#236347',
    )
    poly(
      [
        [551, 229],
        [595, 215],
        [595, 235],
        [551, 251],
      ],
      '#153b2c',
    )
    poly(
      [
        [355, 220],
        [394, 205],
        [595, 215],
        [551, 232],
      ],
      ramp(350, 205, 240, 0, ['#428767', '#599973', '#428967']),
    )
    poly(
      [
        [366, 222],
        [552, 230],
        [552, 234],
        [366, 226],
      ],
      '#6eac87',
    )
    rect(420, 221, 62, 10, '#134031')
    rect(420, 220, 62, 3, '#438464')
    oval(557, 457, 21, 27, '#1f2526')
    oval(558, 457, 13, 18, '#383d3f')
    oval(558, 457, 5, 7, '#a6aaac')
  } else if (kind === 'meter') {
    oval(496, 484, 78, 9, 'rgba(32,27,32,.23)')
    metal(459, 232, 30, 258)
    metal(445, 194, 58, 93)
    oval(474, 281, 30, 13, '#494e50')
    oval(474, 166, 63, 69, ramp(410, 120, 120, 0, ['#484e52', '#edf0eb', '#a4a7a2', '#656a67', '#404548']))
    rect(415, 159, 118, 81, ramp(415, 130, 118, 0, ['#5c6060', '#c1c4be', '#747a78', '#515657']))
    oval(470, 163, 49, 52, '#424947')
    oval(470, 163, 44, 46, '#b3d1c6')
    rect(426, 160, 88, 40, '#353c39')
    rect(435, 167, 70, 18, '#969e85')
    rect(433, 207, 63, 12, '#2c3433')
    oval(476, 239, 15, 15, '#444')
    oval(476, 239, 10, 10, '#acaaa9')
  } else if (kind === 'mailbox') {
    oval(475, 493, 94, 11, '#ada18b')
    metal(468, 323, 38, 178)
    rect(426, 324, 139, 15, '#494c49')
    const blue = ramp(360, 180, 0, 150, ['#738b9c', '#395064', '#273846', '#1b2936'])
    oval(537, 231, 62, 65, blue)
    rect(389, 166, 148, 157, blue)
    rect(537, 231, 62, 92, '#25333b')
    oval(394, 231, 65, 65, '#202e38')
    rect(329, 231, 130, 92, '#202e38')
    oval(394, 232, 60, 60, '#4c5960')
    rect(334, 232, 120, 86, '#4c5960')
    rect(383, 171, 21, 26, '#9ca5a7')
    rect(505, 152, 10, 98, '#b23128')
    rect(505, 152, 55, 29, '#d74128')
    oval(509, 253, 11, 11, '#81251b')
  } else if (kind === 'parcel') {
    rect(387, 287, 166, 188, '#b69473')
    poly(
      [
        [553, 287],
        [604, 253],
        [604, 441],
        [553, 475],
      ],
      '#8d745e',
    )
    poly(
      [
        [387, 287],
        [439, 253],
        [604, 253],
        [553, 287],
      ],
      '#d7be9d',
    )
    rect(451, 287, 36, 57, '#d3b88b')
    poly(
      [
        [451, 287],
        [503, 253],
        [539, 253],
        [487, 287],
      ],
      '#e9cfaa',
    )
  }
}
