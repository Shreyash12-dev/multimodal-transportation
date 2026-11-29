# frontend/: the travel app (Expo SDK 58, TypeScript)

`travel-app/` of Frontend Guide §10. It talks only to the backend under `/v1/`; ranking, filtering and scoring
stay on the server. Screens S01-S10 are built; Booking (S11), Trips and Profile are placeholders.

## Requirements

Node 22.13+, 24.3+ or 26 (Expo SDK 58 does not run on Node 20). `npm install` once.

## Run

```powershell
cd frontend
npm run mock      # no backend: every call is answered from the backend fixtures
npm start         # against the backend on port 8001
```

Both use port 8082 (8081 belongs to OTP). Press `w` for the web app (http://localhost:8082), or scan the QR code
with Expo Go. Demo login: any mobile number with code `123456`; `9999999999` is the seeded user whose saved
"college" is COEP.

Backend: from the repo root, `docker compose --profile routing up -d --wait postgres redis otp api`, then
`.\tasks.ps1 seed`. Voice also needs the language service (`docker compose --profile lang up -d lang-service`);
without it the Voice tab is disabled. The first plan after an API restart can fail while the route engine warms
up: press Retry.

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

- The app shows what `/v1/plan` answered. It never ranks, filters, scores or works out fares.
- A re-plan (language, priorities, refresh, budget, "Use this time") always has a new `request_id`
  (`src/utils/replan.ts`). A form request is repeated as a form. A typed or spoken request is sent again as text,
  because the response does not carry the limits it understood; a new departure time or budget needs a form, so
  those typed limits are then not repeated (the What-if sheet says so).
- Without an LLM key the backend answers Chat with a question: use the Form tab to reach Results.

## Checks

```powershell
npm test            # Jest + React Native Testing Library, incl. the contract test
npm run lint
npm run typecheck
npm run types       # regenerate src/types/generated from ../contracts/agents (commit the result)
npm run fixtures    # refresh mocks/fixtures from ../tests/fixtures
```

`e2e/*.yaml` are Maestro flows for Expo Go.

## Layout

| Folder | Contents |
|---|---|
| `src/app/` | routes: `(auth)` S01-S04, `(tabs)` Plan (S05-S10) / Trips / Profile; S09 and S10 are sheet routes |
| `src/theme/` | design tokens: Pune Street palette, sizes, type scale, Mukta |
| `src/components/ui/` | the UI kit every screen is built from |
| `src/components/`, `src/maps/` | feature components; the map picker and route map (phone and web versions) |
| `src/api/` | `client.ts` (token, refresh, timeout) and one file per area |
| `src/store/` | session (secure store), prefs, plan |
| `src/utils/` | weights, format, time, request and re-plan builders, response lookups, model labels |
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
| Cache | AsyncStorage | MMKV (used automatically) |
| Push permission | not available on Android | `expo-notifications` + FCM |
