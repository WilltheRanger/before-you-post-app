"""Deploy the pilot check server to Modal.

    modal secret create byp-pilot GEMINI_API_KEY=... BYP_PROVIDERS=live \
        BYP_FINGERPRINT_SALT=$(openssl rand -hex 32) BYP_DAILY_SPEND_LIMIT_USD=5 \
        BYP_ALLOWED_ORIGINS=https://your-site.example,http://localhost:5173
    modal secret create byp-supabase SUPABASE_URL=https://<project>.supabase.co SUPABASE_SECRET_KEY=...
    modal serve modal_app.py      # temporary URL while you test
    modal deploy modal_app.py     # stable URL
    modal app rollover byp-pilot  # after a change to a secret alone, for which a deploy does nothing

The same address also serves the web app, so the link works on a phone (HTTPS, so the
location prompt shows). Build it first, pointed at its own address:

    (cd ../web && npm ci && VITE_API_BASE_URL=/ npm run build)

With the bot check on (TURNSTILE_SECRET), add VITE_TURNSTILE_SITE_KEY=... to that build, or it can't send a photo.

Capped at one container: the weekly photo limit and the day's budget live in Supabase, but the
per-device limit is in memory and holds per process, and it bounds cost (Modal's Starter plan has no budget cap).
"""

import os
from pathlib import Path

import modal

from byp.version import commit


def prepare_backbone():
    """Cache just the public CLIP files, at build time without any user inputs."""
    from huggingface_hub import snapshot_download

    snapshot_download(
        repo_id="openai/clip-vit-large-patch14",
        revision="32bd64288804d66eefd0ccbe215aa642df71cc41",
        allow_patterns=["*.json", "merges.txt", "model.safetensors"],
        local_dir="/opt/clip",
    )


# Deployment-time opt-in. Keep the checker and editor behind the same
# in-process gates, without another public endpoint or a second model copy.
gpu = "L4" if os.getenv("BYP_GEOCLIP_TRAP", "").lower() in {"1", "true", "on", "yes"} else None

WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
SPOT_TEST = Path(__file__).resolve().parent / "out" / "spot"  # made by eval/spot_the_edit.py; delete it to end the test

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(
        "fastapi>=0.115", "python-multipart>=0.0.9", "httpx>=0.27", "pillow>=10.4", "numpy>=1.26",
        "opencv-python-headless>=4.9",
        "pyarrow>=21",  # reads the open map files (byp/open_map.py)
        "pi-heif>=1.4",  # iPhone HEIC photos; LGPL decoder
    )
    # Our own sign reader (byp/fix/own_reader.py). Its models are inside the packages, so nothing is downloaded
    # when the server starts. To deploy without it: BYP_FINDERS= modal deploy modal_app.py
    .pip_install("rapidocr==3.10.1", "onnxruntime==1.32.0", "zxing-cpp==3.2.2")
    .env({"BYP_WEB_DIR": "/web", "BYP_SPOT_DIR": "/spot", "BYP_FINDERS": os.getenv("BYP_FINDERS", "text,barcodes")})
)

if gpu:
    image = (
        image.pip_install("geoclip==1.3.0", "torch==2.12.1", "torchvision==0.27.1", "transformers==5.24.1")
        .run_function(prepare_backbone)
        .env({"BYP_GEOCLIP_TRAP": "true", "BYP_CLIP_PATH": "/opt/clip", "HF_HUB_OFFLINE": "1"})
    )
# Last of what is built, because it changes with every commit.
image = image.env({"BYP_VERSION": commit()}).add_local_python_source("byp")
if WEB_DIST.is_dir():
    image = image.add_local_dir(WEB_DIST, "/web")
if SPOT_TEST.is_dir():
    if not (SPOT_TEST / "page").is_dir():
        raise SystemExit("The page in out/spot has the answers in it. First: python -m eval.spot_the_edit again out/spot")
    image = image.add_local_dir(SPOT_TEST, "/spot")


# An existing, owner-managed public extract only. This does not create a volume.
extract = os.getenv("BYP_OVERTURE_VOLUME")
volumes = {"/overture": modal.Volume.from_name(extract, create_if_missing=False)} if extract else {}

app = modal.App("byp-pilot")


@app.function(
    image=image,
    # byp-supabase holds SUPABASE_URL and SUPABASE_SECRET_KEY (weekly photo limit, counts and the day's budget).
    secrets=[modal.Secret.from_name("byp-pilot"), modal.Secret.from_name("byp-supabase")],
    gpu=gpu,
    volumes=volumes,
    # A 12-megapixel photo needs a few hundred MB while it is edited; the default request is 128 MB
    # and an eighth of a core. Billed only while the container is awake.
    cpu=1.0,
    memory=2048,
    min_containers=0,
    max_containers=1,
    scaledown_window=60 if gpu else None,
    # One fix is up to four rounds of plan, edit and check: usually under a minute, a few at worst.
    timeout=600,
)
# One container, many visitors. Without this it serves a single request at a time, so everyone else
# (even the page itself) waits while somebody's photo is being fixed.
@modal.concurrent(max_inputs=20)
@modal.asgi_app()
def web():
    from byp.app import app as api, log_to_stderr

    log_to_stderr()
    return api
