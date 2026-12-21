"""Train a phone head on public street photographs and SAM 3 composites."""

from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import torch
from context import Town, export, margin, objective, rank_margin
from evaluate import report
from fetch_streets import DATA, MORE
from street import OUTPUT, blend, example, groups
from town import ROOT, illustration_crops, masks, scene
from weak import UNKNOWN, comparisons, extras, rgb_only
from weak import read as read_weak

BATCH = 8
GRID = 28
CONTEXT_SEED = 51746
REFINE_SEED = 92347
ROBUST_SEED = 86178


def lights(image, rng):
    """Create out-of-focus lamps on a comparison image, before adding any foreground."""
    size = image.shape[0]
    dim = cv2.convertScaleAbs(image, alpha=rng.uniform(0.23, 0.68), beta=rng.uniform(0, 12))
    dark = cv2.GaussianBlur(dim, (11, 11), rng.uniform(0.9, 3.6))
    bulbs = np.zeros_like(dark)
    palette = np.array(
        [[255, 170, 49], [247, 236, 182], [255, 96, 27], [211, 221, 255], [218, 43, 22], [255, 246, 226]]
    )
    for _ in range(rng.integers(2, 6)):
        spacing = rng.uniform(0.025, 0.12) * size
        slope = rng.uniform(-0.35, 0.35)
        height = rng.uniform(0.12, 0.85) * size
        hue = palette[rng.integers(len(palette))]
        for x in np.arange(0, size, spacing):
            if rng.random() < 0.23:
                continue
            y = height + (x - size / 2) * slope + rng.normal(0, 0.025 * size)
            radius = max(1, round(rng.uniform(0.004, 0.025) * size))
            colour = tuple(map(int, hue * rng.uniform(0.54, 1.0)))
            cv2.circle(bulbs, (round(x), round(y)), radius, colour, -1, cv2.LINE_AA)
    bloom = cv2.GaussianBlur(bulbs, (21, 21), 5)
    sharp = cv2.GaussianBlur(bulbs, (5, 5), rng.uniform(0.4, 1.75))
    return cv2.add(dark, cv2.addWeighted(sharp, 0.91, bloom, 0.7, 0))


def insert_screen(x, rng, view=None):
    """Overlay a small reflective display without adding a town label."""
    # A display in front of the scene. Give strong contrast to the bezel and
    # miniature background, and distribute it across the frame in both orientations.
    width = int(rng.integers(38, 136))
    height = round(width * rng.uniform(0.46, 0.86))
    if rng.random() < 0.45:
        width, height = height, width
    radius = max(2, round(min(width, height) * 0.085))
    pad = max(2, round(min(width, height) * rng.uniform(0.045, 0.12)))
    outer = np.zeros((height, width), np.uint8)
    cv2.rectangle(outer, (radius, 0), (width - radius - 1, height - 1), 255, -1)
    cv2.rectangle(outer, (0, radius), (width - 1, height - radius - 1), 255, -1)
    for i in (radius, width - radius - 1):
        for j in (radius, height - radius - 1):
            cv2.circle(outer, (i, j), radius, 255, -1)
    patch = np.full((height, width, 3), int(rng.integers(4, 51)), np.uint8)
    light = int(rng.integers(100, 210))
    border = outer - cv2.erode(outer, np.ones((3, 3), "uint8"), borderType=cv2.BORDER_CONSTANT, borderValue=0)
    patch[border > 0] = light
    ix = pad if height > width else pad + max(1, width // 18)
    iy = pad if width > height else pad + max(1, height // 23)
    bg = cv2.resize(
        x if view is None else view, (width - 2 * ix, height - 2 * iy), interpolation=cv2.INTER_AREA
    )
    patch[iy : height - iy, ix : width - ix] = cv2.convertScaleAbs(
        bg, alpha=rng.uniform(0.55, 1.65), beta=int(rng.integers(-16, 15))
    )
    if rng.random() < 0.68:
        mid = (width - pad - 2, height // 2) if width > height else (width // 2, height - pad - 2)
        cv2.circle(patch, mid, max(1, pad // 2), (230, 230, 230), -1, cv2.LINE_AA)
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), rng.uniform(-26, 26), 1.0)
    matrix[0, 1] += rng.uniform(-0.12, 0.12)
    left, top = [int(rng.integers(-s // 4, 257 - 3 * s // 4)) for s in (width, height)]
    matrix[:, 2] += (left, top)
    canvas = cv2.warpAffine(patch, matrix, (256, 256), borderMode=cv2.BORDER_REPLICATE)
    alpha = cv2.warpAffine(outer, matrix, (256, 256))
    if rng.random() < 0.6:
        canvas = cv2.GaussianBlur(canvas, (3, 3), rng.uniform(0.5, 1.3))
        alpha = cv2.GaussianBlur(alpha, (3, 3), 0.6)
    alpha = alpha[:, :, None] / np.float32(255)
    return np.rint(x * (1 - alpha) + canvas * alpha).astype("uint8")


def view(x, y, rng):
    """Warp both arrays together, occasionally centring the crop on a distant object."""
    centre = np.array([127.5, 127.5])
    zoom = rng.uniform(0.60, 1.28)
    if rng.random() < 0.27 and y.any():
        rows, cols = np.where(y[::4, ::4])
        if rows.size:
            i = rng.integers(len(rows))
            centre = np.clip(np.array([4 * cols[i], 4 * rows[i]]), 32, 224)
            zoom = rng.uniform(1.1, 1.9)
    matrix = cv2.getRotationMatrix2D((0, 0), float(rng.uniform(-10, 10)), float(zoom))
    if rng.integers(2):
        matrix[0] *= -1
    matrix[0, :2] *= rng.uniform(0.74, 1.31)
    matrix[:, 2] += 127.5 - matrix[:, :2] @ centre + rng.uniform(-21, 21, 2)
    rgb = cv2.warpAffine(x, matrix, (256, 256), borderMode=cv2.BORDER_REFLECT_101)
    labels = cv2.warpAffine(y, matrix, (256, 256), flags=cv2.INTER_NEAREST, borderMode=cv2.BORDER_REFLECT_101)
    if rng.random() < 0.8:
        rgb = cv2.convertScaleAbs(rgb, alpha=float(rng.uniform(0.69, 1.28)), beta=float(rng.uniform(-18, 18)))
    if rng.random() < 0.14:
        rgb = cv2.GaussianBlur(rgb, (3, 3), float(rng.uniform(0.4, 1.4)))
    if rng.random() < 0.14:
        rgb = cv2.cvtColor(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
    return rgb, labels[2::4, 2::4]


def transfer(x, y, back, rng):
    """Practice small instances using close-ups and separate training backgrounds."""
    present = y > UNKNOWN
    if present.sum() < 0.09 * 256**2:
        return view(x, y, rng)
    rows, cols = np.where(present)
    t, l = rows.min(), cols.min()
    b, r = rows.max() + 1, cols.max() + 1
    h, w = b - t, r - l
    side = int(rng.integers(33, 118))
    nh, nw = (max(7, round(s * side / max(w, h))) for s in (h, w))
    rx, ry = rng.integers(0, 257 - nw), rng.integers(0, 257 - nh)
    fg = cv2.resize(x[t:b, l:r], (nw, nh), interpolation=cv2.INTER_AREA)
    truth = cv2.resize(y[t:b, l:r], (nw, nh), interpolation=cv2.INTER_NEAREST)
    alpha = cv2.resize(present[t:b, l:r].astype("float32"), (nw, nh), interpolation=cv2.INTER_AREA)
    bg, labels = back[0].copy(), back[1].copy()
    region = bg[ry : ry + nh, rx : rx + nw]
    alpha = alpha[:, :, None]
    region[:] = np.rint((1 - alpha) * region + alpha * fg).clip(0, 255).astype("uint8")
    target = labels[ry : ry + nh, rx : rx + nw]
    valid = truth > UNKNOWN
    target[valid] = truth[valid]
    return view(bg, labels, rng)


def development(scores, truth):
    """Checkpoint proxy only. Report final detections through the TypeScript filter."""
    counts = np.stack([(truth == i).sum((1, 2)) for i in range(1, 6)], axis=1)
    cls = counts.argmax(1) + 1
    size = counts.max(1)
    eligible = (size >= 11) & (size <= 0.14 * 4096)
    idx = np.arange(len(truth))
    valid = truth == cls[:, None, None]
    flat = scores[:, 1:].reshape(len(truth), 5, -1)
    peaks = np.partition(flat, -5, -1)[:, :, -5:].mean(2)
    background = peaks[size == 0].max(1)
    threshold = np.quantile(background, 0.975) if len(background) else 0
    overlap = ((scores[idx, cls] > 0.53) & valid).sum((1, 2))
    found = eligible & (peaks[idx, cls - 1] > threshold) & (overlap >= np.maximum(size * 0.25, 5))
    matrix = np.bincount((truth * 6 + scores.argmax(1)).ravel(), minlength=36).reshape(6, 6)
    return report(matrix)["iou"], found.sum() / max(1, eligible.sum())


def pixels(images, device):
    return torch.from_numpy(np.stack(images)).to(device).permute(0, 3, 1, 2).contiguous().float() / 255


def optimizer(head, steps, rates):
    local = head.local
    layers = [
        list(local.low.parameters()) + list(local.mid.parameters()),
        list(local.high.parameters()) + list(local.context.parameters()) + list(local.head.parameters()),
        [p for name, p in head.named_parameters() if not name.startswith("local.")],
    ]
    opt = torch.optim.AdamW(
        [{"params": params, "lr": rate} for params, rate in zip(layers, rates)], weight_decay=0.014
    )
    schedule = torch.optim.lr_scheduler.OneCycleLR(
        opt, max_lr=list(rates), total_steps=steps, pct_start=0.1, div_factor=4, cycle_momentum=False
    )
    return opt, schedule


class Development:
    """Cache frozen features for scoring. Only development inputs enter this cache."""

    @torch.inference_mode()
    def __init__(self, model, device, items):
        self.device = device
        self.truth = np.stack([y for _, y in items])
        self.batches = []
        for i in range(0, len(items), BATCH):
            rgb = [x for x, _ in items[i : i + BATCH]]
            features, cls = model.encoder(pixels(rgb, device).to(model.encoder.mean.dtype))
            self.batches.append((rgb, features.half().cpu(), cls.half().cpu()))

    @torch.inference_mode()
    def score(self, head):
        head.eval()
        result = []
        for rgb, f, cls in self.batches:
            scores = head(pixels(rgb, self.device), f.to(self.device).float(), cls.to(self.device).float())[0]
            result.append(scores.softmax(1).cpu().numpy())
        return development(np.concatenate(result), self.truth)


def validation(model, device, dev_masks):
    # Keep the original development group intact. Take every fifth additional
    # example within each class to bound peak memory on a laptop.
    files = [p for paths in groups(DATA, "dev", extra=False) for p in paths]
    files += [p for paths in groups(MORE, "dev", extra=True) for p in paths[::5]]
    street = [(x, y[2::4, 2::4]) for x, y in map(example, files)]
    rng = np.random.default_rng(4536)
    backgrounds = illustration_crops("dev")
    composites = [scene(dev_masks, backgrounds, rng) for _ in range(96)]
    return Development(model, device, street), Development(model, device, composites)


def pools():
    original = groups(DATA, "train", extra=False)
    extended = groups(MORE, "train", extra=True)
    return [a + b for a, b in zip(original, extended, strict=True)]


def batches(objects, refine, *, seed=None):
    """Sample the same four training groups in both stages. Never sample development files."""
    if seed is None:
        seed = REFINE_SEED if refine else CONTEXT_SEED
    rng = np.random.default_rng(seed)
    data = pools()
    read = lru_cache(maxsize=768 if refine else 896)(read_weak if refine else example)
    backgrounds = illustration_crops("train")
    hard = comparisons("train") if refine else []
    display = lru_cache(maxsize=220)(rgb_only)
    for i, path in enumerate(data[3][::26]):
        x = cv2.resize(read(path)[0], (512, 512))
        backgrounds.append(x)
        if refine and i % 3 == 0:
            backgrounds.append(lights(x, rng))
        if refine and i % 3 == 1:
            backgrounds.append(cv2.resize(insert_screen(read(path)[0], rng), (512, 512)))
    additional = extras() if refine else []

    def sample(group):
        return read(group[rng.integers(len(group))])

    def negative():
        if hard and rng.random() < 0.38:
            x = display(hard[rng.integers(len(hard))])
            y = np.zeros((256, 256), np.uint8)
        else:
            x, y = sample(data[3])
        if not y.any():
            if rng.random() < 0.20:
                x = lights(x, rng)
            if rng.random() < 0.33:
                x = insert_screen(x, rng, None if rng.random() < 0.6 else sample(data[3])[0])
        return view(x, y, rng)

    def batch(step):
        if not refine:
            items = [view(*sample(data[(step + i) % 4]), rng) for i in range(6)]
        else:
            items = [view(*sample(group), rng) for group in data[:3]]
            items.append(negative())
            if step % 4 == 0:
                items.append(view(*sample(data[(step // 4) % 3]), rng))
            elif step % 4 == 1:
                items.append(negative())
            else:
                items.append(scene(objects, backgrounds, rng))
            # Balance signs and signals with rarer bins and parking meters.
            index = (2, 1, 3, 2, 0, 3, 1, 2)[step % 8]
            x, y = sample(additional[index])
            if rng.random() < 0.70:
                items.append(transfer(x, y, sample(data[3]), rng))
            else:
                items.append(view(x, y, rng))
        items.extend(scene(objects, backgrounds, rng) for _ in range(2))
        return items

    return batch


def recompress(x, rng):
    """Model the resampling and JPEG loss of a shared photo."""
    size = int(rng.integers(131, 253))
    scaled = cv2.resize(x, (size, size), interpolation=cv2.INTER_AREA)
    quality = int(rng.integers(48, 95))
    ok, buf = cv2.imencode(".jpg", scaled[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("JPEG encoding failed")
    out = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    return cv2.resize(out, (256, 256), interpolation=cv2.INTER_LINEAR)[:, :, ::-1].copy()


def everyday(objects, seed):
    """Mix distant foregrounds and hard household negatives into the refinement stream."""
    regular = batches(objects, True, seed=seed + 1)
    rng = np.random.default_rng(seed)
    household = comparisons("train", household=True)
    small = []
    # A class-balanced stream of actual distant clues, independent of model predictions.
    for k, group in zip((1, 4, 5), pools()[:3], strict=True):
        small.append([p for p in group if 7 <= (example(p)[1][2::4, 2::4] == k).sum() <= 200])
    get = lru_cache(maxsize=208)(read_weak)
    display = lru_cache(maxsize=128)(rgb_only)

    def select(group):
        return group[rng.integers(len(group))]

    def natural(x, y):
        if rng.random() < 0.61:
            return view(x, y, rng)
        if rng.integers(2):
            x, y = x[:, ::-1], y[:, ::-1]
        if rng.random() < 0.5:
            x = cv2.convertScaleAbs(x, alpha=float(rng.uniform(0.8, 1.14)), beta=float(rng.uniform(-16, 18)))
        return np.ascontiguousarray(x), y[2::4, 2::4]

    def negative():
        rgb = display(select(household))
        return natural(rgb, np.zeros((256, 256), np.uint8))

    def batch(step):
        arr = regular(step)
        # Keep the first three annotated street photos and at least one SAM composite.
        i = step % 4
        if i:
            arr[3 if i == 1 else 4] = negative()
        if i != 1:
            idx = (step // 4 + i) % 3
            arr[6 if i else 4] = natural(*get(select(small[idx])))
        elif rng.random() < 0.33:
            arr[6] = negative()
        return [(recompress(x, rng) if rng.random() < 0.28 else x, y) for x, y in arr]

    return batch


def train(model, steps, device, checkpoint, *, refine=False, robust=False, save_step=None):
    if save_step is not None and not 0 < save_step <= steps:
        raise ValueError("Saved step must fall inside the training schedule")
    if robust:
        rates = (0.000011, 0.000051, 0.00030)
        weights = [1, 2.65, 2.8, 3.35, 2.2, 3.15]
    elif refine:
        rates = (0.000019, 0.000074, 0.00048)
        weights = [1, 2.65, 2.8, 3.1, 2.20, 3.25]
    else:
        rates = (0.000047, 0.00015, 0.00125)
        weights = [1, 2.7, 3.0, 3.0, 2.4, 3.5]
    opt, schedule = optimizer(model.head, steps, rates)
    objects, dev_masks, _ = masks(ROOT)
    batch = everyday(objects, ROBUST_SEED) if robust else batches(objects, refine)
    photos, samples = validation(model, device, dev_masks)
    ids = torch.arange(1, 6, device=device)
    weights = torch.tensor(weights, device=device)
    best = -1
    for step in range(1, steps + 1):
        model.head.train()
        images, targets = zip(*batch(step))
        y = torch.from_numpy(np.stack(targets)).to(device).long()
        opt.zero_grad(set_to_none=True)
        outputs = model(pixels(images, device))
        loss = objective(outputs, y, ids, weights, weak=refine or robust)
        if robust:
            loss = loss + rank_margin(outputs, y, ids)
        elif refine:
            loss = loss + margin(outputs, y, ids)
        loss.backward()
        if robust:
            torch.nn.utils.clip_grad_norm_(model.head.parameters(), 2.5, error_if_nonfinite=True)
        opt.step()
        schedule.step()
        if step == save_step:
            torch.save({k: v.cpu() for k, v in model.head.state_dict().items()}, checkpoint)
            break
        if step % 200 == 0 or step == steps:
            real, recall = photos.score(model.head)
            synthetic, _ = samples.score(model.head)
            weight = 0.43 if refine or robust else 0.45
            score = weight * real[[0, 3, 4]].mean() + 0.36 * recall + (0.64 - weight) * synthetic.mean()
            print("Step", step, "development score", round(score, 5), flush=True)
            if save_step is None and score > best:
                best = score
                torch.save({k: v.cpu() for k, v in model.head.state_dict().items()}, checkpoint)


def read_state(path: Path):
    return torch.load(path, map_location="cpu", weights_only=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", default="mps" if torch.backends.mps.is_available() else "cpu")
    parser.add_argument("--steps", type=int)
    parser.add_argument("--save-step", type=int, help="Replay a checkpoint using the full rate schedule")
    stage = parser.add_mutually_exclusive_group()
    stage.add_argument("--refine", type=Path, help="Start from this context head and add box supervision")
    stage.add_argument("--robust", type=Path, help="Adapt this refined head to small clues and recompression")
    parser.add_argument("--output", type=Path, default=OUTPUT / "context.onnx")
    parser.add_argument("--export-only", action="store_true")
    args = parser.parse_args()
    torch.manual_seed(ROBUST_SEED if args.robust else (REFINE_SEED if args.refine else CONTEXT_SEED))
    torch.set_num_threads(2 if args.robust else 3)
    cv2.setNumThreads(1)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    checkpoint = args.output.with_suffix(".pt")
    if not args.export_only:
        model = Town(OUTPUT, GRID)
        if args.refine or args.robust:
            model.head.load_state_dict(read_state(args.refine or args.robust))
        else:
            model.head.local.load_state_dict(
                blend(read_state(OUTPUT / "adapted.ce.pt"), read_state(OUTPUT / "adapted.dice.pt"))
            )
        model.to(args.device)
        if args.device != "cpu":
            model.encoder.half()
        train(
            model,
            args.steps or (2200 if args.robust else (3200 if args.refine else 3800)),
            args.device,
            checkpoint,
            refine=args.refine is not None,
            robust=args.robust is not None,
            save_step=args.save_step,
        )
        del model
    # Reopen the full precision source weights when exporting.
    model = Town(OUTPUT, GRID)
    model.head.load_state_dict(read_state(checkpoint))
    export(model, args.output)
