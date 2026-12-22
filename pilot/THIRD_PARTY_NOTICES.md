# Third-party notices

No source code from other projects is copied into this repository. These are installed or
downloaded separately, and only when the matching option is used.

| Project | Licence | Used for | How |
|---|---|---|---|
| [RapidOCR](https://github.com/RapidAI/RapidOCR) with PP-OCR models | Apache-2.0 | reading sign text | `fix` extra, and on the deployed server |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | MIT | running the models | `fix` extra, and on the deployed server |
| [ZXing-C++](https://github.com/zxing-cpp/zxing-cpp) | Apache-2.0 | finding barcodes and QR codes | `fix` extra, and on the deployed server |
| [open-image-models](https://github.com/ankandrew/open-image-models) | MIT | finding number plates | `fix` extra |
| [OpenCV](https://github.com/opencv/opencv-python) | Apache-2.0 (package MIT) | filling flat surfaces | `fix` and `eval` extras |
| [MI-GAN](https://github.com/Picsart-AI-Research/MI-GAN) ([weights](https://huggingface.co/andraniksargsyan/migan)) | MIT | filling textured surfaces | `scripts/fetch_models.py migan` |
| [LaMa](https://github.com/advimman/lama) ([ONNX port](https://huggingface.co/Carve/LaMa-ONNX)) | Apache-2.0 | filling textured surfaces | `scripts/fetch_models.py lama` |
| [pi-heif](https://pypi.org/project/pi-heif/) | BSD-3-Clause; bundles libheif and libde265, LGPL-3.0 | reading iPhone HEIC files | `heic` extra |
| [GeoCLIP](https://github.com/VicenteVivan/geo-clip) and [CLIP](https://github.com/openai/CLIP) | MIT | optional local attacker and bounded fine-detail adjustments | `geoclip` extra |
| [PyTorch](https://github.com/pytorch/pytorch), [TorchVision](https://github.com/pytorch/vision) and [Transformers](https://github.com/huggingface/transformers) | BSD-3-Clause, BSD-3-Clause and Apache-2.0 | GeoCLIP runtime | `geoclip` extra |

The optional Places index uses [Overture Maps data](https://overturemaps.org/attribution/).
Review the release and source-specific attribution terms for the chosen extract. No extract is bundled.
The optional Google Places, Maps and Gemini APIs are hosted services subject to their provider terms.

The phone build includes PaddleOCR.js and PP-OCRv5 (Apache-2.0), OpenCV.js (Apache-2.0),
ZXing-WASM (MIT, ZXing-C++ Apache-2.0), exifr (MIT), ONNX Runtime Web (MIT) and
[MI-GAN model weights](https://github.com/Picsart-AI-Research/MI-GAN/blob/main/LICENSE-WEIGHTS) (MIT).
The web build emits `models/NOTICE.txt`. The separately trained town graph is described in the
[model card](../training/README.md). The training tools also use HTTPX (BSD-3-Clause) to
read a subset of [Open Images](https://storage.googleapis.com/openimages/web/factsfigures_v7.html).
Google LLC licenses its annotations under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
We filtered and resized them and grouped the labels. The source photos have individual
rights holders. No photos or annotations ship in the repository.

**Don't swap pi-heif for pillow-heif.** pillow-heif's source is BSD, but its installable package
bundles x265 and is GPL-2.0. pi-heif is decode-only and no longer updated, so before a public
launch convert HEIC on the phone, as planned, or find a maintained decoder.

**To clear before any commercial use:**

- The SAM 3 training-mask dataset lists no separate mask licence. Review the training sources, individual Open Images photo licences and pretrained backbone.
- MI-GAN's weights are MIT, but were trained on the Places2 photo set, which has its own terms.
- open-image-models doesn't state a licence for its plate model weights. They use the YOLOv9 design,
  whose original code is GPL-3.0. Ask the author, or leave `plates` out of `BYP_FINDERS`.
