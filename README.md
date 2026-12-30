# Renom

AI video content studio for financial advisors: **Idea → Thumbnail → Script → Descriptions → Record → Edit → Post**, with a compliance workflow built in.

Renom starts as a blank studio: an advisor creates an account, sets up a profile, then goes Idea → Script → Record → Edit → Review → Post. Claude writes the content, the built-in editor renders a real MP4, and files live in the storage bucket.

## Run it

```bash
npm install
npm run dev     # http://localhost:3000
npm run build   # production build
```

## Stack

Next.js (App Router) · TypeScript · Tailwind v4 · shadcn/ui-style components on Radix · Lucide · Recharts · Framer Motion · cmdk · sonner · next-themes

## Operator setup (once, for every studio)

Claude and Buffer are platform services: you set the keys once on the server that hosts the app, and every advisor's studio uses them automatically. Advisors never see or enter a key, and only admins see Buffer.

- Local: put them in `.env.local` (copy `.env.example`) and restart.
- Hosted (Vercel, Railway, etc.): add the same names as environment variables in the hosting dashboard and redeploy.

If a key is missing, advisors see "being switched on" instead of an error, and the server log says which variable to set.

## First run

The app starts empty. The first visit opens a short setup at `/welcome` (name, practice, who you help, your voice, your opinions, your disclosure and reviewer, and a check that writing is switched on). Your answers become the profile Claude writes from; change them any time in Settings.

Everything you create (profile, videos, reviews, drafts) is saved in this browser's local storage, so it survives a refresh but not a different browser or computer. Settings → Start over erases it and reopens setup. Recorded takes are stored on the server in `.data/`.

What needs a key:
- Writing (ideas, scripts, captions) needs `ANTHROPIC_API_KEY`. Without it, writing is turned off with a clear message.
- Scheduling needs `BUFFER_API_KEY`. Without it, Post offers "I posted it myself", which still archives the captions and disclosure.
- AI video edits run on the offline sample processor until the Captions/Mirage endpoints are verified (see below).

## The product

Five steps, nothing else: **Idea → Script → Record → Edit → Post** (Post covers cover image, captions, approval and scheduling).

| Page | What it's for |
|---|---|
| Home | One question ("What do you want to talk about?"), work in progress, three numbers, what's coming up |
| Videos | Every video, filtered by In progress / Approval / Scheduled / Published |
| Analyze | Four numbers, one chart, what's working and where |
| Approve | Review queue (comments pinned to script lines and timestamps) and the books-and-records archive |
| Settings | Your voice (what Claude writes from), disclosures, publishing (the accounts the team posts to), approval rules, team, plan |

## Claude writes the content

Ideas, scripts and captions are written by Claude (`claude-opus-5-5`, structured outputs, server-side refusal fallback) in a house voice that blends Eugene Schwartz, Joseph Sugarman, Oren Klaff and David Ogilvy, kept inside FINRA 2210 / SEC Marketing Rule guardrails. The voice lives in `src/lib/ai/voice.ts`; the per-task prompts in `src/lib/ai/claude.ts`.

```bash
ANTHROPIC_API_KEY=...   # in .env.local
```

Without a key, `/api/write` returns hand-written sample copy in the same voice, labelled "Sample writing" in the UI.

| Path | What |
|---|---|
| `src/app/api/write/route.ts` | Streams status lines, then the result (NDJSON) |
| `src/lib/ai/voice.ts` | The house voice and compliance rules |
| `src/lib/ai/claude.ts` | Prompts per task and the Claude call |
| `src/lib/ai/schemas.ts` | Zod schemas for ideas, scripts and captions |
| `src/lib/ai/samples.ts` | Fallback copy when no key is set |
| `src/lib/ai/writer.ts` | `useWriter()` client hook |
| `src/components/studio/steps/*` | The five steps |
| `src/lib/store.tsx` | In-memory store (videos, reviews, the voice profile) |

## Posting: the team posts through Buffer

Buffer is the team's tool and lives only in the admin area. Advisors never see Buffer, its channels or anyone else's posts: every `/api/buffer/*` route answers 403 to anyone who isn't an admin (checked in `src/middleware.ts`).

**Advisors.** In the Post step an advisor either:
- **Has our team post it**: sends the finished MP4, covers, captions (with disclosure), platforms, when they'd like it out (as soon as possible, or a date) and an optional note. They can change or withdraw it until the team picks it up. They then see its status (with the team, scheduled for …, posted, or sent back with the team's note), and the video's status in Videos, Home and Analyze follows automatically.
- **Posts it themselves**: downloads the MP4, copies each caption, and taps "I posted it" to keep the record.

Settings → Publishing shows the names of the accounts the team posts to for them (only theirs). Analyze shows their own posting record; per-video views and engagement are still to come.

**Admins** (`/admin`):

| Tab | What |
|---|---|
| Posting queue | Every request, grouped To post / Drafts in Buffer / Scheduled / Posted / Sent back. Each shows the video, the advisor's note, the captions (with copy buttons) and the MP4 and cover downloads. **Send to Buffer** has the advisor's channels preselected: per channel choose schedule (defaults to the time they asked for), queue, draft or now, and edit the caption. The MP4 is attached through a public link to the stored file. Or **Mark posted**, **Mark scheduled…**, **Send back…** with a note |
| Buffer | Connection, channels, **who posts where** (assign each advisor's channels), and what's coming up in Buffer (reschedule, move, delete) |
| Analytics | Buffer's numbers across all channels |

Requests are kept in the store at `meta/postqueue.json`, channel assignments at `meta/channelmap.json` (`src/lib/posting/`).

**Setup.** Set on the server:

```bash
BUFFER_API_KEY=...                 # publish.buffer.com/settings/api
BUFFER_ORGANIZATION_ID=...         # optional; defaults to the first org on the account
# BUFFER_API_URL=https://api.buffer.com   # optional override
```

Social accounts are connected in Buffer itself. Buffer fetches the video from a public https link, which needs the storage bucket.

**How auth works.** Everything goes through `src/lib/buffer/server.ts`, which POSTs GraphQL to `BUFFER_API_URL` (default `https://api.buffer.com`) with `Authorization: Bearer $BUFFER_API_KEY`. It runs only on the server (route handlers), so the key never reaches the browser, and it is never logged. Locally the key comes from `.env.local`, which is git-ignored. The organization is `BUFFER_ORGANIZATION_ID`, or the first one on the account. All names (fields, inputs, enums) come from Buffer's GraphQL schema.

**API routes** (all JSON; errors are `{ ok: false, error }` with a 4xx/5xx status; ids are Buffer's 24-character hex ids):

| Route | What |
|---|---|
| `GET /api/buffer/status` | Org, channels, upcoming scheduled posts (with `shareMode` and `allowedActions`) |
| `GET /api/buffer/posts` | List posts. Query: `status` (comma list of `draft,error,needs_approval,scheduled,sending,sent`), `channelId`, `tagId`, `from`/`to` (ISO, bound `dueAt`), `sort=dueAt\|createdAt`, `direction=asc\|desc`, `first` (1–100, default 20), `after` (cursor from `pageInfo.endCursor`) → `{ ok, posts, pageInfo }` |
| `POST /api/buffer/posts` | Create one post `{ channelId, service, text, mode: draft\|now\|schedule\|queue, dueAt?, videoUrl?, thumbnailOffsetMs?, title? }` — networks don't accept custom thumbnail images; `thumbnailOffsetMs` picks the cover frame on Instagram, TikTok and Pinterest |
| `GET /api/buffer/posts/:id` | One post, with tags, metrics and allowed actions |
| `PATCH /api/buffer/posts/:id` | `{ text?, dueAt? }`: change the text and/or reschedule to a set time (`dueAt` must be in the future) |
| `DELETE /api/buffer/posts/:id` | Delete a post → `{ ok, id }` |
| `POST /api/buffer/posts/:id/queue` | `{ position: "top" \| "bottom" }`: move a queued post |
| `GET /api/buffer/metrics` | `?days=30` (1–365) or `?from=ISO&to=ISO` (≤ 366 days), optional `channelId` → `{ ok, organization, range, metrics: [{ type, name, value, unit, description }], metricsUpdatedAt }`. `percentage` values are already percents (0.33 = 0.33%) |
| `GET /api/buffer/ideas` | `?first&after` → `{ ok, ideas, groups, pageInfo }` |
| `POST /api/buffer/ideas` | `{ title, text?, services?, date?, groupId?, aiAssisted? }` → `{ ok, idea }` |

| Path | What |
|---|---|
| `src/lib/buffer/server.ts` | GraphQL client: status, `createBufferPost`, `listPosts`, `getPost`, `editPost`, `deletePost`, `movePostInQueue`, `getAggregatedMetrics`, `listIdeas`, `createIdea`, `listTags` |
| `src/lib/buffer/types.ts` | Shared types |
| `src/lib/buffer/route.ts` | Route validation and JSON error helpers |
| `src/lib/buffer/use-buffer.ts` | Client hooks and calls for the admin area (`useBuffer`, `useBufferMetrics`, reschedule / move / delete / create idea) |
| `src/components/buffer/post-menu.tsx` | The ⋯ menu on Admin → Buffer → Coming up, and its dialogs |

**Test your key from the terminal.** `scripts/buffer.mjs` is a small read-only CLI with no dependencies. It reads `.env.local` itself and sends the same Bearer header as the app, without printing the key:

```bash
npm run buffer -- account                      # is the key valid? which orgs?
npm run buffer -- channels
npm run buffer -- posts --status scheduled     # also: --channel <id> --first 10 --sort createdAt --desc --after <cursor>
npm run buffer -- post <id>
npm run buffer -- metrics --days 30            # also: --channel <id>
npm run buffer -- ideas
npm run buffer -- tags
npm run buffer -- metrics --json               # raw GraphQL response
```

A rejected key prints `Buffer rejected the key (HTTP 401)`; a wrong `BUFFER_API_URL` prints `Couldn't reach …`. To point the app or the CLI at a local stand-in, set `BUFFER_API_URL=http://localhost:4555`.

## Sales page

Signed-out visitors to `/` see the sales page (`src/components/marketing/landing.tsx`, served from `/landing` by the middleware); every button leads to `/signup`. It presents the studio as free during early access with a planned price of $200/month (`PLANNED_PRICE`). Signed-in advisors going to `/` land in their studio as before.

## Accounts (sign in / sign out)

Everything is behind sign-in. Each advisor has an account (email + password) and their studio (profile, videos, reviews, work in progress) is saved to it, so it's the same on every device.

- **Who can create an account:** anyone, while **Anyone can sign up** is on in the admin dashboard (the default, so visitors from the sales page can join). Switch it off to make sign-ups invite only: a single-use link made on the admin dashboard (optionally locked to one email and emailed for you), or the shared `INVITE_CODE` if you set one.
- **Sessions:** a random token in an `HttpOnly`, `SameSite=Lax` cookie (Secure over https), valid 30 days; only its hash is stored. Sign-out deletes it.
- **Passwords:** scrypt with a per-user salt; at least 10 characters. Sign-in is throttled (8 tries per email and address per 15 minutes). Change it in Settings → Account.
- **Storage:** accounts, sessions and each advisor's studio live in the storage bucket (`users/`, `sessions/`, `state/`) next to their videos.
- **Gate:** `src/middleware.ts` (Node runtime) checks the session on every page and API call; signed-out visitors go to `/signin`, API calls get 401.
- **First sign-in on a browser that already has work** (from before accounts existed) moves that work into the account.

### Password reset by email

"Forgot password?" on the sign-in page (`/forgot`) emails a link to `/reset`. The link works once, expires in 60 minutes and stops working if the password changes another way. Setting the new password signs the account out on every other device and signs this one in. The request always answers the same way, so it can't be used to find out which emails have accounts.

Email is sent with **Resend** (`RESEND_API_KEY` + `EMAIL_FROM`, the sender on a domain you've verified in Resend) or any **SMTP** server (`SMTP_URL`, e.g. `smtps://user:pass@smtp.gmail.com:465`, plus `EMAIL_FROM`). Links use `APP_URL` (on Railway, `RAILWAY_PUBLIC_DOMAIN` is used when `APP_URL` isn't set), never the request's Host header. Without email set up, the sign-in page says to ask the administrator, who can make a reset link on the admin dashboard.

### Admin dashboard (`/admin`)

Only admins can open it: mike@bluestonepartnersllc.com and michael.mata@bluestonepartnersllc.com always, plus any emails in `ADMIN_EMAILS` (comma-separated); for everyone else the page is a 404 and `/api/admin/*` answers 403. It shows:

- **Accounts:** name, email, firm, videos, last sign-in, last activity, set-up status. Per account: send a password reset (emailed, plus a copyable link valid 24 hours), sign out everywhere, disable/enable (disabling signs them out at once), delete (removes the account and its saved studio; recorded files stay in storage). You can't disable or delete your own account.
- **Invites:** create single-use invite links (optionally for one email, sent by email), see which were used and by whom, revoke open ones.
- **Services:** storage, Claude, Buffer, email, speech recognition and stock b-roll, with a "Send test email" button.

The admin link is in the avatar menu for admins.

## Storage (videos, headshots, covers)

Everything the platform keeps (recorded takes, rendered videos, headshots, cover images, AI Edit job records) goes into one object store (`src/lib/storage/objects.ts`):

- **Storage bucket (production).** Set `BUCKET`, `ENDPOINT`, `REGION`, `ACCESS_KEY_ID`, `SECRET_ACCESS_KEY`. On Railway, reference the bucket's Credentials variables (`${{bucket-name.BUCKET}}` …). Any S3-compatible bucket works; `STORAGE_PATH_STYLE=1` for path-style ones. Files are streamed through the app (`/api/video/files/:id`, `/api/media/:id`), with Range support so video seeks.
- **Local disk (development).** With no bucket set, files go to `.data/`. A container's disk is wiped on every redeploy, so don't run production this way.

A take uploads as soon as recording stops and is stored on the video (`video.take`), so it plays in Edit and Post after a reload. When the team posts through Buffer, Buffer gets a 7-day signed link to the stored video automatically.

## Edit styles

Edit → **Look** opens a style gallery (Impact, Ignite, Focus, Duo, Volt, Nova, Karaoke, Clarity, Minimal; filter Bold / Polished / Minimal). A style sets the whole look, and every part can be switched off per video:

- **Captions**: font, size, case, how words appear (pop, fade, karaoke fill), what's lit (the spoken word or the key words), glow, a block behind the active word. Position and highlight color are adjustable.
- **Punch-in zooms** on the big moments.
- **Keyword cards**: a headline (Impact, Volt), a giant word behind (Ignite), a banner (Focus) or a chip (Clarity, Karaoke).
- **B-roll** cutaways: the advisor's library first (Settings → B-roll & music), then Pexels stock footage when `PEXELS_API_KEY` is set.
- **Sound effects**: whoosh, pop, riser, hit, synthesized (`src/lib/video/local/audio-beds.ts`).
- **Music**: four built-in beds (Calm, Uplift, Pulse, Cinematic), synthesized and royalty-free, or the advisor's own tracks; ducked under the voice automatically.

The big moments come from Claude reading the transcript (`local/beats.ts`), with a fallback that picks numbers and strong words. Styles live in `src/lib/video/styles.ts` (shared by the live preview and the renderer); the caption file is built in `local/ass.ts`. Fonts (all SIL OFL) are in `assets/fonts` for the renderer and `public/fonts` for the preview.

## Word-timed captions

Captions follow the voice: the take is transcribed on the server with an offline speech model (sherpa-onnx zipformer trained on GigaSpeech, int8, ~71 MB), which gives a time for every word. Words are spelled like the script wherever the two agree (names, numbers, punctuation), skipped lines are dropped, ad-libs are kept, and a phrase said twice in a row becomes a retake cut. The model downloads on `npm install` / `npm run build` into `.models/` (`scripts/fetch-asr-model.mjs`); without it the editor falls back to timing the script from the audio.

## Covers (thumbnails)

Post → Cover builds a long-form (1280×720, YouTube / LinkedIn) and a short-form (1080×1920, Reels / TikTok / Shorts) cover for every video. It picks the sharpest, best-lit frames from the advisor's own take (plus any headshots from Settings), Claude writes the words (task `covers`), and four templates per shape draw them on a canvas (`src/lib/thumbs`). The chosen pair is saved to storage as JPEGs and shown across the app.

## Recording

The Record step uses the browser's camera and microphone (https or localhost only). Takes stay in memory for the session and can be downloaded. **Send to AI Edit** uploads the take and starts processing (below).

**Quality.** The camera settings offer Auto (the best the camera has, up to 4K), 4K (2160p), 1440p, 1080p and 720p, at 30 or 60 fps, remembered per browser. Only what the selected camera reports it can do is listed (`getCapabilities()`), and the panel shows what is really being recorded (e.g. "Recording 3840×2160 · 30 fps"). A phone held upright asks for a portrait frame. If the camera refuses a setting it steps down (next size, then 30 fps) instead of failing. The format is H.264 MP4 where the browser offers it (High profile at a level that fits the frame), else WebM (VP9 up to 1080p30; VP8 above that, since software VP9 drops frames at 4K), at a bitrate that follows the frame: about 5 Mbps at 720p, 10 at 1080p, 18 at 1440p and 40 at 4K, 1.5× that at 60 fps (a 90-second 4K take is roughly 450 MB). When the camera's shape doesn't match the video (a landscape webcam for a 9:16 short), the frame is center-cropped through a canvas at full resolution and the camera's frame rate.

**Uploads** go up to 2 GB. `POST /api/video/upload` streams the multipart body to a temp file and on to storage (one streamed PUT), so a big take never sits in server memory; it's left out of the middleware (which buffers bodies and cuts them off at 10 MB) and checks the session itself.

**Studio sound.** The mic is captured clean: the browser's call processing (echo cancellation, noise suppression, automatic gain) is off, mono at 48 kHz, Opus at 256 kbps. Pick an external USB or XLR-interface mic in the Record step's Microphone menu; the level meter warns when the input clips (turn the mic's gain down). With **Studio sound** on in Edit (the default), the voice goes through: rumble cut (75 Hz), neural denoise (RNNoise, model in `assets/audio/voice-denoise.rnnn`) plus a light spectral pass, EQ (−2 dB at 220 Hz for mud, +2.5 dB at 3.2 kHz for presence, +2 dB air above 9.5 kHz), de-essing, 3:1 compression, and a gentle expander that lowers the room between sentences. The final mix is normalized to −14 LUFS with a −1 dBTP ceiling (where the social networks normalize) and encoded as 192 kbps AAC. Music and sound effects are mixed in after the voice chain, so they aren't denoised.

## AI edit (captions, cuts, overlays)

Recorded takes are processed by a swappable, server-side **video processor**. The default is the built-in **local** editor (ffmpeg, bundled through `ffmpeg-static`, so production needs no system packages): it measures the take's audio to find the pauses, lays the script over the stretches where the advisor was talking, and renders a real MP4 (H.264/AAC, 1080×1920 or 1920×1080; **4K export** in Edit gives 2160×3840 or 3840×2160 when the take is 4K in the same orientation; a 60 fps take renders at 60) with the advisor's cuts, burned-in captions, name title, end card and cleaned-up audio. Speech recognition times every caption word to the voice and finds restarts (see Word-timed captions).

1. Record: the take uploads to storage as soon as recording stops. **Send to AI Edit** (or just opening Edit) (`POST /api/video/upload`) and an `analyze` job starts. The app moves to Edit right away and shows live progress.
2. Edit: the transcript and suggested cuts come from the job result; the filmstrip and waveform come from the real take. Click to cut/restore, the timeline and **Skip cuts** work against the real take. The **Look** panel sets caption style (Classic / Bold / Minimal), position, highlight color, and the AI overlays (name & credentials lower third, key-phrase emphasis, end card), previewed live and saved per video.
3. **Finish edit** starts a `render` job with the advisor's final cuts and look and stores the MP4 (`video.output`).
4. **Review**: watch the exact file, download it, or go back and change it.
5. **Post**: pick a cover; then the copy: four writers each write a full set (a LinkedIn post, Instagram/TikTok/Facebook captions, a YouTube description, a line for X, and three taglines), each in its own voice (The Story, The Insight, The Case, The Frame). Pick one, edit it, keep a tagline. Then send it to the team to post for you, or download the MP4 and covers, copy each platform's caption (disclosure included) with one click, and mark it posted.

```bash
VIDEO_PROCESSOR=local    # local (default, ffmpeg) | mock | mirage
# FFMPEG_PATH=...        # optional: use a specific ffmpeg instead of the bundled one
MIRAGE_API_KEY=...       # in .env.local; server-only, sent as the x-api-key header
MIRAGE_VERIFIED=1        # required before the Mirage adapter will make any call (see below)
# MIRAGE_API_URL=...     # optional base URL override
# VIDEO_DATA_DIR=.data   # local-disk storage when no bucket is configured (git-ignored)
```

| Path | What |
|---|---|
| `src/lib/video/types.ts` | Shared types: `OverlayOptions`, `EditOptions`, `ProcessRequest`, `JobStatus`, `JobResult` |
| `src/lib/video/processor.ts` | The `VideoProcessor` interface and env-based selection |
| `src/lib/video/local/` | Built-in ffmpeg editor (what runs today): `analyze.ts` pauses + script timing, `render.ts` cuts, captions (ASS), titles, audio, MP4 |
| `src/lib/video/mock.ts` | Simulated processor for UI work (`VIDEO_PROCESSOR=mock`); returns the original file |
| `assets/fonts/` | Caption fonts (OFL): Anton, Montserrat, Bebas Neue, Playfair Display, Liberation Sans |
| `src/lib/video/mirage/endpoints.ts` | **Every** Mirage path and field mapping, all marked `TODO(mirage-docs)` |
| `src/lib/video/mirage/index.ts` | Mirage adapter (`fetch` + `x-api-key`), refuses to run until verified |
| `src/lib/video/storage.ts` | Local disk storage for uploads and job records (`.data/`) |
| `src/lib/video/client.ts` | Browser side: upload with progress, start jobs, follow progress |
| `src/lib/video/edit-model.ts` | Job result → transcript segments, segments → cut list, default look |
| `src/components/studio/steps/edit-look.tsx` | Look panel and the live preview overlays |

API (all server-side, keys never reach the browser):

| Route | What |
|---|---|
| `POST /api/video/upload` | Multipart `file` (webm / mp4 / mov, up to 2 GB, streamed), `durationSec`, optional `videoId` |
| `POST /api/video/process` | `{ kind: "analyze" \| "render", sourceId, aspect, edit, overlays, script?, cuts?, resolution?: "1080p" \| "2160p" }` → `{ jobId }`. `GET` says which processor is on and whether it's ready |
| `GET /api/video/jobs/[id]` | Job status (`queued` / `processing` / `done` / `failed`, progress, status line) |
| `GET /api/video/jobs/[id]/stream` | NDJSON: status lines, then the result (like `/api/write`) |
| `GET /api/video/jobs/[id]/result` | Output URL, transcript with word timings, cuts, key phrases (202 while running) |
| `GET /api/video/files/[id]` | Streams a stored take or rendered MP4 with Range support; `?download=<name>` saves it as a file |

**Mock processor** (`VIDEO_PROCESSOR=mock`). Simulated, for UI work only. Stores uploads in `.data/uploads`, lays a realistic read of the script over the take's real length (deterministic per take: same take, same transcript and cuts), simulates progress over a few seconds, and returns the original file as the "rendered" output. The UI labels it "Sample processing". Uploaded files are served to anyone who has the (random) id; add auth before real use. Storage is single-server; move it to object storage before running more than one instance.

**Switching to Mirage.** Set `VIDEO_PROCESSOR=mirage` and `MIRAGE_API_KEY`. Until the mapping is verified, every call fails with "Mirage endpoints not yet verified" (and the UI shows that error) so nothing calls guessed URLs. To finish it:

1. Read https://captions.ai/llms.txt and the pages it links (this was built on a network that blocked captions.ai and *.mirage.app, so nothing was checked).
2. In `src/lib/video/mirage/endpoints.ts`, confirm and replace each placeholder:
   - the API base URL (`DEFAULT_BASE_URL`, currently a guess);
   - the upload mechanism (direct multipart vs. signed URL vs. fetch-from-URL), its path and field name, and where the uploaded asset id comes back (`PATHS.upload`, `uploadRequest`, `parseUpload`). If Mirage only fetches from a public URL, `/api/video/files/[id]` (or object storage) must be reachable from the internet;
   - how captions / AI edit / overlays are requested (`PATHS.process`, `processBody`): which caption templates exist and how Classic / Bold / Minimal map onto them, whether position and highlight color are settable, whether silence / bad-take / filler removal and audio enhancement are separate switches, whether lower thirds, key-phrase emphasis and end cards are supported at all, and how to render with the advisor's own cut list. Drop what isn't supported rather than guessing;
   - job polling: path, state names and the progress field (`PATHS.status`, `STATE_MAP`, `parseStatus`), and whether webhooks are available instead;
   - the result: output URL (and whether it expires), transcript word timings, the list of removed segments and their reasons (`PATHS.result`, `parseResult`);
   - limits: file size, duration, formats (does it accept browser WebM, or must takes be MP4?), rate limits.
3. Set `MIRAGE_VERIFIED=1` and run one take end to end.

Nothing outside `src/lib/video/mirage/` knows about Mirage, so another provider is one more file implementing `VideoProcessor`.

## White-label

Branding lives in `src/lib/brand.ts` and is read from env, so a reseller rebrands without code changes. Unset values keep Renom and its palette. `NEXT_PUBLIC_*` values are inlined at build time: rebuild after changing them.

```bash
NEXT_PUBLIC_BRAND_NAME="Northpoint Studio"   # logo text, page title, in-app copy ("Ask … to change anything")
NEXT_PUBLIC_BRAND_TAGLINE="Video studio for financial advisors"
NEXT_PUBLIC_BRAND_DESCRIPTION="…"            # meta description
NEXT_PUBLIC_BRAND_LOGO_URL=/brand/logo.svg   # optional image; replaces the drawn mark
NEXT_PUBLIC_BRAND_MARK_BG=#111827            # drawn mark tile (default #0B1F3A)
NEXT_PUBLIC_BRAND_MARK_FG=#FFFFFF            # drawn mark letter (default #D2B07A)
NEXT_PUBLIC_BRAND_PRIMARY=#2F6FED            # primary/brass tokens: buttons, rings, highlights, default caption color
NEXT_PUBLIC_BRAND_PRIMARY_DARK=#6E9BFF       # optional; derived from primary when unset
NEXT_PUBLIC_BRAND_PRIMARY_FOREGROUND=#FFFFFF # optional text-on-primary
```

The colors are injected as a small `<style>` in `src/app/layout.tsx` that overrides `--primary`, `--primary-hover`, `--ring`, `--brass`, `--brass-soft` and `--chart-2` from `globals.css` (light and dark). Nothing is injected for the default brand. The AI writer's persona uses the brand name too.

## Shortcuts

- `⌘K` / `Ctrl+K`: command palette (jump to any video, step or page)

## AI twin and AI videos

An advisor's **AI twin** says any script as a video of them, in their own voice, without filming (Pro). It runs on HeyGen's v3 API; the key stays on the server and nothing advisors see names the provider. Code is in `src/lib/twin/`.

**Setup, once** (onboarding step "Build your AI twin", or Settings → Your AI twin):

1. **Voice.** About a minute of the advisor reading a passage (recorded in the browser or uploaded). Converted to MP3 and cloned as an instant voice (`POST /v3/models/audio/voices`, `mode: instant`).
2. **A video of them talking.** 15 s to 10 min, ideally about 2 minutes at 1080p, one person facing the camera with clear sound. Trained into a digital twin (`POST /v3/avatars`, `type: digital_twin`) through a direct upload (up to 200 MB; Renom re-encodes to 1080p MP4 first). The advisor then records a short **consent** clip on HeyGen's hosted page (`POST /v3/avatars/{group}/consent` returns the link, valid 24 hours); videos can't be made until consent is `accepted`.
3. **Photos.** Their headshots, each added as a photo look in the twin's group, so it moves like the twin (rendered with the Avatar V engine, which uses the twin as the motion reference).

**Making a video.** In the Record step, "AI video" (or the content plan's "Make AI videos"): the script (up to 400 words), a look, the cloned voice, `POST /v3/videos` with `engine: avatar_v` when the look supports it. When it's done the MP4 is copied into Renom's storage and becomes the video's take, so it goes through AI Edit (captions) and Post like a recording.

**Setup in production.** `HEYGEN_API_KEY` in Railway (an API key from HeyGen's API settings). Digital twins and voice clones need a HeyGen plan that includes them over the API; consent by uploaded video, or waived consent, is Enterprise only. Optional: `AI_VIDEO_MONTHLY_LIMIT` (default 30 per advisor), `AI_LOOKS_MONTHLY_LIMIT` (new looks, default 20 per advisor), `HEYGEN_API_URL` (tests).

**More looks.** Once the twin is trained and consented, Settings → Your AI twin → Your looks → New look opens the Look studio: the provider's own gallery of look templates and look packs (`GET /v3/avatars/look-templates`, cached six hours, covers passed through `/api/twin/templates/<id>`), filtered by search, men's/women's styling, packs or single looks and topic. The advisor picks one, their starting look and (for packs) portrait or landscape, and `POST /v3/avatars/looks` applies it to their own look; nothing is generated from free text. Previews are copied into Renom's storage. Any look can be picked for an AI video; the starred one is the default. The plan's "Mix up my looks" (on by default) gives each AI video the look used longest ago, preferring looks made for that shape. Up to 30 kept per advisor.

**How it runs.** The setup is `twin/<user>.json`; each video is `aivideo/<id>.json`. Looking at either moves it along, and a background tick every five minutes finishes setups and videos nobody has open. Requests that create something carry an `Idempotency-Key`. Tests: `npm run test:twin` (a stand-in HeyGen; nothing is billed).

## Infographics for posts

The post editor's fourth picture option, **Infographic**, turns the post into a bold, colourful graphic: a big number (or a ring for a percentage), a bar chart, a donut, a side-by-side comparison, a growth line or numbered steps. Claude reads the post (`POST /api/posts/infographic`, `src/lib/ai/infographic.ts`) and plans three, each a different layout, using only figures the post states; when it builds a worked example instead, the graphic carries "Hypothetical example for illustration only. Not a guarantee of future results." The browser draws them (`src/lib/posts/infographic.ts`) in six bright palettes plus the advisor's brand colours, optionally with the post's AI photo of the advisor (top right beside the headline, or in a ringed circle), and every word and figure can be edited before use. Plan my month alternates AI photos of the advisor with infographics for image posts.

## The automatic finish (no Edit step)

### Motion 19

On Home, play the 40-second example and choose **Use for new videos** to make Motion 19 the default for recordings, uploads, AI videos and new clips. This preference starts off. **Review → Motion 19 graphics → Apply changes** remakes a single video from its saved take. Existing videos keep their own settings. **Captions only** disables graphics.

The signed-in dashboard plays a web copy of the supplied LinkedIn example with optional English captions. The worker independently selects timed graphics from the new take. The example never becomes part of an export. See the [reel worker notes](services/reel-worker/README.md#motion-19) for coverage, tests and rollout.

### Automatic editing

A recorded take (or an uploaded or AI video) is finished automatically by the reel worker (`services/reel-worker`, built on `vendor/reel-effects`, MIT): pauses cut and `clean` captions by default. The video goes straight from Record to Review, which shows "Finishing your video" while the job runs (`/api/reel`, `src/lib/reel`), then the finished MP4 copied into Renom's storage. On Review the advisor can pick another caption style (Bold, Pill, Subtle, None), turn pause cutting off, add effects placed from their words (big word, punch-in, slow push-in, spotlight ending) or a colour grade, and make it again. The logo-link effect is disabled. Set `REEL_WORKER_URL` and `REEL_WORKER_KEY` on the app (see `services/reel-worker/README.md` for the worker's Railway setup); without them, takes are used as recorded. Clipping a long video still uses its own page.
