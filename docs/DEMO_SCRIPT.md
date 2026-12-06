# Demo script: five minutes

For presenting the project. Every input is written out. Numbers are what the loaded Pune data gave on this build;
times of day in the live parts depend on when you present.

## Before the audience arrives (about 5 minutes)

```powershell
docker compose --profile routing --profile ml up -d --build --wait postgres redis otp ml-serving api worker
.\tasks.ps1 seed
cd frontend; npm start          # then press w; narrow the browser to a phone width, or use Expo Go on a phone
```

Open a second PowerShell window in the repo folder for the two commands used later.

1. Log in with mobile `9999999999`, code `123456`. (A number gets 5 codes per 15 minutes: don't log in and out
   repeatedly while rehearsing.)
2. Plan one trip and throw it away. The first request after a start is slower while the route engine warms up; if
   it fails, press **Retry**.
3. Language **English**. On Plan:
   - **From** → type `Hinjewadi Phase 1` → pick the first result. **Do not skip this:** with location on, the trip
     would start wherever you are presenting.
   - **To** → type `college` → pick **COEP Technological University** (the saved place).
   - Switch on **Demo time** at the bottom (12 Nov 2026, 7:40 AM).

The live parts (booking and delay alert) need a bus that is still running: **present between about 06:00 and
22:00**.

## 0:00 The problem (30 s)

Say: *"I'm in Hinjewadi. I have 100 rupees, I must reach college by 9, and I don't want to walk much. Maps tell me
what is fastest. I need what fits."*

## 0:30 The request (60 s)

1. **Chat** tab → tap the English example, or type:
   `I have Rs 100, need to reach college by 9 AM, and don't want to walk much`
2. **Find routes** → straight to the results.
   *Point out:* no LLM key is needed for this. A rule-based reader in code picks out the budget (Rs 100), the
   deadline (9 AM), the walking wish and "college" (the saved place); it never makes up a number the sentence
   does not contain. With an LLM key the LLM reads the sentence first and the rules are the fallback.
   (The **Form** tab gives the same result: chip **Budget** → `100`, chip **Arrive by** → `09:00`.)

On **Results**, point out:

- the explanation: *Best: Bus 125, 790 m walk. Rs 40, about 53 min, arriving around 8:33 AM* … *Auto + Metro was
  removed: about Rs 237 is over your Rs 100 limit.* Every number in it comes from a facts list built in code;
- the first card: walk → bus 125 → walk, ₹40, **est.** tags on crowd, seat chance and safety, **Leave by 7:55 AM**;
- the yellow banner: the app says what it does not know (no live bus data, no live traffic);
- the **Removed** tab: three options named by their modes (Auto, Cab, Auto + Metro Purple), each **Over budget**.

## 1:30 The route (30 s)

**Ranked** → **View route**. *Point out:* the map and stops, the step-by-step times, safety factors, accessibility
shown as **Unknown** when OpenStreetMap does not say, and **How we estimated this** (rule-based versions, named).
Go back.

## 2:00 Wait or take this bus? (40 s)

Tap **Next-bus advice** on the first card: the next buses with crowd and seat chance, tagged **Schedule based**.
Close the sheet. In the second window:

```powershell
.\tasks.ps1 demo-wait
```

*Say:* "No operator here publishes live positions, so I **simulate** an 8-minute delay on the first bus." (This runs
on its own morning, Tue 17 Nov, in the university exam window: on the demo's ordinary Thursday the crowd only
builds up through the peak, so a later bus is never emptier and the advice rightly stays "take this bus".) The advice
changes from **take_now** to **wait +7 min, next bus less crowded** (High → Medium). The rule is plain code: crowd
drops a level, the wait is short, and the deadline still holds.

## 2:40 Marathi and Hindi (30 s)

On Results tap **मराठी**: labels, digits and the explanation change; then **हिन्दी**, then back to **English**.

Optional, on Plan → Chat, a typed Marathi request goes straight to Marathi results (no LLM key needed):
`माझ्याकडे शंभर रुपये आहेत, मला सकाळी ९ वाजेपर्यंत कॉलेजला पोहोचायचे आहे`

## 3:10 Leave later? (30 s)

**What-if** tab → **Leave +20 min**: the trip now takes 1 h 1 min, because the 8:05 bus is missed.
Point at **Latest safe departure 7:55 AM**. Tap **Use this time** → *No route fits all your limits … arrives around
9:01 AM* with the closest options and **Raise budget** / **Edit weights**. The app does not hide a bad answer.

## 3:40 Book, travel, get warned (60 s)

1. Plan tab → switch **Demo time off** → **Form** tab → chip **Arrive by** → a time about **75 minutes from now**
   (24-hour, for example `18:45`) → **Find routes**.
2. On the card with bus 125: **View route** → **Book** → **+** (2 passengers) → **Confirm demo booking**.
3. *Point out:* the **Demo ticket** watermark cannot be switched off, and the ticket is saved on the phone.
   **Open trip.**
4. In the second window, send the delay:

   ```powershell
   $token = ((Get-Content .env) -match '^SERVICE_TOKEN=')[0] -replace '^SERVICE_TOKEN=', ''
   Invoke-RestMethod -Method Post http://localhost:8001/internal/live-events `
     -Headers @{ 'X-Service-Token' = $token } -ContentType 'application/json' `
     -Body '{"live_events":[{"type":"delay","route_id":"PUN:125","delay_min":45}]}'
   ```

5. While the trip screen polls (up to 30 s), do step 4:40. The alert says the bus is late and, because the deadline
   is now at risk, offers **Find another route**. Each booking gets a given alert once.

Offline ticket: on a phone, open the ticket and switch on airplane mode. In a desktop browser, block
`localhost:8001` in the developer tools and reload the ticket page.

## 4:40 Feedback and privacy (20 s)

- Plan → **Rate your last ride** (or Trips → a past ride → **Rate this ride**): **Standing**, then **Yes**. Two
  taps; stored without a name, and it is the crowd model's training data. (No past ride yet? Book one with Demo time
  on: it counts as finished.)
- **Profile** → scroll to the consent text, then **Delete my data** → show the confirmation and **Cancel** (it
  would delete the demo account).

## If there is time

- **Mumbai:** From `Andheri Station`, To `Bandra Kurla Complex`, Form tab: train + bus, bus, metro + auto.
- **Nashik:** From `Nashik CBS`, To `Nashik Road`: auto and cab beside bus 203I. Thinnest data: say so.
- **Sliders:** Priorities → **Fastest**: a cab moves to the top. **Cheapest**: bus 125.
- http://localhost:8001/docs and http://localhost:8001/v1/models/status for the API and the model versions.

## Say it before someone asks

| Question | Answer |
|---|---|
| Are the models real? | The serving versions are rules. Trained versions exist but learned from simulated data. |
| Is the timetable official? | No. Built from published route lists, headway based. |
| Is booking real? | No payment, no operator. Every ticket says Demo. |
| Is live bus data real? | There is none. The delays in this demo are simulated by hand. |
| Does the LLM decide? | No. It only reads the request and words the answer; code routes, filters and ranks. |

## If something goes wrong

| Symptom | Do |
|---|---|
| An error, or no routes, right after a start | wait 10 s, **Retry** |
| The bus is missing and a banner says some information is incomplete | the route engine was slow (a busy PC): close heavy programs, **Refresh results** |
| The trip starts somewhere else | set **From** to `Hinjewadi Phase 1` again |
| Cannot log in, "Please wait" | 15-minute code limit: use another number (the saved "college" is only on `9999999999`) |
| Browser shows made-up looking data and "mock" under Developer | the dev server was started with `npm run mock`: restart with `npm start` |
| No bus in the live part | it is outside service hours: show the ticket from a Demo time booking and skip the alert |
| No backend at all | `npm run mock`: the whole app on fixture data (say that it is) |
