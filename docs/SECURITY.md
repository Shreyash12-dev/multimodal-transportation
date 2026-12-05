# Security and privacy (Phase 16)

Backend Guide §13, CLAUDE.md rule 10, India's DPDP Act. This describes what the code does today, how it was
checked, and what is still open. It is not an external audit or a penetration test.

## Before going public: read this

1. **Demo login is not authentication.** No SMS provider is integrated. With `DEMO_MODE=true`, anyone who knows
   `DEMO_OTP` can sign in **as any phone number**. A production API refuses to start in demo mode unless
   `ALLOW_DEMO_IN_PROD=true` and the code is its own 8 digits. Use that for a private demo only. With
   `DEMO_MODE=false` and no SMS provider, nobody can sign in.
2. The consent text was written by the developer and has had no legal review. Its grievance contact is the
   placeholder `contact@example.com` until you set `GRIEVANCE_CONTACT` for the app build (`frontend/.env.example`).

## Accounts and tokens

| Item | Behaviour |
|---|---|
| Phone numbers | only `HMAC-SHA256(PHONE_HASH_SECRET, number)` is stored |
| One-time codes | kept as a keyed hash in Redis for 5 min; 5 attempts, counted **before** comparing, so parallel guesses get no extra tries; 5 sends per number per 15 min |
| Access token | JWT, HS256, 15 min; type checked; the user row must still exist |
| Refresh token | 30 days, rotated on each use; revoked atomically; a used one revokes all of the user's tokens |
| Log out | `POST /v1/auth/logout` revokes the phone's refresh token (the app calls it; without a network the token expires on its own) |
| New accounts | committed before the tokens are returned (they were not always: known issue 78) |
| Storage on the phone | secure store; **the web build uses `localStorage`** (development and demos only) |

## Rate limits

Counted in Redis. If Redis is down they **fail open** (planning keeps working); the one-time-code attempt limit
then cannot be checked and login answers 503, except for the demo code in demo mode.

| Call | Limit | Setting |
|---|---|---|
| `/v1/plan`, `/v1/plan/stream` | 30 per user per minute | `PLAN_RATE_LIMIT_PER_MIN` |
| `/v1/voice/upload` | 10 per user per minute | `VOICE_RATE_LIMIT_PER_MIN` |
| `/v1/feedback` (trains the crowd model) | 20 per user per minute | `FEEDBACK_RATE_LIMIT_PER_MIN` |
| `/v1/book` | 20 per user per minute | `BOOK_RATE_LIMIT_PER_MIN` |
| `/v1/places/suggest` | 120 per user per minute | `PLACES_RATE_LIMIT_PER_MIN` |
| code requests | 30 per client address per 15 min | `OTP_REQUEST_IP_LIMIT_15_MIN` |
| code checks, refresh, log out | 120 per client address per 15 min | `AUTH_IP_LIMIT_15_MIN` |
| nginx (production) | 20 requests/s per address (burst 40); `/v1/auth/` 2/s (burst 20) | `deploy/nginx` |

The client address is stored only as a keyed hash. Behind nginx it comes from `X-Forwarded-For`, which nginx
overwrites; the API port must not be reachable except through nginx.

## HTTP

- **CORS**: only `CORS_ORIGINS`; no credentials (the app sends a Bearer token); methods and headers listed;
  `X-Service-Token` is not an allowed header, so a browser page cannot send it. Production accepts `https://`
  origins only (empty for the phone app alone).
- **Headers** on every API answer: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Content-Security-Policy: default-src 'none';
  frame-ancestors 'none'`, `Cache-Control: no-store` unless set; `Strict-Transport-Security` in staging and prod.
- **Size limits**: 64 KB for request bodies (`MAX_BODY_BYTES`), 5 MB for voice uploads (also 30 s, WAV or M4A
  by content); nginx 6 MB.
- Interactive API docs are switched off in staging and prod. `/health` and `/v1/models/status` are public; there
  they omit error texts and the internal ML address.

## Service endpoints

- `POST /internal/live-events` needs `SERVICE_TOKEN` (constant-time comparison). nginx answers 404 for
  `/internal/` from outside; allow a feed's address explicitly if one is needed.
- `GET /metrics` needs the service token in staging and prod, and nginx does not forward it.
- ml-serving, lang-service, OTP, Postgres and Redis have **no authentication of their own** (Postgres has its
  password): in production only nginx publishes ports. The development compose file publishes them on the PC.

## Server-side request forgery (fixed in this phase)

`/v1/plan` with `input_type: voice` used to pass any `audio_url` to the language service, which fetched it: a
signed-in user could make the server request addresses inside its network. Only the API's own signed upload
links are accepted now; they are read from disk and sent as a file.

## Secrets

- Only in environment files, which Git and Docker ignore (`.env`, `deploy/.env.prod`). The committed templates
  hold placeholders; a production API refuses `change-me` values, secrets under 32 characters, the default
  database password, non-https public addresses and non-https CORS origins.
- **History scan** (30 November 2026, 19 commits): gitleaks 8.21.2 found four items, all the fake tokens in
  `tests/fixtures/auth_tokens.json` and its copy in the app's mocks (their signature is the text
  `fixture-signature`); they are allow-listed in `.gitleaks.toml`, and the scan is clean. A second search for
  provider key shapes and key files (`.env`, `.pem`, keystores, service-account files) found nothing else. CI
  scans every push.
- Changing `PHONE_HASH_SECRET` orphans every account. Changing `JWT_SECRET` signs everyone out and breaks
  open voice links.

## Logs

JSON lines with `request_id`. Every string passes `scrub()` (`app/core/logging.py`):

- coordinates are rounded to 3 decimals; Indian mobile numbers become `[phone]`;
- JWTs, Bearer values, signed media links, URL query strings and passwords in URLs are removed;
- the HTTP libraries' request lines and uvicorn's access log are off; one `http_request` line per request
  carries the route template (`/v1/bookings/{booking_id}`), not the path;
- SQL errors are logged without parameter values;
- nginx's access log has no client address, query string or ids; its error log, whose lines would carry both
  address and query, records only critical errors.

The scrubber is a safety net with patterns: it cannot recognise a name or an address written in words. Do not
log request text or place names. The production smoke test found no searched word, coordinate, phone number or
code in the API log or the nginx access log. Docker's logs rotate at 5 x 20 MB per service.

## Personal data (DPDP)

**Consent and purpose**: accepted on first start (S01) and shown again under Profile → About, in English, Hindi
and Marathi: what is used and why, which other services receive something, how long it is kept, how to delete it,
and where to complain.

| Data | Why | Kept | Delete my data |
|---|---|---|---|
| Phone hash, language | account | until deleted | removed |
| Preferences, saved places, device tokens, refresh tokens | ranking, tickets, alerts | until deleted | removed |
| Plan requests (parsed trip, with coordinates) | retry, booking | 90 days | removed |
| Plan results (full answer, transcript) | booking | 24 h | removed |
| Bookings, ratings, alerts | tickets, history | until deleted | removed |
| Voice recordings and spoken answers | understanding, playback | 24 h | removed at once |
| Redis: `journeys:`, `partial:` | booking, clarification | 2 h, 10 min | removed |
| Redis: `routes:{hash}` | re-plans | 2 min | expires (no user in key or value) |
| Redis: code and rate counters (hashes) | abuse limits | up to 15 min | expire |
| Crowd taps | crowd estimates | kept | **kept**: they carry no user id |
| Route choices | ranking model | kept | **kept**: no user id |

`route_choices` holds the `request_id`. While an account exists, that id can be joined to the user through
`plan_requests` or `bookings`; after Delete my data the link is gone, and the export for the ML person drops the
id. The retention jobs run in the **worker**: without it nothing old is removed.

**Sent to other services** (each only when configured): the typed search words to the geocoder; road-trip end
points (4 decimals) to TomTom or HERE; the typed or transcribed request, place names and the facts of the answer
to the LLM provider;
the city centre to Open-Meteo (never a user's location); a device token and the alert text to Firebase. The
phone loads map tiles straight from the tile server, which sees its address.

**Verification**: `tests/integration/test_security_api.py::test_delete_my_data_end_to_end` signs in, saves
preferences and places, registers a device, uploads voice, plans, books, rates, taps crowd feedback and receives
an alert through the real API and database; after `DELETE /v1/me` it finds no row of the user in any table with a
`user_id` column (new tables are included automatically) nor in `plan_results`, `trip_ratings` or `alerts`, no
cached trip, no media folder, and both tokens refused. The anonymous crowd tap is still there.

## Checks in the test suite

`tests/unit/test_security.py` (scrubbing, headers, CORS, body limits, request ids, access lines, metrics access,
voice links), `tests/integration/test_security_api.py` (rate limits, parallel code guesses, log out, token
rotation, device tokens, stream, Delete my data), `tests/unit/test_support_utils.py` (production settings).

## Open items

- SMS provider (DLT-registered sender) for real logins.
- A legal review of the consent text, a real grievance contact (`GRIEVANCE_CONTACT`), and asking for consent again
  when the text changes (today a phone that agreed to the old text is not asked again).
- No dependency vulnerability scan in CI; Python versions float within a major version. `npm audit` reports
  moderate advisories inside Expo's tool chain (Phase 12).
- `python-jose` is pinned to 3.4 or newer; consider moving to PyJWT.
- Database backups are not encrypted by the scripts in `docs/DEPLOY.md`; encrypt them where they are stored.
- The API, worker and ml-serving run as a normal user in production. OTP, Postgres, Redis, nginx and certbot use
  their official images' users, and the language service runs as root.
- Voice files are on a local volume, unencrypted, for up to 24 h.
