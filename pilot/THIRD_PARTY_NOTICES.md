# Third-party notices

No source code from other projects is copied into this repository. These are installed or
downloaded separately, and only when the matching option is used.

| Project | Licence | Used for | How |
|---|---|---|---|
| [RapidOCR](https://github.com/RapidAI/RapidOCR) with PP-OCR models | Apache-2.0 | reading sign text | `fix` extra |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | MIT | running the models | `fix` extra |
| [ZXing-C++](https://github.com/zxing-cpp/zxing-cpp) | Apache-2.0 | finding barcodes and QR codes | `fix` extra |
| [open-image-models](https://github.com/ankandrew/open-image-models) | MIT | finding number plates | `fix` extra |
| [OpenCV](https://github.com/opencv/opencv-python) | Apache-2.0 (package MIT) | filling flat surfaces | `fix` and `eval` extras |
| [MI-GAN](https://github.com/Picsart-AI-Research/MI-GAN) ([weights](https://huggingface.co/andraniksargsyan/migan)) | MIT | filling textured surfaces | `scripts/fetch_models.py migan` |
| [LaMa](https://github.com/advimman/lama) ([ONNX port](https://huggingface.co/Carve/LaMa-ONNX)) | Apache-2.0 | filling textured surfaces | `scripts/fetch_models.py lama` |
| [pi-heif](https://pypi.org/project/pi-heif/) | BSD-3-Clause; bundles libheif and libde265, LGPL-3.0 | reading iPhone HEIC files | `heic` extra |
| [GeoCLIP](https://github.com/VicenteVivan/geo-clip) | MIT | local attacker in the eval, and optionally before Gemini | `geoclip` extra |

**Don't swap pi-heif for pillow-heif.** pillow-heif's source is BSD, but its installable package
bundles x265 and is GPL-2.0. pi-heif is decode-only and no longer updated, so before a public
launch convert HEIC on the phone, as planned, or find a maintained decoder.

**To clear before any commercial use:**

- MI-GAN's weights are MIT, but were trained on the Places2 photo set, which has its own terms.
- open-image-models doesn't state a licence for its plate model weights. They use the YOLOv9 design,
  whose original code is GPL-3.0. Ask the author, or leave `plates` out of `BYP_FINDERS`.
