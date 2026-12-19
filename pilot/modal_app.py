"""Deploy the pilot check server to Modal.

    modal secret create byp-pilot GEMINI_API_KEY=... BYP_PROVIDERS=live \
        BYP_FINGERPRINT_SALT=$(openssl rand -hex 32) BYP_DAILY_SPEND_LIMIT_USD=5
    modal serve modal_app.py      # temporary URL while you test
    modal deploy modal_app.py     # stable URL

Capped at one container: the in-memory limits and spend guard hold per
process, and it bounds cost (Modal's Starter plan has no budget cap).
"""

import modal

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("fastapi>=0.115", "python-multipart>=0.0.9", "httpx>=0.27", "pillow>=10.4", "numpy>=1.26")
    .add_local_python_source("byp")
)

app = modal.App("byp-pilot")


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("byp-pilot")],
    max_containers=1,
    timeout=120,
)
@modal.asgi_app()
def web():
    from byp.app import create_app

    return create_app()
