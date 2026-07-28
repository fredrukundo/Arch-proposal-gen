# Dar.AI — Phase A & B Summary: What We Built and Why

## In one sentence

We built and validated the two pieces of Dar.AI that answer "given this
plot and this zoning, what's the biggest building you're legally allowed
to build, and how would that turn into actual apartments?" — using real
Moroccan zoning and unit-mix data, cross-checked against real buildings,
not assumptions.

## What we achieved

1. **Digitized real zoning data for 9 Moroccan cities** from your source
   spreadsheet into clean, usable CSVs (COS/CES/height/setbacks per
   neighbourhood).
2. **Built the calculation engine** (`compute_buildable_envelope`) that
   turns a plot + its zoning rules into: how much ground you can cover,
   how much total floor area you're allowed, and how many floors that
   works out to.
3. **Found and fixed a real modeling gap**: our first version matched
   2 of 3 real Casablanca test plots. The third (a small, narrow plot)
   was wrong — R+3 predicted, R+4 actually correct. By comparing against
   a second, independently-built implementation, we found the missing
   rule (setback erosion competing with the ground-coverage rule, plus
   deriving floor height from the zone's own numbers instead of a fixed
   assumption) and fixed it. **All three real test plots now match
   exactly.**
4. **Built a boss-readable output**: a script that takes one plot ID and
   produces a clean JSON report with a plain-English explanation of
   *why* the numbers came out the way they did — not a technical data
   dump.
5. **Documented what we don't know yet**, on purpose: one real project
   (Dar Sala) was built taller than our model says is legally possible.
   We don't have a confirmed explanation for that gap. Rather than
   guessing, it's flagged clearly in the code so nobody mistakes an
   open question for a solved one. (One lead worth knowing about: the
   zoning data itself labels this neighbourhood a "Densifying TOD
   [transit-oriented development] near Salé-Ville station" — TOD zones
   commonly carry real density bonuses. Unconfirmed so far; following up
   for source documentation.)
6. **Built the unit-mix convention table** for all 9 Moroccan cities
   (`data/unit_mix/morocco/*.json`) — the data Step 3 needs to turn
   "how much can be built" into "how many studios, 1BRs, etc." One city
   (Salé) is real data extracted from the Dar Sala project itself, with
   every internal inconsistency in the source document (conflicting
   unit sizes, a contradiction about the ground floor's use) flagged
   rather than quietly resolved. The other 8 are an explicit Daba.Dar
   company estimate for an affordable-housing product line — clearly
   labeled as an estimate throughout, not dressed up as real data.
7. **Built the massing & unit-mix engine** (Step 3): takes what Step 2
   produces and a city's unit-mix table, and works out an actual program
   of units per floor. Validated **exactly** against the real Dar Sala
   numbers — every real floor's unit count (1 apartment + 1 bigger
   apartment + 2 studios per typical floor, 1 penthouse on top) comes out
   of the engine precisely, using a formula choice (net area = gross ×
   efficiency ratio) that was tested against the real numbers rather
   than assumed from an ambiguous spec description.
8. **Wired both steps together**: one command now produces a full
   report — legally buildable envelope AND a proposed unit program — for
   any plot, in one JSON file.

## How we got there

The approach throughout: **never trust a formula until it's checked
against a real, known-correct example.** Every rule in this engine
(ground-coverage limits, floor-area limits, height limits, which one
wins when they conflict) was verified against actual Casablanca
buildings before being accepted — not derived from theory alone. When
something didn't match, we treated the mismatch as a signal to
investigate, not something to quietly force into agreement.

## Files, in short

| File | What it does |
|---|---|
| `dar_ai/schemas.py` | Defines the data shapes: a zoning rule set, a rectangular plot, and the calculation result (Step 2). |
| `dar_ai/envelope.py` | How much can be built on a given plot under given zoning. Step 2's core logic. |
| `dar_ai/config_loader.py` | Reads a city's zoning CSV and pulls out the rules for one specific neighbourhood. |
| `dar_ai/massing_schemas.py` | Defines the data shapes for the unit-mix convention table and the resulting unit program (Step 3). |
| `dar_ai/unit_mix_loader.py` | Reads a city's unit-mix convention file. |
| `dar_ai/massing.py` | Turns "how much can be built" into "how many units of what kind, per floor." Step 3's core logic. |
| `dar_ai/__init__.py` | Makes all of the above usable as one importable package. |
| `data/zones/morocco/*.csv` | The real, digitized zoning rules — one file per city, one row per neighbourhood. |
| `data/plots/morocco/*/*.csv` | Test plots (some real, some illustrative) used to validate the engine works correctly. |
| `data/unit_mix/morocco/*.json` | The unit-mix convention per city — one real (Salé, from Dar Sala), eight company estimates. |
| `tests/test_envelope.py` | Automated checks confirming Step 2's numbers match real, known-correct examples. |
| `tests/test_massing.py` | Automated checks confirming Step 3's numbers match the real Dar Sala unit counts. |
| `scripts/generate_plot_report.py` | Takes one plot ID, runs both steps, and writes a readable report to `output/`. |
| `scripts/split_zoning_xlsx.py` | Optional tool to regenerate the city CSVs if the source spreadsheet changes. |
| `output/*.json` | Generated reports — the actual output you'd show someone, not source code. |

## What's next

Steps 2 and 3 of the overall pipeline are done and validated. The next
piece is **Grasshopper generation** (Step 4) — turning the unit program
into actual dimensioned floor plans, sections, and an isometric view.
Unlike Steps 2-3, this isn't something we can just write in Python: it
needs Rhino/Grasshopper (licensed CAD software) running somewhere, plus
a computational designer to build the actual drawing logic inside
Grasshopper's visual editor. That infrastructure doesn't exist yet in
this environment, so the next concrete step is standing that up before
more of Step 4 can be built here.