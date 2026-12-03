# Dar.AI — Development Engine (Phase A & B) + Design Brief (Phase C1)

The Python side of the Architectural Proposal pipeline, per
`MVP/Architectural_Proposal_MVP_Updated.md` (the current master spec):
Phase A (zoning envelope) and Phase B (massing/unit program) form the
**Development Engine**; Phase C1 packages its output as a **Development
Program** and turns it into an **Architectural Design Brief** for
Grasshopper. Deterministic, no LLM, no CAD engine — pure Python, zero
external dependencies. (Older docs call Phase A/B "Steps/Stages 2 and 3".)

## Setup

Requires Python 3.11+ (stdlib only — nothing in `dar_ai/`, `tests/`, or
`scripts/` needs a third-party package today). Use a virtual environment
so nothing installs globally on your machine:

```bash
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt   # currently empty; see the file for what's coming
```

`requirements.txt` is intentionally empty right now — it's there so
future dependencies (`shapely`/`pyproj` for Phase A.2, an HTTP client
if/when a Rhino.Compute client is needed — deferred by the updated MVP
until the local Grasshopper definition is stable) have one place to land instead of
getting installed ad hoc. `.gitignore` already excludes `.venv/` and
`__pycache__/`, so a clone + the three commands above is the full setup
for a new teammate.

## What's here (verified working)

```
dar_ai/
  schemas.py          # ZoningConfig (COS/CES-based), BuildableEnvelope dataclasses -- Phase A
  envelope.py          # compute_buildable_envelope() — the core Phase A logic
  config_loader.py      # loads a neighbourhood's zoning row from data/zones/morocco/<city>.csv
  massing_schemas.py     # UnitMixConvention, MassingProgram, and related dataclasses -- Phase B
  unit_mix_loader.py      # loads a city's unit-mix convention from data/unit_mix/morocco/<city>.json
  massing.py               # compute_massing_program() — the core Phase B logic
  development_program.py    # DevelopmentProgram: Phase A/B output packaged as a stable contract
  design_brief_schemas.py    # ArchRuleLibrary, RuleValue, DesignBrief dataclasses -- Phase C1
  design_brief.py             # load_arch_rules(), build_design_brief(), validate_design_brief() (QC Layer 1)
data/
  zones/morocco/            # real digitized zoning, one CSV per city (9 cities)
  plots/morocco/<city>/       # test plots (real and/or synthetic — see notes per file)
  unit_mix/morocco/             # unit-mix convention, one JSON per city (9 cities) -- see Phase B below
  arch_rules/affordable_midrise.json  # architectural rule library for the Design Brief -- see Phase C1 below
scripts/
  generate_plot_report.py       # produces a readable per-plot JSON report in output/ — see below
tests/
  test_envelope.py             # Phase A: validated against real Casablanca + Salé plots
  test_massing.py               # Phase B: validated against real Dar Sala per-floor unit counts
  test_design_brief.py           # Phase C1: program packaging + Design Brief QC Layer 1
output/
  <plot_id>.json                # readable report — not committed source, produced by the script below
  <plot_id>.program.json         # Development Program (machine-readable contract)
  <plot_id>.brief.json           # Architectural Design Brief (what Grasshopper reads)
```

Run the tests:
```bash
python3 tests/test_envelope.py
python3 tests/test_massing.py
python3 tests/test_design_brief.py
python3 tests/test_geometry_result.py
python3 tests/test_floorplan_qc.py
python3 tests/test_levels_details.py
python3 tests/test_floorplan_generator.py
python3 tests/test_proposal_sheet.py
python3 tests/test_building_model.py
python3 tests/test_plan_adjustment.py
```
Phase C2 hand-off (for the Grasshopper designer): `handoff/c2_grasshopper/`
holds sample briefs, a field guide and the proposed return contract
(`dar_ai/geometry_result.py` — structural loader only, no design QC yet).
Rebuild it with `python3 scripts/build_handoff_pack.py`.

QC Layer 2 (`dar_ai/floorplan_qc.py`): `run_floorplan_qc(result, brief)`
checks a loaded Geometry Result against the brief — program match,
envelope, core, circulation, units, rooms, overlaps, area budget — and
returns findings. Severity follows the rule's status (`verified`/
`configured` → fail, `estimated` → warning); the only tolerance is
rounding. Run with
`python3 scripts/run_floorplan_qc.py <result.json> <plot_id>`, which writes
`output/<plot_id>.qc.json`. No Grasshopper output exists yet, so it is
tested on fixtures only.

LEVELS DETAILS table (`dar_ai/levels_details.py`): `build_levels_details(program)`
arranges a Development Program into the per-level table of the reference
deck's page 3 (same columns; identical consecutive levels merged as
"(Level 1)x4"). Presentation only — nothing is recomputed.
`scripts/generate_plot_report.py` writes it as
`output/<plot_id>.levels_details.html` and `.json`.
`python3 scripts/build_dar_sala_reference_table.py` builds the same table
for the hand-built Dar Sala fixture and prints every cell that differs from
the architect's page-3 table (a reference comparison, not a zoning result).

Block floor plan (`dar_ai/floorplan_generator.py`, since 2026-11-11):
`python3 scripts/generate_floorplan.py <PLOT_ID> [--rhino]` places the stair
core, the landing and one measured block per unit on the typical floor, by
fixed rules from the Design Brief (no AI model draws), then loads the result
as a Geometry Result, runs QC Layer 2 on it and draws it:
`output/<plot_id>.geometry.json`, `.qc.json`, `.plan.svg`, and with `--rhino`
also `.plan.pdf` / `.dxf` / `.3dm` drawn by Rhino. It covers landing-access
floors with up to four units; anything else is reported as "not placed" and
fails QC rather than being drawn. Floor area the unit program does not use
is shown as "unassigned common area". Each unit is then divided into the
rooms of its room list (`dar_ai/room_layout.py`: living room, bedrooms, hall,
kitchen, bathroom, WC; or a studio's main room, open kitchen zone and
bathroom), with partitions and one window per daylit room; a unit that fits
no room template gets no rooms and a warning. The layout decisions are Dar.AI
assumptions awaiting architect confirmation (see the module docstrings).
Doors (entrance and internal, with a check that every room can be reached
from the landing) and dimension chains are drawn.

Architectural Proposal sheet (`dar_ai/proposal_sheet.py`, since 2026-11-11):
`python3 scripts/generate_proposal_sheet.py <PLOT_ID> [--title "Name"]`
assembles one landscape page in the look of the reference deck's page 3 —
site plan, key figures, schematic section, the floor plan, the LEVELS
DETAILS table, a room schedule and a status panel — as
`output/<plot_id>.proposal.svg`, `.pdf` and `.png` (PDF/PNG via a hidden
Edge or Chrome). Presentation only: every number comes from the earlier
steps. Renders, isometric and interior views are not produced; the sheet
names them as missing.

3D massing model (`dar_ai/building_model.py`, since 2026-11-13):
`python3 scripts/generate_building_model.py <PLOT_ID> [--rhino]` stacks the
above-ground levels into a volume model — window openings come from the
generated floor plan; floors without a layout stay plain — and draws its
isometric view: `output/<plot_id>.model.svg` and `.model.json`, and with
`--rhino` a Rhino 3D file `.model.3dm` and a shaded picture `.model.png`.
It also writes `output/<plot_id>.elevations.svg`, the street and rear
elevations as line drawings (named after the street, not the compass: the
plot data has no street bearing). The proposal sheet shows the isometric
view and both elevations. It is a massing model: no facade design,
balconies, materials or roof design.

`HOW_IT_WORKS.md` explains the whole chain in plain words, step by step with
the file that does each step, including exactly how Rhino is started and
what is passed to it. `--keep-job` on `generate_floorplan.py` /
`generate_building_model.py` keeps the job file handed to Rhino
(`output/<plot>.plan.rhino_job.json` / `.model.rhino_job.json`).

Corridor layouts (`dar_ai/corridor_layout.py`, since 2026-11-23): when
the landing layout does not fit (more than four units per floor, or a
shallow floor), the generator tries a double-loaded corridor (street and
rear rows) and a single-loaded corridor (one street row), adding a second
stair only if one stair cannot keep every door within 15 m. A CES-governed
footprint gets a proposed plate (full frontage, reduced depth;
`unit_placement.ces_footprint_shape`). 16 of the 20 test plots are placed.

Plan-adjusted numbers (`dar_ai/extra_unit_options.py`,
`dar_ai/plan_adjustment.py`, since 2026-11-23): after a floor is laid out,
each leftover area is checked for one more flat of the floor's mix (walls,
area range, facade, depth, door, travel distance, rooms). A flat that fits is
ADDED to the plan and to the building's numbers (program, brief, Levels
Details, checks; parking re-sized), with the unit calculation's own count kept
beside it. Every remaining leftover gets a use: storage, technical cupboard,
shaft or enclosed. `run_design(program, rules)` is the one entry point all
commands use.

Direction since 2026-11-11: no Grasshopper designer is hired. The floor-plan
layout logic will be written in Python here and Rhino called automatically
to draw; the brief, the Geometry Result contract and QC Layer 2 stay as the
generator's input, output and check (see CLAUDE.md, Buckets 7-12).

Rhino connection test (needs Rhino 8/9 installed; opens a Rhino window for
about 15 s; not part of the regular tests):
`python3 scripts/rhino_smoke_test.py` makes Rhino draw a plot's buildable
floor outline from its brief, save a `.3dm` and export PDF + DXF;
`python3 scripts/rhino_smoke_test.py --test grasshopper` makes Rhino load
Grasshopper, open a `.gh`, feed it the brief's numbers and read the result
back. Results go to `output/rhino_test/`. The scripts that run inside Rhino
are in `rhino/`. Both passed on 2026-11-11 (Rhino 9 evaluation copy).

No pip install required — this deliberately runs anywhere.

Generate a readable, boss-facing report for one plot:
```bash
python3 scripts/generate_plot_report.py CASA-MAA-001
```
Finds the plot by scanning every `data/plots/morocco/*/*.csv`, loads its
neighbourhood's zoning, runs the envelope calculator, loads that city's
unit-mix convention, runs the massing engine, and writes the combined
result to `output/<plot_id>.json` — a readable JSON with plain-English
`explanation` sentences at both stages, not a raw dataclass dump.
**Confirmed correct** against expectations (matches the independent
implementation's `current_utilization_pct` and footprint numbers exactly
for CASA-MAA-001; matches Dar Sala's real per-floor unit counts exactly
for the massing section — see Phase B checklist below). The same run
also writes `output/<plot_id>.program.json` and `output/<plot_id>.brief.json`
(see Phase C1 below) and exits non-zero if the brief fails QC Layer 1.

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
      (188/423/1200 m² → 4/3/3 levels incl. ground, i.e. R+3/R+2/R+2 —
      older docs wrote these as "R+4/R+3/R+3"; the match is on level
      count against a second implementation, see `envelope.py`) and running cleanly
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

## The massing engine (Phase B), in one paragraph

`compute_massing_program(envelope, unit_mix, project_intention)` takes
Phase A's `BuildableEnvelope` and a city's `UnitMixConvention` (loaded
from `data/unit_mix/morocco/<city>.json`) and assigns each level a role
(`ground_floor`/`typical_floor`/`top_floor`, plus an optional
`underground` parking level) based on `max_levels`. Each level's gross
GFA (Phase A's single `footprint_area_m2`, reused per level) is
converted to net sellable area via `net = gross × efficiency_ratio ×
(1 − circulation_allowance_pct)` (revised 2026-11-10 by user decision; the
allowance factor is skipped where a city's table has no number, e.g. Salé,
so the Dar Sala regression is unchanged — see `massing.py`'s module
docstring), then divided across typologies using a largest-remainder
apportionment. Leftover net area is then used up: the largest unit of the
level's mix that still fits is added, repeatedly, and units are enlarged
up to the top of their size range; only if area would still be left, one
more unit is fitted by shrinking units toward their minimum (with at most
one swap of the largest unit for the next smaller type). Floors under 300 m² get a residential
ground floor with the typical-floor mix (no commercial). At 300 m² or
more, where the city's table marks the ground floor commercial, the whole
ground floor is commercial with no flats and is reported as
`commercial_area_m2` (gross: the full floor, including the stair core and
entrance for the flats above). Underground parking is sized from the unit-mix table's
parking convention when present, and simply omitted (never invented)
when it's marked `missing`.

## Phase B checklist

- [x] `UnitMixConvention`, `MassingProgram`, `LevelProgram`, and related
      dataclasses (`dar_ai/massing_schemas.py`)
- [x] `load_unit_mix_convention()` — loads a city's JSON convention file,
      validates every referenced `typology_id` exists, fails fast on a
      dangling reference (`dar_ai/unit_mix_loader.py`)
- [x] `compute_massing_program()` — level-role assignment, per-level unit
      computation (largest-remainder apportionment), underground/parking
      handling, penthouse-strategy detection, worst-tier readiness rollup
      (`dar_ai/massing.py`)
- [x] Validated **exactly** against the real Dar Sala per-floor unit
      counts (every typical floor: 1× apartment_A + 1× apartment_B + 2×
      studio; top floor: 1× penthouse) using a hand-built
      `BuildableEnvelope` fixture — deliberately NOT
      `compute_buildable_envelope()`'s actual output for that plot, to
      stay decoupled from Discrepancy #2 (see `tests/test_massing.py`
      and `envelope.py`'s docstring)
- [x] Wired into `scripts/generate_plot_report.py` — any plot ID now
      produces a full envelope + massing report
- [ ] No true optimizer yet — the tech spec calls the current heuristic
      (ground floor / typical floors / top floor) sufficient for MVP and
      names a constraint-solver/GA optimizer a "natural post-MVP
      upgrade," not a blocker now
- [ ] No `PropertyInput` dataclass — `project_intention` is currently
      just a bare string parameter
- [ ] Rectangular footprints only, same limitation as Phase A — see
      Phase A.2 below

## Phase C1 — Development Program + Architectural Design Brief

`build_development_program(...)` (`dar_ai/development_program.py`)
packages one Phase A + B run as a `DevelopmentProgram` — the "source of
truth for what is to be designed". Nothing is recomputed; it only labels
fields explicitly. Note `LevelProgram.gfa_m2` is the *allocated unit
area* for above-ground levels, so the program exposes
`gross_floor_area_m2` (= the envelope footprint Phase B used),
`net_sellable_area_m2`, `allocated_unit_area_m2` and
`unallocated_net_area_m2` separately. Provenance includes
`phase_a_validation` (`validated_benchmark` for CASA-MAA-001/002/003,
`known_open_discrepancy` for Tabriquet, else `not_benchmarked`) and all
Phase A/B warnings.

`build_design_brief(program, load_arch_rules(path))`
(`dar_ai/design_brief.py`) adds the architectural rule library
(`data/arch_rules/affordable_midrise.json`: core, circulation, entrances,
unit placement, room rules, wet areas, daylight/openings, accessibility,
walls). Each rule is a `RuleValue` with `status` ∈ `verified | configured
| estimated | requires_review` and a `source`; the loader rejects any
non-`requires_review` rule without a value and source, and type-checks every
value against `RULE_SPECS` (e.g. `"1,20 m"` or an unknown corridor type fails).
Once values exist, the brief flags rule-vs-site conflicts that can't fit the
buildable rectangle in any orientation (core size, corridor + unit depths,
min > max depth). The brief sets
`review.requires_architect_review` (with reasons) when rules are
unreviewed, the program has warnings, the rule set doesn't cover the
program's `project_intention`, or the footprint is CES-governed (Phase A
fixes its area, not its shape). `validate_design_brief(brief, program)`
is QC Layer 1: versioned schema, and level count / roles / unit counts
identical to the program.

- [x] `DevelopmentProgram` contract + `output/<plot_id>.program.json`
- [x] `DesignBrief` schema v1.0 + `output/<plot_id>.brief.json`
- [x] Rule library structure with provenance per value
- [x] QC Layer 1 (`tests/test_design_brief.py`)
- [x] Rule library v0.12 (2026-11-23): window 1.50 m high (top at 2.40 m),
      studio main room >= 14 m2 (both `estimated`). Every living room,
      bedroom and main room is at most 4.80 m deep (art. 63); an entrance
      hall, the back band or storage take the rest of a deep flat. All
      placed plans pass every check.
- [x] Rule library v0.11 (2026-11-23): 52 rules — light, air and doors
      from Casablanca's Arrêté Municipal Permanent (arts. 31-33, 63, 73,
      `verified`): kitchens >= 6 m2 with a >= 1 m2 facade window, living
      rooms >= 14 m2, wet rooms ventilated by a window or a 0.80 x 1.00 m
      shaft, no WC door into a kitchen or habitable room, room depth <= 2 x
      the height to the top of the window (checked only). Salé room lists.
      Brief schema 1.9; Geometry Result schema 1.1. Every drawn flat has
      its rooms, an entrance door, light and air; a floor that cannot give
      that is refused.
- [x] Rule library v0.10 (2026-11-23): 44 rules — adds
      `daylight_openings.light_well_min_width_m` 1.5 m (`estimated`). Wide
      double-loaded corridors are narrowed to 1.4 m and the spare strip
      becomes light wells that kitchens and bathrooms take windows onto;
      stair cores and spare areas get doors. Brief schema 1.8.
- [x] Rule library v0.9 (2026-11-23): 43 rules — adds
      `unit_placement.ces_footprint_shape` and
      `circulation.max_units_per_landing` (both `estimated`); the brief
      resolves `corridor_typology` / `unit_access` per building and carries
      the floor plate (brief schema 1.7).
- [x] Rule library v0.8 (2026-11-13): 41 rules — adds
      `daylight_openings.window_sill_height_m` 0.90 m (`estimated`; a Dar.AI
      assumption for the 3D model, architect to confirm). Brief schema 1.6.
- [x] Rule library v0.7 (2026-11-11): 40 rules — room-layout assumptions
      (hall width, WC size, kitchen and bathroom widths, studio main room,
      internal door width, window height), all `estimated`; the one-bedroom
      room list settled (separate kitchen, bathroom + WC). Brief schema 1.5.
- [x] Rule library v0.6 (2026-11-11): 31 rules — adds
      `walls.unit_separating_wall_thickness_m` 0.20 m (`estimated`; a Dar.AI
      assumption for the wall between dwellings, architect to confirm).
      Brief schema 1.4.
- [x] Rule library v0.5 (2026-11-11): adds `unit_room_programs` — which
      rooms each unit type contains (`studio`, `apartment_1BR`,
      `apartment_2BR`; all `estimated`; read from the Dar Sala plan or
      decided by the user — see `docs/room_lists/README.md`). Carried into
      the brief as `unit_modules[].room_program` (brief schema 1.3). Two
      points on the one-bedroom are undecided and flagged in the brief.
- [x] Rule library v0.4 (2026-11-10): 30 rules — adds the stair-only core
      `core_width_no_elevator_m` 2.5 m / `core_depth_no_elevator_m` 5.0 m
      (`estimated`; Decree 2-14-499 §3.7.1.2 + a labelled flight-length
      assumption). A brief's `core_width_m`/`core_depth_m` are resolved for
      lift vs. no lift. Brief schema 1.1 adds `site.street_frontage_m`,
      `front_to_back_m` and their buildable counterparts, and flags any
      level where units + core exceed the floor area.
- [x] Rule values v0.3: all 28 supplied with sources (3 `verified`,
      17 `configured`, 8 `estimated`). Height schedules resolved per
      building: `core.stair_count` (Decree 2-14-499) and
      `core.elevator_required` (architect default 2026-11-06: elevator
      only for R+4 and above, i.e. 5+ above-ground levels)
- [ ] Upgrade the 8 `estimated` values as architects/regulations confirm them
- [ ] Phase C2: Grasshopper definition reading the brief (built in local
      Rhino, outside this repo's Python code)

## Data layout in this repo

```
data/
  zones/morocco/<city>.csv                  # zoning per neighbourhood (COS/CES/height/setbacks)
  plots/morocco/<city>/<name>.csv             # test plots (real and/or synthetic, clearly labeled)
  unit_mix/morocco/<city>.json                # unit-mix convention per city (typologies, level-use, ratio targets, circulation, parking)
```
`data/zones/morocco/casablanca.csv`'s Maarif rows and `sale.csv`'s six
neighbourhoods are the ones currently backed by test plots:
`data/plots/morocco/casablanca/maarif_plots.csv` and
`data/plots/morocco/sale/sale_plot.csv`. Only some rows in the Salé
plot file are real (the Tabriquet/Dar Sala row) — the rest are
synthetic, generated to exercise the calculator across all six
neighbourhoods; treat their current_floors/current_gfa values as
illustrative, not survey data.

`data/unit_mix/morocco/sale.json` is real data seeded from the Dar Sala
project (schema: `MVP/City_Unit-Mix_convention_Table.md`); every other
city's file is an explicitly-labeled Daba.Dar company estimate
(`readiness: "estimated"` throughout) — an affordable-housing product
standard applied uniformly pending real per-city market data, not a
guess dressed up as fact. See each file's `_project_context` /
`_convention_context` field for which kind it is.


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