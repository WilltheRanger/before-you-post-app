# Has this been done before? (Dec 20 2026)

Short answer: in research papers yes, as a consumer app no.

## Attacks (how good AI is at geolocating photos)
- DoxBench, "Doxing via the Lens" (arxiv 2504.19373). 500 iPhone photos from California with EXIF GPS as ground truth. 11 models tested (o3, GPT 4o, Gemini 2.5 Pro, Claude Opus 4...). Over 99% state accuracy and over 91% metro accuracy. Up to 21x lower error than humans. Noise and prompt refusals did not work well as defenses. https://doxbench.github.io
- GEO-Detective (arxiv 2511.22441). LLM agent that finds location leaks.
- "VLMs as GeoGuessr Masters" (arxiv 2502.11163) and "Assessing Geolocation Capabilities" (arxiv 2508.19967).

## Defenses (closest to us)
- GeoCloak (arxiv 2610.20055). Closest to our idea. Agent finds clues with boxes (Gemini 2.5 Pro), then edits them: replace text, add decoy, replace or erase object, style transfer (Gemini image edit). Falls back to adversarial noise for big clues. Checks utility with CLIP similarity >= 0.85 and loops until the location guess fails, max 20 turns. City accuracy 41.2% -> 9.9%. About $0.32 and 8 minutes per image. Code: https://anonymous.4open.science/r/GeoCloak-7AA4
- GeoShield (arxiv 2508.03209). Adversarial pixel noise on CLIP surrogates, 8/255 budget. Beats other attacks on GPT 4o, Claude, Gemini. Code: github.com/thinwayliu/Geoshield
- Hiding in Plain Sight (arxiv 2609.21363). Diffusion based clue edits.
- Adversarial Road Trips (ECCV 2026, arxiv 2607.03277).

## Datasets and metrics to copy for our benchmark
- Im2GPS3k (about 3000 Flickr photos), Google Street View 1602 images, DoxBench 500.
- Accuracy at 1 / 25 / 200 / 750 / 2500 km, plus median distance error.
- Utility: CLIP similarity between original and edited photo.

## What we can claim as new
- Real consumer flow: scan, show clues, one click fix, then re attack to prove it worked.
- Metadata (GPS EXIF) plus visual clues in one score.
- Cheap and fast compared to GeoCloak's 8 minutes.
