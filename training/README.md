# Town detail detector

A detector for five kinds of objects whose design or colour can give away a place. The network segments bins, mailboxes, parking meters, signs and traffic signals. It does not predict a town, and it does not read lettering.

**Not in the app today.** It ran on the phone until Dec 21, when the owner moved every fix to the server ([decisions](../docs/decisions.md)). The model, its filter and its tests stay here, ready to be a second pair of eyes for the server's clue finder. "The phone" and "the worker" below are where it ran when we measured it.

The worker uses one view of the full frame. It combines evidence from nearby pixels, the wider scene and the predicted object outline. Thin bridges between objects are cut before each shape has to pass its own checks. Older single-output graphs still use the four extra crops.

Some clues are worth pointing out even when the edge is too uncertain to edit. For a faint bin or small sign, the category has to lead across its outline and the local shape must support it. A distant traffic light needs a distinct scene response, a compact lit core, a highlight and some tonal variation in the original 256 × 256 input. This last check runs only when there are no detections and no resolved signal contour. These hints never enable a fill or tint.

Recolouring follows the original surface and fades inwards where a mask cuts across continuous paint. The worker preserves brightness and leaves lit signal colours alone. Max can remove a small, isolated object only with strong agreement and a plain background. A post, rail or repeated fine texture can rule out a fill. Signals always keep their shape. The worker can leave a detection for review without changing any pixels.

## Model and data

[town.onnx](town.onnx) is a 23.3 MiB ONNX graph (opset 17), up from 2.5 MiB. We store large weights as signed bytes with a scale per output channel. Activations stay in floating point. The graph includes normalization and runs once a photo.

| Tensor | Shape | Contents |
|---|---|---|
| `image` (input) | 1 × 3 × 256 × 256 | RGB float32 in [0,1] |
| `masks` | 1 × 6 × 64 × 64 | Combined segmentation |
| `patch` | 1 × 6 × 64 × 64 | Scene features only |
| `local` | 1 × 6 × 64 × 64 | Local shape model only |
| `scene` | 1 × 5 | Evidence for each class anywhere in the image |
| `recognition` | 1 × 6 × 64 × 64 | Five category hints and an overlap check for other containers |

The segmentation outputs start with background, followed by the five classes in the order above. The scene and recognition scores omit background. The shipped SHA-256 digest is `d502165aea11071122b03ffbd3f43d65a1fb9ec107a9ba0f7573bd11111f4f91`.

The [DINOv2 ImageNet classifier](https://github.com/facebookresearch/dinov2/blob/main/dinov2/hub/classifiers.py) supplies a second reading of the existing patch and scene features. Its bounded activations help distinguish mailboxes, meters and roadside objects. The last plane marks patches where a competing container beats a bin, provided that same category also wins across the photo. This lets a box and a bin coexist. The classifier supplies neither an edit mask nor a location estimate. Both sets of pretrained weights have pinned SHA-256 digests in [encoder.py](encoder.py).

**Stage 1 learns the shapes.** The encoder uses early features from [MobileNetV3 Small](https://docs.pytorch.org/vision/main/models/generated/torchvision.models.mobilenet_v3_small.html), initialized from TorchVision's IMAGENET1K_V1 weights. The segmentation head learns from [Nauen et al.'s SAM 3 silhouettes](https://huggingface.co/datasets/TNauen/Sam3-ImageNet-Segmentations) for [OA-CutMix](https://doi.org/10.1007/978-3-032-38401-0_32). The fetcher reads only mask bytes from a pinned revision of the **training** split. SAM 3 never runs on the phone.

The trainer starts with 650 silhouettes per class. It keeps the largest connected component, filters empty and implausible shapes, removes duplicate silhouettes within a class, then partitions the remaining 3,184 masks before compositing. It uses 2,542 for training, 322 for development and 320 for a separate audit. Backgrounds are procedurally generated or come from disjoint groups of the app's fictional illustrations.

**Stage 2 adapts to street photos.** From the [Open Images training split](https://storage.googleapis.com/openimages/web/download_v7.html), the fetcher selects a deterministic subset of bins, signs, signals and comparison scenes such as buildings and vehicles. It checks the digest of the first 288 MiB of segmentation annotations, excludes labelled people and clothing and assigns each image to one split before downloading it. It rejects oversized photos and missing, implausible or misaligned masks. Only 256 × 256 RGB arrays and class labels are saved locally. Of 1,710 candidates, 1,676 passed these filters in our run. There were 1,345 training, 167 development and 164 review images with no duplicate IDs or pixel arrays. The review split was excluded from optimization and model selection.

**Stage 3 adds context.** We read the complete Open Images segmentation file and exclude every original candidate before assigning a further 3,491 training, 741 development and 738 audit images. A frozen [DINOv2 Small](https://huggingface.co/facebook/dinov2-small) encoder supplies features from blocks 8 and 12 at 28 × 28 patches. The new head learns to combine them with the local model while retaining separate predictions. It also learns which object classes occur in the scene.

**Stage 4 adds missing instances and lookalikes.** Public training boxes supplement 1,008 photos and add 1,021 examples, including parking meters. We estimate foreground inside each box, ignore uncertain margins and give inferred foreground 40% weight. Measured masks always win. No box is used to change the evaluation masks. The model sees phones, cameras, displays, cups and clocks as well as simulated screens and lights.

**Stage 5 trains for distant details and shared copies.** We balance small bins, signs and signals covering 7 to 200 grid cells. We resample and JPEG-compress 28% of the inputs at 131 to 252 pixels and qualities 48 to 94. An additional loss rewards high peaks inside measured masks and penalises strong responses on empty frames. It ignores uncertain boxes. Alongside the 435 training and 90 development screen and household lookalikes from stage 4, a new group covers boxes, flowerpots, suitcases, barrels, cabinets, fire hydrants and backpacks (680 train, 139 development).

**Independent checks.** From the same public training split, we reserve 1,410 photos with human class labels for development and audit. We count absence only when every relevant label was explicitly rejected. Another 406 photos have human-marked foreground points. We measure coverage at those points and leave every unmarked pixel out of that measure. Neither group enters the training batches. The preflight checks all 10,827 public photos for repeated IDs and identical arrays. It also checks for near duplicates across groups, including horizontal reflections.

No stage uses user photos, location guesses, private evaluation images or the sealed test sets.

## Reproduce

Run from the repository root with Python 3.11 and Node 24. Run `npm ci` in `training/` first: the filter in `filter/` is TypeScript that Node runs as it is, and `npm test` there checks it and the graph without Python. Tests run offline after setup. Data preparation transfers several GiB. The fetchers verify large public annotation files as they stream them. DuckDB uses its httpfs extension for the pinned Parquet files. Generated masks, checkpoints and intermediate graphs stay in ignored directories.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r training/requirements.txt
python -m pytest -q training
python training/fetch_masks.py
python training/town.py --steps 6000 --device mps --output out/shapes.onnx
python training/fetch_streets.py
python training/street.py --device mps --checkpoint out/shapes.pt
python training/fetch_streets.py --extra
python training/fetch_boxes.py --points
python training/weak.py --points
python training/train_context.py --device mps --save-step 3600
python training/train_context.py --device mps --refine out/context.pt --save-step 3000 --output out/refined.onnx
python training/train_context.py --device mps --robust out/refined.pt --save-step 600 --output out/robust.onnx
python training/evaluate.py --wasm --split dev --model out/robust.onnx
python training/street.py --compare dev --paint --output out/robust.onnx
python training/street.py --compare extra-dev --paint --output out/robust.onnx
python training/street.py --compare lookalikes --paint --output out/robust.onnx
python training/street.py --compare household --paint --output out/robust.onnx
python training/street.py --compare glare --paint --output out/robust.onnx
python training/street.py --compare dev --messaging --wasm --output out/robust.onnx
python training/street.py --compare extra-dev --messaging --wasm --output out/robust.onnx
python training/verified.py --split dev --wasm --model out/robust.onnx
python training/points.py --wasm --model out/robust.onnx
```

Use `--device cpu` or `--device cuda` on other hardware. The first stage uses seed 92426, batches of 12, weighted cross-entropy and AdamW. The selected checkpoint was step 3,300. Both second-stage runs start from that checkpoint with seed 13652 and six composites and six augmented photos per batch. The first uses weighted cross-entropy for 2,400 steps. The second adds a Dice loss, stronger geometric changes and occasional grayscale for 2,100 steps. We score development IoU every 100 steps, weighting the three photo classes at 70% and all five synthetic classes at 30%. The winning checkpoints were steps 2,300 and 1,700 respectively. We average their weights once to produce a single graph. Photo availability and floating point kernels can vary.

Stages 3, 4 and 5 each use batches of eight, seeds 51746, 92347 and 86178, and learning rate schedules of 3,800, 3,200 and 2,200 steps respectively. Use `--save-step` to stop at the selected step within the original schedule. Shortening the schedule changes the training run. With the head and pinned encoder already on disk, `python training/train_context.py --export-only --output out/robust.onnx` rebuilds the graph.

The development comparisons above run the graph in WebAssembly and the TypeScript filter through Node. The `--messaging` option mirrors each development photo, shrinks it to 192 pixels and saves a quality 65 JPEG before restoring the normal input size. We reflect predictions back to the original grid so the eligible set stays identical.

The `glare` comparison takes development photos without target masks, including household objects and screen lookalikes. It adds simulated tail lights, illuminated windows or bulbs, changes exposure and runs a JPEG round trip. The same seed recreates each scene. This stress test reuses the same controls and does not increase the number of independent photos.

With `--paint`, the benchmark runs the same recolouring code and 25% budget as the worker. It counts review-only detections separately from masks that actually caused edits. It also measures changes at full input resolution, before any subsequent JPEG encoding. A sharp transition is a new jump of at least 12 in a colour channel across neighbours that originally differed by at most 6 in every channel. The benchmark omits OCR, document exclusions and neural filling. Max fill counts are proposals only.

Review development results before copying a candidate to `training/town.onnx`. Freeze the graph and filter before running these audit commands. Keep these splits out of model selection and threshold tuning.

```sh
python training/street.py --compare review --paint --output training/town.onnx
python training/street.py --compare extra-audit --paint --output training/town.onnx
python training/evaluate.py --wasm --split audit --model training/town.onnx
python training/verified.py --split audit --wasm --model training/town.onnx
```

## What was measured

The baseline is the model and phone logic from the merge of pull request 15 (Dec 20). We ran both versions using ONNX Runtime WebAssembly and the corresponding TypeScript filter. The new graph, thresholds, masks and paint logic were frozen before running the audits, in the commit "Review faint bins, tiny signs and unresolved lamps without editing" (Dec 20). Only development data informed the model and filter. The angled text reader is a separate OCR feature and gets no credit here.

### Street photos

The original review contains 116 photos with labelled targets and 48 comparison photos. The second audit has 258 with targets and 480 comparisons. For each target photo we score the class with the most labelled area. On the 64 × 64 grid it must occupy 11 cells to 14% of the frame. This excludes 18 and 83 photos respectively. A hit requires the right class on at least five cells and at least 25% of its labelled area. A comparison flag means the phone reported any object. These photos have no target annotation, but could contain an unlabelled object.

| Measure | Review before | Review now | Second audit before | Second audit now |
|---|---:|---:|---:|---:|
| Bins found | 10/21 | 19/21 | 13/18 | 16/18 |
| Signs found | 32/45 | 42/45 | 85/119 | 112/119 |
| Traffic signals found | 13/32 | 26/32 | 14/38 | 34/38 |
| **Eligible targets found** | **55/98** | **87/98** | **112/175** | **162/175** |
| **Comparison photos flagged** | **3/48** | **0/48** | **29/480** | **15/480** |
| Target matched by a recoloured mask | 42/98 | 70/98 | 92/175 | 135/175 |
| Comparison photos recoloured | 2/48 | 0/48 | 27/480 | 12/480 |
| Mask pixel precision across all photos | 57.3% | 56.8% | 73.5% | 88.7% |
| Sharp transitions added by recolouring | 5,019 | 0 | 16,024 | 0 |
| Largest change in any RGB channel | 179 | 38 | 230 | 38 |
| Largest absolute luma change on a 0–255 scale | 4.465 | 0.495 | 4.465 | 0.495 |
| Max fill proposals | 11 | 0 | 41 | 1 |

The unfiltered graph found 93/98 and 171/175, but also flagged 4/48 and 67/480. The phone uses the filtered results. A correct detection can be review-only, and recolouring a mask does not guarantee that the object has lost its identifying details. We measured regional changes on 256 × 256 images. The transition count cannot establish how noticeable the edit will be to a viewer.

### Human labels

In 686 separate audit photos, each example here is a photo and a class explicitly marked present or absent. A photo can contribute to multiple rows. These results include objects of **all sizes**, including tiny, obscured and very large objects. A hit requires the right class anywhere in the image. This test measures recognition and false alerts, without checking the shape or making edits.

| Class | Present, found before | Present, found now | Absent, flagged before | Absent, flagged now |
|---|---:|---:|---:|---:|
| Bin | 1/50 | 13/50 | 7/42 | 5/42 |
| Mailbox | 2/50 | 18/50 | 1/48 | 1/48 |
| Parking meter | 0/25 | 21/25 | 0/66 | **2/66** |
| Sign | 15/50 | 19/50 | 4/17 | **7/17** |
| Traffic signal | 5/50 | 19/50 | 38/311 | 33/311 |
| Total | 23/225 | 90/225 | 50/484 | 48/484 |

Overall false alerts fell slightly. Sign and meter false alerts increased, and the sign comparison is small. The 0/48 result in the street review does not imply a zero false positive rate.

### Development checks

| Case | Targets before → now | Comparison flags before → now | Comparison edits before → now |
|---|---:|---:|---:|
| Original development | 58 → 96 of 96 | 1 → 0 of 48 | 0 → 0 of 48 |
| Extra development | 129 → 190 of 197 | 23 → 12 of 480 | 22 → 9 of 480 |
| Screens and other lookalikes | — | 20 → 0 of 90 | 17 → 0 of 90 |
| Household objects | — | 30 → 1 of 139 | 26 → 0 of 139 |
| Simulated glare on the same comparisons | — | 266 → 46 of 757 | 258 → 22 of 757 |
| Compressed original development | 44 → 85 of 96 | 0 → 0 of 48 | — |
| Compressed extra development | 105 → 179 of 197 | 14 → 12 of 480 | — |

On the 724 development photos with explicit human labels, hits rose from 26 to 98 of 226 present classes. Alerts fell from 59 to 43 of 520 absent classes. The 406 photos with point labels contain 419 photo-class pairs. The right class appeared in 150 pairs (previously 41) and covered at least one marked point in 106 (previously 26). Overall coverage rose from 37 to 158 of 688 marked pixels. These checks include objects outside the eligible size range of the street review.

### Synthetic masks

On 384 synthetic composites with held-out SAM 3 training silhouettes, mean foreground intersection over union rose from 0.8610 to 0.9091 before filtering and from 0.7190 to 0.8278 after filtering. The phone flagged 0 of 80 empty composites. These are synthetic results on a 64 × 64 grid.

| Class | Filtered IoU | Pixel precision | Pixel recall |
|---|---:|---:|---:|
| Bin | 0.8645 | 0.9705 | 0.8878 |
| Mailbox | 0.7734 | 0.9753 | 0.7889 |
| Parking meter | 0.7599 | 0.9662 | 0.7806 |
| Sign | 0.8452 | 0.9595 | 0.8765 |
| Traffic signal | 0.8960 | 0.9628 | 0.9281 |

A class or shape label does not establish whether the object uniquely identifies a town.

## Use and licensing

This is a research prototype. The published SAM 3 mask card does not list a separate licence for the masks. Check permissions for the training data and pretrained weights before commercial distribution. No source masks or original photographs are bundled.

[Open Images](https://storage.googleapis.com/openimages/web/factsfigures_v7.html) annotations © Google LLC, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), were filtered, resized and grouped into the classes above. The project lists individual photos under [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/). Confirm each photographer's terms before reuse. See Kuznetsova et al., *The Open Images Dataset V4* (IJCV, 2020) and Benenson, Popov and Ferrari, *Large-scale interactive object segmentation with human annotators* (CVPR, 2019).

[DINOv2](https://github.com/facebookresearch/dinov2) is under Apache-2.0. We adapt the patch positions, select classifier rows, compress its weights and train the segmentation heads. The Apache licence and attribution are in [NOTICE.txt](NOTICE.txt). Training tools include PyTorch, TorchVision, HTTPX and NumPy (BSD-3-Clause), Pillow (HPND), OpenCV, [safetensors](https://github.com/huggingface/safetensors) and ONNX (Apache-2.0), DuckDB, ONNX Runtime and pytest (MIT).
