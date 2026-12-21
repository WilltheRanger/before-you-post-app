# Town detail detector

The phone looks for five kinds of objects whose design or colour can give away a place. The network segments bins, mailboxes, parking meters, signs and traffic signals. It does not predict a town. A separate OCR pass handles readable lettering. The worker accepts only connected, high-confidence regions, then changes their paint colour or, in Max, fills small objects. It preserves the shapes of traffic signals.

## Model and data

[web/public/town.onnx](../web/public/town.onnx) is a 2.5 MiB ONNX graph (opset 17). Its input `image` is float32 RGB in [0,1] with shape (1,3,256,256). Its output `masks` is (1,6,64,64) with background first, then the five classes in the order above. The graph includes input normalization and softmax.

The encoder uses early features from [MobileNetV3 Small](https://docs.pytorch.org/vision/main/models/generated/torchvision.models.mobilenet_v3_small.html), initialized from TorchVision's IMAGENET1K_V1 weights. The segmentation head learns from [Nauen et al.'s SAM 3 silhouettes](https://huggingface.co/datasets/TNauen/Sam3-ImageNet-Segmentations) for [OA-CutMix](https://doi.org/10.1007/978-3-032-38401-0_32). The fetcher reads only mask bytes from a pinned revision of the **training** split. It does not retrieve the source photographs or run SAM 3 on the phone.

The trainer starts with 650 silhouettes per class. It keeps the largest connected component, filters empty and implausible shapes, removes duplicate silhouettes within a class, then partitions the remaining 3,184 masks before compositing. It uses 2,542 for training, 322 for development and 320 for a separate audit. Backgrounds are procedurally generated or come from disjoint groups of the app's fictional illustrations. No user photos, evaluation screenshots, model guesses or sealed examples are involved.

## Reproduce

Run from the repository root with Python 3.11 and Node 24. The tests work offline after installing dependencies. Training also downloads the pretrained backbone once. The fetcher uses DuckDB's httpfs extension and the pinned public Parquet files. Generated masks, checkpoints and intermediate graphs stay in ignored directories.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r training/requirements.txt
python -m pytest -q training/test_town.py
python training/fetch_masks.py
python training/town.py --steps 6000 --device mps
python training/evaluate.py --split dev --model out/town.onnx
```

Use `--device cpu` or `--device cuda` on other hardware. The trainer uses seed 92426, a batch of 12, weighted cross-entropy and AdamW. It saves the best development checkpoint every 100 steps when the mean foreground IoU improves. The included run selected step 3,300. Floating point kernels may vary by device.

Review a candidate on development data before replacing the shipped graph. Check the graph that ships with `python training/evaluate.py`. This uses the audit split and runs the same TypeScript component filter as the web worker through Node. Do not tune thresholds against it.

## What was measured

On 384 fresh **synthetic** composites using held-out training masks, the graph's mean foreground intersection over union was 0.8483. After component filtering it was 0.7320. These are pixel statistics on the 64 × 64 mask grid, before the user’s chosen edit policy, document exclusions and area limits.

| Class | Filtered IoU | Precision | Recall |
|---|---:|---:|---:|
| Bin | 0.7666 | 0.9832 | 0.7768 |
| Mailbox | 0.6517 | 0.9826 | 0.6593 |
| Parking meter | 0.6403 | 0.9057 | 0.6860 |
| Sign | 0.8016 | 0.9654 | 0.8253 |
| Traffic signal | 0.8001 | 0.9598 | 0.8279 |

Real-world performance is unmeasured. Small, distant or partially hidden objects may survive. Similar silhouettes can trigger false edits. Shape labels do not establish whether any object uniquely identifies a town. Keep the before/after review and manual touch-up available.

## Use and licensing

This is a research prototype. The published SAM 3 mask card does not list a separate licence for the masks. Check permissions for the training data and pretrained weights before commercial distribution. No source masks or original photographs are bundled. Training tools include PyTorch and TorchVision (BSD-3-Clause), NumPy (BSD-3-Clause), Pillow (HPND), OpenCV (Apache-2.0), DuckDB (MIT), ONNX (Apache-2.0), ONNX Runtime and pytest (MIT).
