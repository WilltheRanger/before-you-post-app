# server: photo privacy checker backend

Scans a photo for location leaks (GPS EXIF, device and time metadata, visual clues),
scores the risk, and returns a cleaned copy with metadata stripped and clue regions
blurred, pixelated, or blacked out.

## Run
    pip install -r requirements.txt
    export ANTHROPIC_API_KEY=...        # or PRIVACY_MOCK=1 for offline mode
    uvicorn app.main:app --reload --port 8000

## Endpoints
- `GET /health`
- `POST /api/analyze` form fields: `file` (image), `use_ai` (bool, default true).
  Returns `metadata` (findings, gps), `vision` (clues with pixel `box`, location `guess`), `risk` (score 0 to 100, level).
- `POST /api/sanitize` form fields: `file`, `boxes` (JSON list of `[x1,y1,x2,y2]`), `method` (blur, pixelate, blackout), `strength`.
  Returns a JPEG with no metadata.

## Benchmark
Put geotagged photos (GPS still in EXIF) in a folder, then:

    python -m bench.run_benchmark photos/ --out results.csv --method blur

Prints accuracy at 1 / 25 / 200 / 750 / 2500 km before and after cleaning. Add `--mock` to test the pipeline without API calls.

## Tests
    pytest -q tests
