"""Deploy the pilot check server to Modal.

    modal secret create byp-pilot GEMINI_API_KEY=... BYP_PROVIDERS=live \
        BYP_FINGERPRINT_SALT=$(openssl rand -hex 32) BYP_DAILY_SPEND_LIMIT_USD=5 \
        BYP_ALLOWED_ORIGINS=https://your-site.example,http://localhost:5173
    modal secret create byp-supabase SUPABASE_URL=https://<project>.supabase.co SUPABASE_SECRET_KEY=...
    modal serve modal_app.py      # temporary URL while you test
    modal deploy modal_app.py     # stable URL

The same address also serves the web app, so the link works on a phone (HTTPS, so the
location prompt shows). Build it first, pointed at its own address:

    (cd ../web && npm ci && VITE_API_BASE_URL=/ npm run build)

Capped at one container: the weekly photo limit lives in Supabase, but the
per-device limit and spend guard are still in memory and hold per process, and it bounds cost (Modal's Starter plan has no budget cap).
"""

from pathlib import Path

import modal

WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(
        "fastapi>=0.115", "python-multipart>=0.0.9", "httpx>=0.27", "pillow>=10.4", "numpy>=1.26",
        "pi-heif>=1.4",  # iPhone HEIC photos; LGPL decoder
    )
    .env({"BYP_WEB_DIR": "/web"})
    .add_local_python_source("byp")
)
if WEB_DIST.is_dir():
    image = image.add_local_dir(WEB_DIST, "/web")

app = modal.App("byp-pilot")


@app.function(
    image=image,
    # byp-supabase holds SUPABASE_URL and SUPABASE_SECRET_KEY (weekly photo limit + counts).
    secrets=[modal.Secret.from_name("byp-pilot"), modal.Secret.from_name("byp-supabase")],
    max_containers=1,
    # One fix is a first check plus up to three rounds of plan, edit and re-check: 1 to 3 minutes.
    timeout=300,
)
@modal.asgi_app()
def web():
    from byp.app import create_app

    return create_app()
