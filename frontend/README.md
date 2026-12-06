# frontend/: the travel app (Expo SDK 58, TypeScript)

`travel-app/` of Frontend Guide §10. It talks only to the backend under `/v1/`; ranking, filtering and scoring
stay on the server. All 16 screens (S01-S16) are built.

## Requirements

Node 22.13+, 24.3+ or 26 (Expo SDK 58 does not run on Node 20). `npm install` once.

## Run

```powershell
cd frontend
npm run mock      # no backend: every call is answered from the backend fixtures
npm start         # against the backend on port 8001
```

Both open in Expo Go (`--go`); `npm run start:dev-client` is for a development build. Release builds (EAS profiles
in `eas.json`) are described in [docs/DEPLOY.md](../docs/DEPLOY.md) §7.

Both use port 8082 (8081 belongs to OTP). Press `w` for the web app (http://localhost:8082), or scan the QR code
with Expo Go. Demo login: any mobile number with code `123456`; `9999999999` is the seeded user whose saved
"college" is COEP.

Backend: from the repo root, `docker compose --profile routing up -d --wait postgres redis otp api`, then
`.\tasks.ps1 seed`. Voice also needs the language service (`docker compose --profile lang up -d lang-service`);
without it the Voice tab says that voice is not available, and Chat and Form still work. The first plan after an
API restart can fail while the route engine warms up: press Retry.

## Web demo (sample data)

The public demo on GitHub Pages is the web build with `WEB_DEMO=true` and `USE_MOCKS=true`
(`.github/workflows/pages.yml`).

```powershell
npm run build:demo     # static export into dist/, base path /multimodal-transportation, 404.html
npm run serve:demo     # serves dist/ as Pages does: http://localhost:8082/multimodal-transportation/
```

- Its backend is `mocks/webDemo.ts`. Answers are recorded in `mocks/samples/` by the backend's own planner on
  committed test data; record them again after a change to planning or wording, from the repo root:
  `docker compose --profile test run --rm --no-deps -v "${PWD}:/srv" tests python -m tests.web_demo_samples`
- The sample sentences are in `src/demo/samples.ts`. Bookings and preferences stay in the browser.
- A banner says on every screen that the data is sample data. Voice, live alerts, push and planning again for
  another time say "Available in the full version". The clock stands at the demo morning (12 Nov 2026, 7:40), so
  samples, tickets and trips agree.
- Nothing changes for `npm start`, `npm run mock` or the app builds.

## Where the backend is (`src/api/config.ts`)

| Where the app runs | API base URL |
|---|---|
| Phone (Expo Go) | `http://<host the app was loaded from>:8001`, taken from the Expo dev server |
| Web | `http://localhost:8001` |
| Either, with `API_BASE_URL` in `frontend/.env` | that value |

Restart `npm start` after changing `.env`. Tunnel mode (`--tunnel`) does not carry the API: set `API_BASE_URL`.

## On an Android phone

1. Install Expo Go for **SDK 58** from https://expo.dev/go (it must match the app's SDK).
2. Put the phone and the PC on the same Wi-Fi, or connect the PC to the phone's hotspot.
3. `npm start`, then scan the QR code from the terminal with Expo Go.
4. If it loads but cannot reach the server, open `http://<PC-IP>:8001/health` in the phone's browser. No answer
   means the PC's firewall: in an **administrator** PowerShell run

```powershell
New-NetFirewallRule -DisplayName "Travel API 8001" -Direction Inbound -Protocol TCP -LocalPort 8001 -Action Allow -Profile Private,Public
New-NetFirewallRule -DisplayName "Expo dev server 8082" -Direction Inbound -Protocol TCP -LocalPort 8082 -Action Allow -Profile Private,Public
```

`Public` is included because Windows often marks a home Wi-Fi or hotspot as public. Remove the rules with
`Remove-NetFirewallRule -DisplayName "Travel API 8001"` when you no longer need them.

## Results screens

- The app shows what `/v1/plan` answered. It never ranks, filters, scores or works out fares. The one sum it does
  is the total on the booking review (cost x passengers, the booking agent's rule); the ticket shows the
  backend's own total.
- A re-plan (language, priorities, refresh, budget, "Use this time") always has a new `request_id`
  (`src/utils/replan.ts`). A form request is repeated as a form. A typed or spoken request is sent again as text,
  because the response does not carry the limits it understood; a new departure time or budget needs a form, so
  those typed limits are then not repeated (the What-if sheet says so).
- Without an LLM key the backend answers Chat and Voice with a question: use the Form tab to reach Results.

## Booking and travel

- Tickets, alerts and the feedback already sent are kept on the phone (`src/store/trips.ts`; MMKV in a
  development build, AsyncStorage in Expo Go and on web). A saved ticket opens without internet. In Expo Go the app
  itself is loaded from the PC, so test offline with the app already open.
- The trip screen asks `GET /v1/alerts` every 30 seconds while it is open. The backend returns each alert once.
- A ticket is "expired" by the real clock; the trip timeline follows the app clock, which the developer's
  **Demo time** switch fixes at 12 Nov 2026, 7:40.
- Delete my data calls `DELETE /v1/me`, then removes everything the app saved and returns to the consent screen.

To try a delay alert, book a trip that leaves soon (Demo time off), open it, and post an event with the service
token from the repo's `.env`:

```powershell
$token = ((Get-Content ..\.env) -match '^SERVICE_TOKEN=')[0] -replace '^SERVICE_TOKEN=', ''
Invoke-RestMethod -Method Post http://localhost:8001/internal/live-events `
  -Headers @{ 'X-Service-Token' = $token } -ContentType 'application/json' `
  -Body '{"live_events":[{"type":"delay","route_id":"PUN:125","delay_min":45}]}'
```

The alert offers "Find another route" only when the delay threatens the trip's "Arrive by" time.

## Push notifications

Push needs an Android development or store build: Expo Go cannot receive it, and the app says so. Create a
Firebase Android app for `dev.travelagent.app`, set `GOOGLE_SERVICES_FILE` in `frontend/.env` to its
`google-services.json` (never committed), build, and set `FCM_SERVICE_ACCOUNT_FILE` for the backend. Without
Firebase the app logs it and relies on the 30-second check.

## Checks

```powershell
npm test            # Jest + React Native Testing Library, incl. the contract test
npm run lint
npm run typecheck
npm run types       # regenerate src/types/generated from ../contracts/agents (commit the result)
npm run fixtures    # refresh mocks/fixtures from ../tests/fixtures
```

## End-to-end flows (Maestro)

```powershell
maestro test -e APP_URL=exp://<PC-IP>:8082 e2e/full_demo.yaml
```

Login, plan, results, route, book, ticket, trip, feedback. The same flow runs on `npm run mock` and against the
real backend. On a phone it needs Maestro, adb and an Android phone or emulator; **it has not been run on one**.

**On the web driver** (Maestro 2.13, headless Chrome, no Android tools; Java 17 or newer):

```powershell
node scripts/maestro-web-flows.js        # writes e2e-web/ with a url instead of the Expo Go appId
maestro test --headless --screen-size 800x2000 -e APP_URL=http://localhost:8082 e2e-web/full_demo.yaml
```

Two limits of that driver: it scrolls only the window, hence the tall screen; and it takes an element's
`aria-label` as its id before `data-testid`, so the `id:` selectors find nothing in a React Native web build. The
Phase 17 runs used a copy of Maestro with `data-testid` moved first in `maestro-web.js` (inside
`lib/maestro-client.jar`, update it with `jar uf`). Without that change the flows stop at the first step.

## Layout

| Folder | Contents |
|---|---|
| `src/app/` | routes: `(auth)` S01-S04; `(tabs)`: `(plan)` S05-S11, `(trips)` S12-S15, Profile S16. S09 and S10 are sheet routes |
| `src/theme/` | design tokens: Pune Street palette, sizes, type scale, Mukta |
| `src/components/ui/` | the UI kit every screen is built from |
| `src/components/`, `src/maps/` | feature components; the map picker and route map (phone and web versions) |
| `src/api/` | `client.ts` (token, refresh, timeout) and one file per area |
| `src/store/` | session (secure store), prefs, plan, trips (tickets, alerts, feedback) |
| `src/hooks/` | queries and actions the screens share |
| `src/utils/` | weights, format, time, request / re-plan / rebook builders, trip and night rules, push |
| `src/i18n/` | `en.json`, `hi.json`, `mr.json` |
| `src/types/` | `generated/` from the contracts; auth request types by hand |
| `mocks/` | mock handlers and fixture copies |

## Design

"Pune Street": rail green, auto yellow and laterite on warm paper, Mukta for Latin and Devanagari, Material Design
Icons, flat cards with 1 px borders. The rules are in the repo's CLAUDE.md ("Design rules"); `design.test.ts` and a
lint rule enforce the main ones. Tabular figures apply to Latin digits only (Mukta has none for Devanagari digits).

## Choices that depend on Expo Go

| Need | In Expo Go | Later, in a development build |
|---|---|---|
| Map | `react-native-maps` + OSM raster tiles (web: Leaflet) | MapLibre |
| Cache and tickets | AsyncStorage | MMKV (used automatically) |
| Push | not available | `expo-notifications` + FCM |
