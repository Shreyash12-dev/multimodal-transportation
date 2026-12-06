# demo_gtfs: FIXTURE-ONLY dataset for the acceptance demo

The acceptance demo (CLAUDE.md) expects, for Hinjewadi Phase 1 -> COEP at 2026-11-12 07:40:

- Bus PUN:125 + walk, about 38 min, **Rs 35**, boarding stop within about 350 m of the origin.
- Metro + auto, about **Rs 120**, removed as over budget (Rs 100).

The Phase 4 Pune data (`ml/TravelAI/01_data/interim/gtfs/`, built by `build_gtfs_pune.py`) reproduces the bus side.
Two things differ from the demo:

- **Boarding and ride time match:** the boarding stop PUN:S_2231 is about 230 m from the origin, the 07:50 trip
  PUN:125_0750_01 runs, and Ph1 -> COEP takes about 38 min.
- **Bus fare:** the PMPML stages from 1 Jun 2025 (Rs 10 per 5 km, reported in the press) make the 18.3 km ride
  **Rs 40**, not Rs 35.
- **Metro + auto:** no metro reaches Hinjewadi today. The real Metro + auto option is an auto to PCMC
  (about 10 km) plus the Purple Line, roughly **Rs 200**, not Rs 120.

So this folder keeps the demo numbers fixed for the tests:

- `fare_rules.csv` is the Phase 2 provisional fare table: an 18.6 km bus ride costs Rs 35 and the auto meter is
  Rs 26 + Rs 17.14/km.
- The GTFS holds route 125: the weekday trips passing Ph1 between 07:05 and 08:50, copied from the built feed.
- It also holds **L3F**, a fixture-only metro (Balewadi Stadium -> Pune University -> Civil Court). It is modelled
  on the planned Hinjewadi-Shivajinagar Line 3, whose opening is not confirmed. An auto from the origin to Balewadi
  Stadium (4.3 km x 1.3 road factor = Rs 97) plus the metro (11.5 km = Rs 25) gives Rs 122.
- `expected.json` has the numbers that `tests/e2e/test_demo_data.py` asserts. Phase 8's `test_demo_request.py`
  uses the same files.

Never load this folder into the real database.
