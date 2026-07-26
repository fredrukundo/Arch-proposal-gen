# Dar.AI — Phase A Summary: What We Built and Why

## In one sentence

We built and validated the piece of Dar.AI that answers "given this
plot and this zoning, what's the biggest building you're legally allowed
to build?" — using real Moroccan zoning data, cross-checked against
real buildings, not assumptions.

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
   open question for a solved one.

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
| `dar_ai/schemas.py` | Defines the data shapes: a zoning rule set, a rectangular plot, and the calculation result. |
| `dar_ai/envelope.py` | The actual calculation: how much can be built on a given plot under given zoning. This is the core logic. |
| `dar_ai/config_loader.py` | Reads a city's zoning CSV and pulls out the rules for one specific neighbourhood. |
| `dar_ai/__init__.py` | Makes the above three usable as one importable package. |
| `data/zones/morocco/*.csv` | The real, digitized zoning rules — one file per city, one row per neighbourhood. |
| `data/plots/morocco/*/*.csv` | Test plots (some real, some illustrative) used to validate the engine works correctly. |
| `tests/test_envelope.py` | Automated checks confirming the engine's numbers match real, known-correct examples. |
| `scripts/generate_plot_report.py` | Takes one plot ID, runs the calculation, and writes a readable report to `output/`. |
| `scripts/split_zoning_xlsx.py` | Optional tool to regenerate the city CSVs if the source spreadsheet changes. |
| `output/*.json` | Generated reports — the actual output you'd show someone, not source code. |

## What's next

This calculator (Step 2 of the overall pipeline) is done and validated.
The next piece is the **massing & unit-mix engine** (Step 3) — it takes
what this calculator produces (how much can be built) and turns it into
an actual program of units (how many studios, how many apartments, what
sizes) using a separate set of market-convention data we scoped earlier
but haven't built yet.