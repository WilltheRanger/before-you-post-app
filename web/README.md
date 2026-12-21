# Before You Post web app

Run with Node 24 and npm. The first run fetches checksum-pinned OCR and fill weights. The app serves every model from its own origin.

```sh
cd web
npm ci
npm run dev
npm test
npm run typecheck
npm run build
```

Open [the photo fixer](http://localhost:5173/#/check) and choose a file for an on-device edit. Review, zoom, touch up or save the edited JPEG without a server. **Normal**, **Strong** and **Max** control the first zoom scan and small-object removal. The first model load needs a network connection.

Set `VITE_API_BASE_URL=/` before the build to serve from FastAPI, or use a separate HTTPS API origin. A connected build still starts with the local editor. **Check this copy online** checks just the edited copy. **Online fix options** opens a separate consent screen for uploading the original. See the [seven stages and setup](../docs/photo-fixer.md) and [API](../docs/api.md).

| Route | Purpose |
|---|---|
| `#/` | Landing page |
| `#/check` | Camera, photo picker and fixer |
| `#/check?sample=porch` | Scripted sample flow. Also accepts `pass` and `screenshot`. |
| `#/login`, `#/signup` | Log in and create an account with an emailed code (a preview: nothing leaves the browser, any six digits work) |
| `#/photos` | Saved fixed copies |
| `#/settings` | Account, screen security, the default privacy level, theme and delete |
| `#/screens` | Design previews in phone frames |
| `/tests/phone.html?mode=qr` | Development smoke test. Also try `texture` and `large`. |

Accounts are a front-end preview until a server keeps them: `ACCOUNT_PREVIEW` in `src/lib/account.ts` keeps the account and the saved copies in this browser and sends no email. Screen security (Settings) keeps originals off screen until they are held, since a web page can't block screenshots.

The sample photos and names are fictional. See [asset notes](design/assets.md) and [design guidance](design/DESIGN.md). The footer saves the selected theme on this device.

Keep `public/_headers` on static hosts. Camera and geolocation need HTTPS or localhost. `npm run models` prepares the browser assets explicitly, including their licence notices. The tracked [town model](../training/README.md) is separate from the downloaded assets.
