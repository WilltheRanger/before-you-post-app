# Town detail detector

The phone looks for five kinds of objects whose design or colour can give away a place. The network segments bins, mailboxes, parking meters, signs and traffic signals. It does not predict a town. A separate OCR pass handles readable lettering.

The worker checks the full frame and four overlapping crops. It only recolours connected regions that have support in the full view. In Max it can also fill a small object if the full frame alone identifies it. A closer view can help refine that outline. Traffic lights keep their shape.

## Model and data

[web/public/town.onnx](../web/public/town.onnx) is a 2.5 MiB ONNX graph (opset 17). Its input `image` is float32 RGB in [0,1] with shape (1,3,256,256). Its output `masks` is (1,6,64,64) with background first, then the five classes in the order above. The graph includes input normalization and softmax. The shipped SHA-256 digest is `b6d2b23a6b02e6b9eff4d31e1ddd71707b0d62047a563fe9b971fb907ac210c7`.

**Stage 1 learns the shapes.** The encoder uses early features from [MobileNetV3 Small](https://docs.pytorch.org/vision/main/models/generated/torchvision.models.mobilenet_v3_small.html), initialized from TorchVision's IMAGENET1K_V1 weights. The segmentation head learns from [Nauen et al.'s SAM 3 silhouettes](https://huggingface.co/datasets/TNauen/Sam3-ImageNet-Segmentations) for [OA-CutMix](https://doi.org/10.1007/978-3-032-38401-0_32). The fetcher reads only mask bytes from a pinned revision of the **training** split. SAM 3 never runs on the phone.

The trainer starts with 650 silhouettes per class. It keeps the largest connected component, filters empty and implausible shapes, removes duplicate silhouettes within a class, then partitions the remaining 3,184 masks before compositing. It uses 2,542 for training, 322 for development and 320 for a separate audit. Backgrounds are procedurally generated or come from disjoint groups of the app's fictional illustrations.

**Stage 2 adapts to street photos.** From the [Open Images training split](https://storage.googleapis.com/openimages/web/download_v7.html), the fetcher selects a deterministic subset of bins, signs, signals and comparison scenes such as buildings and vehicles. It checks the digest of the first 288 MiB of segmentation annotations, excludes labelled people and clothing and assigns each image to one split before downloading it. It rejects oversized photos and missing, implausible or misaligned masks. Only 256 × 256 RGB arrays and class labels are saved locally. Of 1,710 candidates, 1,676 passed these filters in our run. There were 1,345 training, 167 development and 164 review images with no duplicate IDs or pixel arrays. The review split was excluded from optimization and model selection.

Neither stage uses user photos, model guesses, private evaluation images or the sealed test sets.

## Reproduce

Run from the repository root with Python 3.11 and Node 24. The tests work offline after installing dependencies. The fetchers and first backbone load need internet access. Fetching training data transfers several hundred MiB. DuckDB uses its httpfs extension for the pinned public Parquet files. Generated masks, checkpoints and intermediate graphs stay in ignored directories.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r training/requirements.txt
python -m pytest -q training
python training/fetch_masks.py
python training/town.py --steps 6000 --device mps
python training/fetch_streets.py
python training/street.py --device mps
python training/evaluate.py --split dev --model out/adapted.onnx
python training/street.py --compare dev --output out/adapted.onnx
```

Use `--device cpu` or `--device cuda` on other hardware. The first stage uses seed 92426, batches of 12, weighted cross-entropy and AdamW. The selected checkpoint was step 3,300. Both second-stage runs start from that checkpoint with seed 13652 and six composites and six augmented photos per batch. The first uses weighted cross-entropy for 2,400 steps. The second adds a Dice loss, stronger geometric changes and occasional grayscale for 2,100 steps. We score development IoU every 100 steps, weighting the three photo classes at 70% and all five synthetic classes at 30%. The winning checkpoints were steps 2,300 and 1,700 respectively. We average their weights once to produce a single graph. Photo availability and floating point kernels can vary.

Review the development results before copying a candidate to `web/public/town.onnx`. To audit the shipped graph, run the following commands. Both use the same TypeScript component filter as the web worker through Node. Keep these splits out of threshold tuning.

```sh
python training/street.py --compare review --output web/public/town.onnx
python training/evaluate.py
```

## What was measured

Of the 164 review photos, 116 have annotated targets and 48 are comparison scenes. We score the largest annotated class by total area per photo. On the 64 × 64 grid it must occupy at least 11 cells and at most 14% of the image. This excluded 18 photos. A detection needs at least five matching cells and 25% coverage of that class.

| After the phone filter | First stage and previous filter | Shipped model and filter |
|---|---:|---:|
| Bins found | 5/21 | 10/21 |
| Signs found | 11/45 | 32/45 |
| Traffic signals found | 3/32 | 13/32 |
| All eligible photos with a detection | 19/98 | 55/98 |
| Comparison photos with any detection | 23/48 | 3/48 |

The baseline is the model and filter at `8779318` on this branch. A comparison photo lacks a target annotation and may still contain an unlabelled object. These counts measure detection before document exclusions, edit budgets and user choices. They cannot establish anonymity or the likelihood of a successful edit. Mailboxes and parking meters were evaluated only on composites.

On 384 fresh **synthetic** composites using held-out training masks, mean foreground intersection over union was 0.8610. After component filtering it was 0.7190, down from 0.7320 for the first stage. These are pixel statistics on the 64 × 64 mask grid.

| Class | Filtered IoU | Precision | Recall |
|---|---:|---:|---:|
| Bin | 0.7212 | 0.9754 | 0.7346 |
| Mailbox | 0.6156 | 0.9620 | 0.6309 |
| Parking meter | 0.6729 | 0.9483 | 0.6985 |
| Sign | 0.7864 | 0.9581 | 0.8144 |
| Traffic signal | 0.7991 | 0.9535 | 0.8316 |

Small, distant or partially hidden objects may survive. Similar silhouettes can trigger false edits. Shape labels do not establish whether any object uniquely identifies a town. Keep the before/after review and manual touch-up available.

## Use and licensing

This is a research prototype. The published SAM 3 mask card does not list a separate licence for the masks. Check permissions for the training data and pretrained weights before commercial distribution. No source masks or original photographs are bundled.

[Open Images](https://storage.googleapis.com/openimages/web/factsfigures_v7.html) annotations © Google LLC, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), were filtered, resized and grouped into the classes above. The project lists individual photos under [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/). Confirm each photographer's terms before reuse. See Kuznetsova et al., *The Open Images Dataset V4* (IJCV, 2020) and Benenson, Popov and Ferrari, *Large-scale interactive object segmentation with human annotators* (CVPR, 2019).

Training tools include PyTorch, TorchVision, HTTPX and NumPy (BSD-3-Clause), Pillow (HPND), OpenCV (Apache-2.0), DuckDB (MIT), ONNX (Apache-2.0), ONNX Runtime and pytest (MIT).
