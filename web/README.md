# Before You Post web app

Run with Node 24 and npm. The app runs no models: it takes a photo, asks before sending it, shows what our server finds and swaps, and says what an AI could still find.

```sh
cd web
npm ci
npm run dev
npm test
npm run hands
npm run typecheck
npm run build
```

`npm run hands` plays with the page as a person does, with a real mouse, finger and keyboard, in the Chrome of your computer: it opens without a window and needs no package. What the page would ask our server is answered inside the page, so nothing is sent. `npm run hands -- light` tries only the files in `tests/hands` that start with that word.

Open [the app](http://localhost:5173/#/check). Without a server it only plays its samples, and says so when somebody picks a photo.

To fix a photo of your own, set `VITE_API_BASE_URL` to the check server's address, for `npm run dev` as well as for the build, or to `/` when FastAPI also serves the app. [Running both, and what happens to a photo](../docs/photo-fixer.md) has the commands. The [API](../docs/api.md) has the fields.

| Where | What |
|---|---|
| `src/pages/Check.tsx` | The flow for a sample and for the person's own photo |
| `src/components/product/flow.tsx` | Every screen of that flow |
| `src/lib/photo.ts` | Opens the photo and draws the copy that is sent, without the file's own data |
| `src/lib/heic.ts` | iPhone photos (HEIC) in the browsers that can't open them. A decoder is fetched only then, and works on the device |
| `src/lib/phone-access.ts` | The live location, the GPS in the file and which other details it holds, the bot check |
| `src/lib/api.ts` | `/v1/fix`: what is sent, the progress lines, the answer |
| `src/lib/verdict.ts` | The last look at an answer. A new clue kind on the server needs its name here |
| `src/lib/outcome.ts` | The words for an answer, and the receipt under it: what was sent, what stayed, what is kept |
| `src/lib/recording.ts` | Plays what our server answered about a sample through the same screens as a live answer |

| Route | Purpose |
|---|---|
| `#/` | Landing page |
| `#/check` | Camera, photo picker and the fix |
| `#/check?sample=porch` | Plays a sample: a made-up photo with our server's recorded answer. `pass` and `screenshot` have prepared answers. Nothing is sent, and the screens say which it is. |
| `#/login`, `#/signup` | Log in and create an account with an emailed code |
| `#/photos` | Saved fixed copies; `?photo=` opens one |
| `#/settings` | Account, screen security, the default privacy level, theme and delete |
| `#/screens` | Design previews in phone frames |

The check server emails the codes and keeps the accounts (`src/lib/login.ts`, [API](../docs/api.md#accounts)). Saved copies stay in this browser. Built without a server, accounts are a preview (`ACCOUNT_PREVIEW` in `src/lib/account.ts`): nothing leaves the browser and any six digits work. Screen security (Settings) keeps originals off screen until they are held, since a web page can't block screenshots.

`src/assets/recordings/` has the server's answers that samples play. When a fix changes on the server, record them again: `python scripts/live_test.py --only porch --record` in `pilot/` ([more](../pilot/README.md#quick-start-no-keys)).

The sample photos and names are fictional. See [asset notes](design/assets.md) and [design guidance](design/DESIGN.md). The footer saves the selected theme on this device.

Keep `public/_headers` and `public/assets/404.html` on static hosts: browsers keep the built files for a year, and a missing one has to answer 404 for that to be right. Camera and geolocation need HTTPS or localhost.

A build that is connected to a server carries a policy in its page ([content-policy.ts](content-policy.ts)): the browser lets the app talk to that server and to Cloudflare's robot check, and to nobody else. So fonts, pictures and scripts have to be part of the build, and a new outside address has to be added there first. The one script written into `index.html` runs because the build adds its hash to the policy. `npm run dev` runs without the policy: after a change like that, try a build too (`npm run build && npm run preview`).

If you ran the app before Dec 21, delete `public/models/`: 100 MB of models nothing uses any more, which the build would still copy into `dist/`.
