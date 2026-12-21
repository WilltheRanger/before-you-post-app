"""Development controls for signal-like lights in compressed night scenes."""

import cv2
import numpy as np


def glare(image: np.ndarray, rng: np.random.Generator):
    """Darken a comparison photo, add lights and round-trip the scene through JPEG."""
    ambient = image.astype(np.float32) * rng.uniform(0.25, 0.7) + rng.uniform(1, 10)
    lamps = np.zeros_like(image)
    palette = [(253, 12, 0), (0, 255, 188), (255, 153, 0), (20, 201, 250)]
    # Paired tail lights, strings of bulbs, windows and individual lamps.
    mode = rng.integers(0, 4)
    for _ in range(rng.integers(1, 5)):
        x, y = map(int, rng.integers(3, 252, 2))
        r = int(rng.integers(2, 7))
        colour = palette[rng.integers(len(palette))]
        if mode == 0:
            for offset in (0, r * 9):
                cv2.ellipse(lamps, (x + offset, y), (2 * r, r), 0, 0, 360, palette[0], -1, cv2.LINE_AA)
        elif mode == 1:
            for i in range(8):
                cv2.circle(lamps, (x + r * 5 * i, y + 2 * i), r, colour, -1, cv2.LINE_AA)
        elif mode == 2:
            cv2.rectangle(lamps, (x, y), (x + r * 3, y + r * 3), colour, -1, cv2.LINE_AA)
        else:
            cv2.circle(lamps, (x, y), r, colour, -1, cv2.LINE_AA)
    bloom = cv2.GaussianBlur(lamps, (17, 17), 5) * 0.50
    result = (ambient + bloom + lamps).clip(0, 255).astype(np.uint8)

    # Scattered lights with a blown-out centre.
    spots = np.zeros_like(result)
    for _ in range(rng.integers(1, 5)):
        colour = [(254, 32, 8), (0, 245, 212), (245, 192, 154)][rng.integers(3)]
        pos = tuple(map(int, rng.integers(8, 248, 2)))
        r = int(rng.integers(3, 9))
        cv2.circle(spots, pos, r, colour, -1, cv2.LINE_AA)
        cv2.circle(spots, pos, max(1, r // 3), (255, 255, 241), -1, cv2.LINE_AA)
    bloom = cv2.GaussianBlur(spots, (15, 15), 4)
    soft = cv2.GaussianBlur(spots, (3, 3), 0.7)
    result = cv2.add(result, cv2.addWeighted(soft, 0.90, bloom, 0.38, 0))
    exposed = np.clip(rng.uniform(0.75, 1.04) * result, 0, 255).astype(np.uint8)
    quality = int(rng.integers(58, 96))
    ok, jpeg = cv2.imencode(".jpg", exposed[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("JPEG encoding failed")
    return cv2.imdecode(jpeg, cv2.IMREAD_COLOR)[:, :, ::-1].copy()
