# Dar.AI — Phase A: Zoning Envelope Calculator

Step 2 of the Architectural Proposal agent pipeline. Deterministic, no LLM,
no CAD engine — pure Python, zero external dependencies.

## What's here (verified working)

```
dar_ai/
  schemas.py          # ZoningConfig (COS/CES-based), BuildableEnvelope dataclasses
  envelope.py          # compute_buildable_envelope() — the core logic
  config_loader.py      # loads a neighbourhood's zoning row from data/zones/morocco/<city>.csv
data/
  zones/morocco/            # real digitized zoning, one CSV per city (9 cities)
  plots/morocco/<city>/       # test plots (real and/or synthetic — see notes per file)
scripts/
  generate_plot_report.py       # produces a readable per-plot JSON report in output/ — see below
  split_zoning_xlsx.py            # optional, only needed to regenerate data/zones/morocco/*.csv from the source xlsx
tests/
  test_envelope.py             # validated against real Casablanca + Salé plots
output/
  <plot_id>.json                # generated reports — not committed source, produced by the script below
```

Run the tests:
```bash
python3 tests/test_envelope.py
```
No pip install required — this deliberately runs anywhere.

Generate a readable, boss-facing report for one plot:
```bash
python3 scripts/generate_plot_report.py CASA-MAA-001
```
Finds the plot by scanning every `data/plots/morocco/*/*.csv`, loads its
neighbourhood's zoning, runs the calculator, prints the result, and
writes it to `output/<plot_id>.json` — a readable JSON with a
plain-English `explanation` sentence, not a raw dataclass dump.
**Confirmed correct** against expectations (matches, matching the
independent implementation's `current_utilization_pct` and footprint
numbers exactly for CASA-MAA-001).

## The model, in one paragraph

`ces_footprint_m2 = ces_calc × parcel_area`, `setback_footprint_m2 =`
(width − front − rear) `×` (depth − 2×side), `footprint_area_m2 = min()`
of the two — small/narrow plots are often setback-bound, larger ones
often CES-bound. `max_gfa_m2 = cos_calc × parcel_area`,
`max_floors_by_gfa = floor(max_gfa_m2 / footprint_area_m2)`,
`max_floors_by_height = zone's explicit max_levels if set, else
floor(max_height_m / 3.3)`, and `max_levels = min()` of the two — the
strictest constraint always wins, confirmed against all three real
Casablanca Maarif test plots (see Phase A checklist below for the one
remaining known discrepancy).

## Phase A checklist

- [x] `ZoningConfig` / `RectangularParcel` / `BuildableEnvelope` schemas
      (COS/CES-based, dual-footprint)
- [x] Envelope calculator: footprint = min(CES×area, setback-eroded
      width×depth); floors = floor(GFA/footprint) capped by
      zone max_levels (or floor(height/3.3) as fallback); strictest wins
- [x] Config loader reading real city CSVs (`data/zones/morocco/`) by
      exact neighbourhood match, resolving max_levels from both the
      gabarit column AND any higher cap in its parenthetical note
- [x] Validated against **all three** real Casablanca Maarif test plots
      (188/423/1200 m² → R+4/R+3/R+3, all exact) and running cleanly
      across all 6 Salé neighbourhoods
- [x] `scripts/generate_plot_report.py` — readable per-plot JSON output
      for non-technical stakeholders, confirmed correct
- [x] ~~Open discrepancy #1~~ **RESOLVED**: CASA-MAA-001 now matches R+4.
      The missing piece was the setback-eroded footprint competing with
      the CES-derived one (governs on narrow plots), plus deriving
      floor-to-floor height from `max_height_m / max_levels` instead of
      a fixed 3.3m. Confirmed against a second independently-built
      implementation's output. See `envelope.py` docstring for the full
      derivation.
- [ ] **Open discrepancy #2** (still unresolved): Dar Sala (Tabriquet,
      Salé, 509 m²) — model still predicts far below the ~R+6 actually
      built. No confirmed bonus/derogation mechanism yet — do not invent
      one. Revisit if a second real built project's actual-vs-baseline
      gap becomes available for comparison. See `envelope.py` docstring.
- [ ] The axis assignment (front/rear reduce `width_m`, side reduces
      `depth_m`) was reverse-engineered from one verified case, not
      derived from first principles — worth confirming it holds for a
      differently-oriented plot before trusting it universally.
- [ ] Phase A.2 (see below) — only needed once you have parcels with

      real irregular boundary polygons, not just a surface area number

## Data layout in this repo

```
data/
  zones/morocco/<city>.csv                  # zoning per neighbourhood (COS/CES/height/setbacks)
  plots/morocco/<city>/<name>.csv             # test plots (real and/or synthetic, clearly labeled)
```
`data/zones/morocco/casablanca.csv`'s Maarif rows and `sale.csv`'s six
neighbourhoods are the ones currently backed by test plots:
`data/plots/morocco/casablanca/maarif_plots.csv` and
`data/plots/morocco/sale/sale_plot.csv`. Only some rows in the Salé
plot file are real (the Tabriquet/Dar Sala row) — the rest are
synthetic, generated to exercise the calculator across all six
neighbourhoods; treat their current_floors/current_gfa values as
illustrative, not survey data.

**Housekeeping**: delete `data/zoning_config_example.json` if it's
still sitting in your tree — it was the original placeholder before
real zoning data existed, nothing in the codebase reads it anymore.

## Phase A.2 — arbitrary polygon boundaries (not built yet)

**Correction from an earlier version of this README**: this section
previously claimed the envelope calculation was pure area-math and
didn't need real parcel dimensions. That's no longer true — the
setback-eroded footprint (one of the two footprint derivations, see
"The model" above) genuinely needs `width_m`/`depth_m`, not just area.
For a *rectangular* parcel that's already handled (`RectangularParcel`).
For an *irregular* polygon boundary, you'd need true polygon offsetting
to compute the setback-eroded footprint correctly — rectangular erosion
doesn't generalize to an arbitrary shape. Spec for when you're ready:

1. **Dependencies**: `shapely` (polygon geometry, negative buffer for
   setback erosion) and `pyproj` (coordinate reprojection).
2. **Critical correctness point**: GeoJSON coordinates are typically
   WGS84 (lat/lon, in degrees). Running a `shapely.buffer(-3)` directly
   on those coordinates would offset by 3 *degrees*, not 3 meters — a
   catastrophic silent error. Reproject to a local metric CRS first
   (Morocco: UTM zone 29N, EPSG:32629), do the setback offset there,
   then reproject back to WGS84 only if you need to store/display the
   result geographically.
3. **Function shape**: `compute_polygon_envelope(boundary_geojson: dict,
   zoning: ZoningConfig) -> BuildableEnvelope` — same output type as the
   rectangular path (still needs a `ces_footprint_m2` from the polygon's
   area, and a `setback_footprint_m2` from the eroded polygon's area,
   governing = min of the two, same as `envelope.py` already does).
4. **Test plan**: same discipline as A.1 — pick one real or
   representative irregular parcel, hand-verify the expected eroded
   footprint area, and assert against it.

I didn't build this now because it requires packages this environment
can't install or verify without network access — I'd rather hand you a
precise spec than unverified guesses at a CRS-sensitive calculation.