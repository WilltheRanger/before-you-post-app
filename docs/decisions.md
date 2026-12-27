# Decisions

What is settled, so nobody (human or agent) reopens it by accident. The build plan is the full
record; this is the short list. Newest first within each section.

## Settled

### Scope and schedule

- **Nothing is cut for time** (owner, Dec 19). Days run long instead. Don't propose scope tiers or
  cut lines.
- **Feature freeze Thu Dec 24, 6:00 PM.** Submit by 8:00 PM Sat Dec 26 (real deadline 9:00 AM PT
  Sun Dec 27).
- **What is older than the opening is said openly.** The pilot of Dec 19 and 20 was meant to stay on its own branch,
  as a reference. With the owner's OK it went into `main` on Dec 20 instead, and the
  [README](../README.md#what-was-built-when) lists what was there before building opened.
- **Adults-only users** (owner, Dec 15); no student build. The step before a photo is sent says "For ages 18
  and over", and agreeing covers it. It used to have a box to tick, which hid the privacy level on a phone;
  the owner took the box out (Dec 22). Creating an account still asks.

### Models

- **Gemini 4 models are OK for the hackathon** (owner, Dec 20). Still send `store=false`, and turn
  request-level caching off for users' photos where an API offers it.
- **Gemini Decision 2 is the scorer** (owner, Dec 15). GLiDE and OpenAI Decisions were planned as a second and a third,
  and neither is built. What isn't Google's in the check is our own reader for signs and codes (below).
- **Gemini Decisions is the attack in the app; no model guesses a location** (owner, Dec 21:
  "just say if it's searchable from the clues or not"). A fast model (`BYP_SPOT_MODEL`, Flash) only
  boxes and reads the clues; Decision 2 answers "searchable from these clues?" (to the town, and
  to the exact street or building) alongside its town and street picks and the checklist, and
  `rules.decide_searchable` sets the band. The guess-the-location attacker (`BYP_ATTACK_MODE=flash`)
  and the tool-using searcher run in the offline eval only. `gemini-helium` is used as the
  attacker **for tests only**, through `BYP_ATTACK_MODEL` (owner, Dec 20).
- **The AIs that test us offline** never run in the app.
- Decision 2's cutoffs come from its own outputs on pilot photos, never carried over from
  Decision 1.

### Cost

- **No image edit for nothing** (review, Dec 21). One costs ten times what any other call does. So the plain
  signs in the copy only the check sees are painted by our own code, a part of the scene is repainted once
  more at most, and at Normal a photo that already passes and has nothing in it that must go (a sign, a plate,
  a code, an ornament, a tower) goes back as it came. The grid is judged without the clues that get an edit of
  their own, or a ninth of the photo is repainted for a hill that is changing anyway (review, Dec 22).
- **Normal keeps the view** (owner, Dec 22: "on normal it removed the whole hill and all"). Signs, plates, codes,
  road paint, pylons with their wires and small things change. A hill, trees, a house or a landmark that takes up
  more than 3% of the photo (`BYP_EDIT_MAX_SCENE`) stays, and with a hill, trees or a landmark like that in the
  photo, so do all its other trees, hills and houses: one palm of three changed hides nothing. Where they are all
  small they change in the second round, if the photo doesn't pass with them (owner, Dec 21) or, for a photo
  without a score, if the check still finds something. With another mountain in it, it's another photo, and that is
  for people to choose: Strong and Max change everything at once.
- **The answer names what was left in** (owner's example, Dec 22), also where the check got nowhere with it: another
  AI may get further. If the check does find the place, that is a fail, and the app says the view did it and offers
  Strong.
- **No picture is painted for nothing** (owner, Dec 23). Normal keeps the view, so where the view gives the town away
  Normal can't win. Before it paints parts of the scene in another round, Decision 2 is shown a copy with all of them
  covered, for 0.03 cents and without a place. If it can still find the town, only what can be read changes. Strong
  changes the scene in two rounds instead of three: of 15 test photos 11 got a third, and none of those passed.
- **One photo can't eat the day's money** (review, Dec 21): no further round once it has cost 40 cents at
  Normal, 60 at Strong or 80 at Max. It goes back with the last check's verdict, never as a pass.
- **The image model thinks as little as it can** (owner, Dec 22). Left to itself it thought for up to 11,000
  tokens over one picture, which made it cost 12 cents instead of 4 and look no better.
- **A saving that could show stays off until the photos have been compared** (review, Dec 21). Signs that are far
  apart share one picture since they were (Dec 22). All looks in one request are gone: they missed half the small
  signs. A cheaper clue finder waits. See [what a photo costs](../pilot/README.md#what-a-photo-costs).
- **The benchmark asks at half the price** (review, Dec 22) and waits for its answers: Google's "flex" tier and
  Anthropic's batches. Not Google's own batches: they keep the answers for six weeks, and every request of
  ours says `store=false`. An Anthropic batch is deleted as soon as it is graded.

### Threat model and rules

- **Thursday's test is small** (owner, Dec 23): 40 photos from DoxBench and 40 new ones from Wikimedia Commons, two
  tests with [the same written rules](thursday.md). The owner set the limit at $12. Only the fixes cost money, because
  the guesses run on a plan that is paid for anyway. There is no tuning half: nothing was waiting to be tuned.
- **Screen once, then compare fresh attempts.** The AI gets one guess at each original. Photos it placed within three
  miles get a fix, and then a new guess each as they are, blurred and fixed. The closest of three places counts.
  Unknowns are left out and counted. The [tool-using benchmark](live-testing.md) with web search, maps and
  Street View is a separate test of a stronger attacker.
- **Human test.** Only with the photos from Commons, with credits. Somebody looks at both sides of every pair before
  others see it. Never display DoxBench photos.
- **Sign rules are hard blocks.** A readable street sign, house number or address text fails the
  check on its own, whatever the guess distance or town score. A strong checklist "yes" (>= 0.8)
  on searchable signage (yard, campaign, community, business signs and similar) also fails.
- **The deep check is eval-only now** (owner, Dec 21). The tool-using Gemini searcher was too slow
  and too weak for the interactive path (see live-testing). The app relies on the hard text rules
  and Decisions' searchable judgment.
- **The fix is fast by default** (owner, Dec 21): a quick clue spot, one Decisions plan, every
  edit at once on small crops, no checks in between, one final check, and one more round only if
  that fails. `/v1/fix` can stream its progress (`stream=true`).
- **Decoys, never blanks** (owner, Dec 21). Signs, plates and numbers get believable stand-ins;
  garbled lettering is fine, a plain sign is the last resort. Street names are **real ones** (owner, Dec 21), each
  checked absent within 25 miles of the user. Since Dec 24 they are names that hardly any area has: the most common
  ones told where somebody doesn't live ([why](made-up-names.md)), and all photos of a visit share them. When the map
  can't be asked, the sign gets words that name no street (PRIVATE ROAD).
- **The map is read from Overture's open files, and Overpass is the spare** (Dec 23). Overpass is a free service that
  other people pay for. On the evening of Dec 22 none of the three servers that we tried answered all of our questions,
  and a check without a map can't pass. The files have OpenStreetMap's streets and more shops, so a few more names check out than
  before ([how it works](../pilot/README.md#the-map)).
- **Every fix runs on the server, with Nano Banana** (owner, Dec 21). The phone fixes nothing, and
  without an upload people get nothing. So `/v1/fix` also takes a photo that wasn't taken where the
  person stands: sent without a location, it is fixed and not scored (`no_location`), and never compared
  with a place. Its street signs get one of seven names thousands of towns have. The owner picked common
  names on Dec 21 for the phone's fix, which had no map either; this keeps to that.
- **Look-alike decoys** (owner, Dec 21). Decisions picks one far-away place the scene already
  resembles (a dry, Mediterranean-climate hillside could pass for Spain's Mediterranean coast or central
  Chile; a US look-alike when a foreign switch would look forced). Every sign, plate and reworded
  notice in the photo then follows that place's style and language, so the clues agree with each
  other. Street signs are always repainted in that plain style (no city emblem or shape), and so are
  plates (review, Dec 21): a US plate's design names its state, and some number patterns belong to
  one state alone, so it becomes a plain white plate with the pattern most states use. A place where
  people drive on the other side of the road than in the photo is never picked.
- **Scene clues change, not just get flagged** (red-team review, Dec 21): yard decorations, towers
  and road paint come out; regional trees, hills and house styles are repainted towards the decoy
  place (at Normal only small ones, and only if the photo doesn't pass with them, see [Cost](#cost)); an edit that
  barely changed anything gets one firmer try. If it still looks the same after that, the app says it was kept, not
  changed (Dec 23: 4 of 15 test photos had such an entry, one of them an arena that an AI still knew).
- **What they become is written down, not left to the image model** (owner, Dec 22: a framework for each run, so
  that it doesn't have to think). Every decoy place has its trees, its shrubs and its houses ready in words, and
  hills and skylines disappear behind those trees. Asked for something "typical of" a place, the model came up
  with golden slopes, red cliffs and a water tower, which say where a photo is from better than what they replaced.
- **We paste what the image model changed, not a box** (review, Dec 22). A box cut new treetops off in a straight
  line and left the post of a yard sign standing in the lawn. Now the change is measured and followed past the edge
  of the box, and new parts get the photo's own sharpness and grain. Lettered signs are still pasted whole, so that
  no trace of a real letter can stay.
- **What is on something larger goes with it** (Dec 23). All edits of a round are painted at once, from the same
  picture. So when a clock tower was taken out, the edits for the numerals of its clock put bits of the old tower
  back, and they hung in the sky. That was the worst of the mistakes in the photos of the first big test. Now a
  small edit isn't used if its thing has gone with something larger: a larger edit changed the same pixels, nothing
  looks like it did, and our own reader finds no words there. A sign that is still there gets its new words as
  before, without a rim of the old picture around it. The hours on a clock are no clue at all.
- **Old letters that outlast their edit are left as they are** (Dec 23). In 7 of the 15 open photos of the first big
  test something was left of the old words: the tops of letters above the new sign, the end of a line, a name that
  still showed faintly in the stone. Our own code can cover such letters with a piece of the wall from nearby
  (`fix/traces.py`), and on drawings that worked. On the 15 real photos it helped one of the seven a little, made one
  worse and left five as they were, and in an eighth it put leaves on a clean water tank. So it is off
  (`BYP_EDIT_TRACES`). What is new in a photo comes from the image model.
- **NO PARKING keeps those two words** even when the other signs change language. When the sign needs
  editing, the server supplies the fixed phrase and leaves out local details like schedules and permit zones.
  If the readers can't verify the wording after one retry, the real sign stays and the answer says so. (Until
  Dec 22 the whole fix ended in an error, after a minute's wait and with the money spent.)
- **Look for distant plates and follow power lines.** Plate colours alone can identify a region. Wires need
  to go with their tower, even when the tower itself is outside the frame. A thin wire can run the width
  of a crop. For a hill we measure the area changed, so removing one wire across it won't count as
  replacing the hill. Trees close to the camera should cover the ridge. The new trees and houses can
  come from a different region if its signs and plates agree with the rest of the edit.
- **Test the JPEG a person can actually share.** For the one-photo trial, require the normal check to pass
  and give a separate AI the exported JPEG bytes, with no hints. Compare its closest guess with the
  original location locally. A guess within three miles defeats the fix. An error, refusal or missing
  answer is inconclusive. [Thursday's test](thursday.md) has since shown 27 fixed photos to a separate AI, at the size a
  social app sends them.
- **Look as closely as an attacker** (review, Dec 21): the check reads the whole photo and four
  close-ups of it, and the fixed photo is handed back no sharper than what was checked.
- **Remove invented lettering from the internal check copy** (review, Dec 22). A plain rectangle
  over a sign makes the edit visible. Keep its face and edges, and remove only the added letters.
  The exported photo keeps the lettering and is the one the independent judge sees.
- **Randomize the answer keys for towns and streets** (review, Dec 22). Assign fresh keys for each
  question so they give no clue about which place is closest to the user.
- **Unknown is never a pass.** Refusals, safety blocks, timeouts and errors give `unknown`.
- **A second reader that isn't Google's** (review, Dec 21): Gemini finds the clues, edits them and judges the
  result, so a sign it misses goes out unnoticed, which is how the project began. A small text and barcode
  reader on our own server reads every photo too. It only adds clues, and a photo it couldn't read is not a pass.
- **The weekly limit is on results, not on fixes** (review, Dec 21). A photo is fixed every time. One of its
  two weekly results is used up when there is a result to show, so a check that failed on our side can be
  repeated. A before and after of one fix count as one (owner, Dec 21): both are about the same place.
  Without a result to spare, nothing in the answer or the progress says whether the photo fits the place.
- **The app never shows the guess or a distance**, only a band in words, and never calls a photo
  "safe". This overrides the sample lines in the design inspiration doc ("AI placed this 300 ft
  from you", "Safe to post").
- **It never blurs.** Fills and stand-ins only; if nothing passes quietly, say so.
- **No fixing on the phone, and nothing without an upload** (owner, Dec 21: the lettering the phone drew
  "makes it look worse"). The app has no scanner, no models and no offline mode: it can only say that it
  couldn't check a photo it can't send. Consent covers sending the unfixed photo.
- **What the app sends is a new picture** (review, Dec 21): drawn again at 2,048 px or less, so the GPS,
  time and camera saved in the file stay on the phone.
- **The AI company may keep what we send for 55 days** (review, Dec 22), to look for abuse; its
  [policy](https://ai.google.dev/gemini-api/docs/usage-policies) names no way out of it. It doesn't train on paid
  requests. The landing page, the step before a photo is sent and the receipt say so, without its name
  (`AI_DAYS` in `web/src/lib/keeps.ts`).
- **No pins.** Live location only.
- **The labs hear first** (build plan, "Disclosure"): an adult reports to each lab's safety program what its
  model did with our photos, and per-model numbers come out 60 to 90 days after that. Until then the repo, the
  README, the video and the Devpost text give totals and "the strongest attacker", without a name. The models
  the app itself runs on are named, and so are their prices.
- **1 mile in the film, and 3 miles beside it in writing** (product lead, Dec 27). The rules of the first test say 3 miles.
  1 mile was chosen after its results, and before the first guess at a photo of [the second run](second-run.md). So
  wherever we write the count for 1 mile, the one for 3 miles stands next to it.
- **A fix that still leaks offers the next level** (owner, Dec 21: a before and after count as one of a
  photo's two weekly results, so Strong can be tried and scored). Normal swaps the clues and keeps the view, Strong also
  changes the view, Max looks finer and allows bigger edits. Each starts again from the original.
- **Samples say they are samples** (review, Dec 21), where they are picked and on their first and last screen: the porch
  is a "Recorded run", the other two have "Prepared answers" (outside review, Dec 27). Nothing is sent, so
  there is no consent step; a photo of the person's own still has one. A sample has no
  button that only pretends to share, save or set a level.
- **Fewer words on the result** (owner, Dec 22: "too word heavy"). The labels on the photo and the close-ups say
  how it went. A photo without a score has no headline and no sentence about it. What was sent, why there is
  no score and the map credit are behind "What left this device".
- **A pass says what it means** (outside review, Dec 27). "Far off" is an answer, not a distance, and 2 of the 4 DoxBench
  photos that passed were found all the same. So one sentence stands under the headline again: that the photo passed our
  check, that this is no distance and no promise, what stayed in the picture, and when to choose another photo. "The AI
  couldn't place it" stands only where an AI looked: a sample with prepared answers says "Swapped for stand-ins".
- **The porch plays our server's real answer** (review, Dec 22), recorded with `live_test.py --record` and
  shown through the same screens as an upload. Most visitors only try a sample, so it has to be true. The
  boarding pass and the ride screenshot have prepared answers until the server can change them, and the landing page
  says so beside both.

### Design

- **Frontend direction: Signal-inspired** (owner, Dec 20): white page, flat pastel colour blocks,
  one blue accent, asymmetric hero, alternating text and panel sections, almost no motion.
- **Headings: Inter, weight 600, sentence case** at Signal's sizes (resolves Signal's 800 Title
  Case against the ui-forge-kit rules).
- No AI-slop look, few words, image slots left blank where a real visual can't be made yet. It must
  look striking to judges.
- **The front page stays plain** (owner, Dec 26). A version in 3D was built and turned down: "the new version will
  just be hard for judges to understand. I think we stick with the old one and unslop it".
- Built with the ui-forge-kit skills; see [SKILLS.md](../SKILLS.md).

### Repo

- Branches `WilltheRanger/<topic>`, never `claude/`. Commits authored and committed as
  `WilltheRanger <101856230+WilltheRanger@users.noreply.github.com>`, no AI trailers.
- Only the attack and rules owner merges to `main`.

## Open

Don't decide these in code. If your work depends on one, ask the product lead.

- **How sure is too sure about the town?** The check calls more than twice blind chance a leak, and a plain grey
  picture fails that in 11 of 12 places ([what changed our minds](../README.md#what-changed-our-minds)). It is the
  careful kind of mistake, so it stayed in for Thursday's test. A fairer limit is being worked out, and the owner sees
  what it does before it goes in.
- **The other limits** (3 miles, the checklist's cutoffs) are the ones we started with. Thursday's test had no photos
  left over to tune them on.
- **Made-up barcodes, boarding-pass names and ride screenshots** are paused (owner, Dec 22).
