# Dar.AI — Project Instructions for Claude Code

## Required reading before doing anything in this repo

Read these, in this order, before making changes or answering questions
about project direction:

1. `Summary.md` — non-technical overview of what's been built so far.
2. `MVP/Architectural_Proposal_MVP_Updated.md` — **the master spec**
   (markdown transcription of `Architectural_Proposal_MVP_Updated.docx`,
   received 2026-10-09; the .docx is the original). It reframes the
   pipeline as Development Engine (Phase A/B, built) → Design Engine
   (Phase C/D, next), defines the Design Brief, the Grasshopper
   definition architecture, QC layers 0-3, and the milestone order (§12).
   If anything here in CLAUDE.md ever conflicts with it, this doc wins;
   flag the conflict rather than silently picking one.
3. `MVP/Arch_proposal_Agent_Tech_Spec.md` — the original 7-stage
   technical spec. **Superseded by the updated MVP doc wherever they
   conflict** (notably: Rhino.Compute is no longer the first Stage-4
   step, the narrative/AI layer moved to the end, and a Design Brief
   stage now sits between the unit program and Grasshopper). Still
   useful for the original data contracts (e.g. §4.4 MassingProgram).
4. `MVP/City_Unit-Mix_convention_Table.md` — data structure spec for the
   unit-mix convention table Phase B needs. **Populated**:
   `data/unit_mix/morocco/<city>.json`, one file per city (9 total) —
   `sale.json` seeded from the real Dar Sala project (every number traced
   to the source PDF, conflicts flagged in `notes` rather than silently
   resolved); the other 8 are explicitly-labeled Daba.Dar company
   estimates (`readiness: "estimated"` throughout, affordable-housing
   product standard, pending real per-city market data). This doc remains
   the schema/spec — the JSON files are the actual data.
5. `MVP/architectural_proposal_agent_pipeline.png` — the original
   pipeline diagram (7 stages). Pre-dates the updated MVP doc.
6. `MVP/DAR SALA - Residential Green Building - July 2026.pdf` — the
   reference deck. Per the updated MVP doc (§9, §13) it is the reference
   for the output package and unit program, **not** a legal-envelope
   benchmark until Discrepancy #2 is resolved. Several real numbers from
   it are used as validation benchmarks — see `dar_ai/envelope.py` and
   `tests/test_massing.py`.
7. `README.md` — technical detail for the pieces already built.

## The bigger picture

Dar.AI (a Daba.Dar product) generates a preliminary real-estate
feasibility report for a property. This repo builds the Architectural
Proposal section. Naming follows the updated MVP doc; older docs/code
comments say "Stage 2/3" for Phase A/B.

| Milestone | What | Status |
|---|---|---|
| A1/A2 | Zoning data + buildable envelope (`dar_ai/envelope.py`) | **BUILT + VALIDATED** |
| B1/B2/B3 | Unit-mix conventions + massing/unit program (`dar_ai/massing.py`) + combined report | **BUILT + VALIDATED** |
| C1 | Development Program contract + Architectural Design Brief (`dar_ai/development_program.py`, `dar_ai/design_brief.py`) | **BUILT (structure + QC Layer 1); all 28 rule values supplied with sources (v0.3)** |
| C2 | Grasshopper typical floor from the brief | `.gh` definition NOT built — local Rhino, outside this repo's Python. **Python side prepared**: hand-off pack (`handoff/c2_grasshopper/`) + proposed return contract (`dar_ai/geometry_result.py`, structural loader only) |
| C3 | Ground/Level 1 and top-floor variants | NOT built |
| D1 | Stacked 3D building | NOT built |
| D2 | Plan / section / elevation / isometric | NOT built |
| E | Design QC (Layers 2-3) | Layer 2 BUILT 2026-11-10 (`dar_ai/floorplan_qc.py`), tested on fixtures only — no real Grasshopper output exists yet. Layer 3 NOT built |
| F | Application integration (Next.js / NestJS / PostgreSQL) | NOT built |
| G | AI layer (request interpretation + narrative) | NOT built — deliberately last |

Core principle (doc §1): calculate deterministically; generate
parametrically; verify with QC; humans approve. Grasshopper consumes the
Design Brief and never recomputes zoning or changes the unit program.

## We are working through this step by step. Do not skip ahead.

The user is building this one milestone at a time, deliberately, with
each validated against real data before moving on (Phase A took multiple
rounds of finding and fixing real discrepancies before being trusted).
If asked a question that touches later milestones, answer from the
updated MVP doc, but do NOT start writing that code unless explicitly
asked. If asked to "continue" or "move forward" ambiguously, ask which
milestone before assuming it means "build the next one."

## Current status: Phase A and B are DONE; C1 is BUILT. Do not re-derive A/B.

The model in `dar_ai/envelope.py` is confirmed correct against real
Casablanca Maarif test plots (all 3 match exactly) and cross-validated
against a second, independently-built implementation. Treat the formula
there as settled, not a draft — read its module docstring before
touching it, it explains the full derivation and why each piece is
there.

`dar_ai/massing.py`'s `compute_massing_program()` (Phase B) is validated
exactly against the real per-floor unit counts embedded in
`data/unit_mix/morocco/sale.json` (from the real Dar Sala project) — see
that module's docstring for the derivation, and `tests/test_massing.py`
for the regression test (which deliberately uses a hand-built
`BuildableEnvelope` fixture, not `compute_buildable_envelope()`'s actual
output for that plot, to stay decoupled from Discrepancy #2 below — see
that test file for why). This is the MVP heuristic (ground floor /
typical floors / top floor, single footprint value per level, no true
optimizer) — not a placeholder to be casually replaced.

Phase C1: `build_development_program()` packages one Phase A + B run
WITHOUT recomputing anything (it only relabels — `LevelProgram.gfa_m2` is
the allocated unit area, not gross; see that module's docstring).
`build_design_brief()` combines it with
`data/arch_rules/affordable_midrise.json`; `validate_design_brief()` is
QC Layer 1. **Rule library v0.3: all 28 values are filled, each with a
`source`** — 3 `verified` (stair count by height and max travel distance
from Decree 2-14-499; accessible common areas from Decree 2-11-246 / Law
10-03), 17 `configured` (Daba.Dar concept-design recommendations and
architect defaults, not statutory minimums), 8 `estimated` (labelled
architectural programming assumptions: core size, unit depths, wall
thicknesses, window ratio). Two rules are height schedules resolved per
building (`_resolve_height_schedules`): `core.stair_count`, and
`core.elevator_required` — the Daba.Dar architect's default (2026-11-06)
is an elevator only for R+4 and above, i.e. 5+ above-ground levels incl.
ground (`max_levels: 4 → false`, then `true`). That is a design default,
not a regulation; per-project permit/accessibility checks still apply.
Do not change any value with guessed or "typical" numbers; values must
come from the user, their architects, or a cited regulation, each with a
`source` and the right `status`.
`scripts/generate_plot_report.py` writes `output/<plot_id>.json`
(readable report), `.program.json` and `.brief.json`.

## Scope decisions confirmed by the user (2026-11-10)

- **The decision this tool drives**: Daba.Dar's own internal go/no-go on
  acquiring/developing a property, before paying an architect for a manual
  study. Trustworthy numbers and visible uncertainty matter more than polish.
- **Financial feasibility is owned by another team** (a separate Dar.AI
  section). No cost/revenue/GDV logic in this repo; at most a clean export.
- **"Renovate an old building" means demolish and rebuild.** The plot is
  treated as empty; no keep-and-extend logic.
- **(REVERSED 2026-11-11) No designer is hired.** The earlier decision ("a
  computational designer builds the Grasshopper definition; this repo builds
  only the Python side") no longer holds. The user's goal is a tool/agent
  that generates the typical floor plan automatically, with an architect
  only verifying the final result. User decisions 2026-11-11: the layout
  logic is written in Python in this repo; Rhino/Grasshopper (Rhino 9 is
  installed on the user's PC, not yet tested from here) is called
  automatically to draw, and later for 3D. First deliverable is page 3 of
  the Dar Sala deck: Floor Plan (Level 1) + the LEVELS DETAILS table in
  exactly that table's format; the rest of page 3 and other pages later.
  Room lists per unit type are to be read from the Dar Sala plan and
  approved by the user before use (`estimated`). This deviates from the MVP
  doc §8 (layout logic in Grasshopper) — flagged to and chosen by the user.
  Text below that says "built by a computational designer" / "hand-off
  pack for the designer" pre-dates this; the brief, the Geometry Result
  contract and QC Layer 2 stay in use as the generator's input, output and
  check. An AI model must not draw plans freely: rule-based code draws, QC
  checks, the agent orchestrates.
- **CASA-MAA-002 is the first Grasshopper test plot** (14 × 24 m footprint =
  buildable rectangle, 4 units per typical floor); 001 and 003 follow.

**Consistency decisions (2026-11-10, from the user's review of
CASA-MAA-001 — all BUILT the same day, "Bucket 2.5"):**

- **R+N = N+1 levels** (ground + N upper floors; same reading as Decree
  2-14-499 §3.7.1.1 §2). `max_levels` / `above_ground_levels` count levels
  incl. ground, so 4 levels is "R+3". Reports now label accordingly
  (`r_plus_label` in `scripts/generate_plot_report.py`). Older text saying
  the Casablanca benchmarks "match R+4/R+3/R+3" means a match on LEVEL
  COUNT (4/3/3) against the second implementation — the user confirmed the
  test plots are older buildings outside current zoning, not surveyed
  ground truth. No Phase A formula changed.
- **Net sellable area = gross × efficiency × (1 − circulation allowance)**
  wherever the city's table has an allowance (user chose "apply both",
  knowing the overlap; conservative for go/no-go). Skipped for Salé (no
  number), so the Dar Sala regression is unchanged.
- **Leftover net area**: add the largest unit of the level's mix that still
  fits (repeat), then enlarge units up to their range max. **Last-resort
  shrink** (user approved 2026-11-10): only when area is still left after
  every unit is at its max, try ONE more unit of the mix's smallest type
  with units shrunk toward (never below) their min, retrying once with the
  largest unit swapped for the next smaller type. Never used when enlarging
  absorbs the area (so floors are not repacked with minimum-size units).
  See `_fill_and_enlarge` / `_squeeze_one_more_unit` in `dar_ai/massing.py`.
- **Small plots (floor < 300 m²)**: no commercial ground floor; it is
  residential with the typical-floor mix.
- **Larger plots (floor ≥ 300 m²)**, where the city's table marks the
  ground floor commercial: the WHOLE ground floor is commercial, no flats
  (user decision 2026-11-10). It is listed as its own figure
  (`LevelProgram.commercial_area_m2` → `ProgramLevel` / `BriefLevel`
  `.commercial_gross_area_m2`; program schema 1.1, brief schema 1.2) so the
  financial team can price it. The figure is the full floor area, GROSS —
  it includes the stair core and entrance for the flats above; no deduction
  is invented. The table's ground-floor unit mix is unused in that case.
  Parking is still sized from flats only (no commercial parking rule
  exists). A one-level building on such a plot has no residential program
  (`MassingInfeasibleError`).
- **Orientation**: Phase A's `width_m` is the front-to-back dimension and
  `depth_m` runs along the street. Brief schema 1.1 restates them as
  `street_frontage_m` / `front_to_back_m` (+ buildable versions); no number
  changed.
- **No-lift core**: `core_width_no_elevator_m` 2.5 / `core_depth_no_elevator_m`
  5.0 (rule library v0.4, both `estimated`): width and 1.25 m landings from
  Decree 2-14-499 §3.7.1.2; the flight length assumes 0.18 m risers / 0.28 m
  treads at 3.6 m floor height — a Dar.AI assumption the user approved as
  estimated (they asked for a researched standard size rather than waiting
  for the architect). A brief's `core_width_m`/`core_depth_m` are resolved
  to these when there is no elevator.
- **Area-budget check**: a brief is flagged when a level's units + core
  exceed its floor area.

Results after these changes: CASA-MAA-001 8 units (two 41.62 m² studios per
floor — the last-resort shrink swaps the single 1BR for two studios),
CASA-MAA-002 8 units (commercial ground + 2 floors × 4), CASA-MAA-003 24
units (commercial ground + 2 floors × 12). Side effect on Salé plots
other than the Dar Sala fixture (fixed unit sizes, so the swap applies
without shrinking): e.g. SALE-TAB-001 goes from 1 apartment_A + 1 studio to
3 studios per floor (6 -> 9 units), SALE-BAB-002 from 1 studio to
apartment_A + studio per floor. Reported to the user 2026-11-10; the Dar
Sala regression fixture itself is unchanged.

Work proceeds in small buckets: plan → build → checkpoint for user review.
The user makes all git commits themselves — do not commit or push.

| Bucket | What | Status |
|---|---|---|
| 1 | Designer hand-off pack: sample briefs for CASA-MAA-001/002/003, field guide, per-floor program summary (`handoff/c2_grasshopper/`, rebuilt by `scripts/build_handoff_pack.py`) | DONE 2026-11-10 |
| 2 | Return contract ("Geometry Result", schema 1.0): `dar_ai/geometry_result.py`, `handoff/c2_grasshopper/RETURN_CONTRACT.md`, hand-made labelled sample, `scripts/check_geometry_result.py`, `tests/test_geometry_result.py` | BUILT 2026-11-10 — a PROPOSAL until the designer confirms the fields |
| 3 | QC Layer 2: `dar_ai/floorplan_qc.py` (`run_floorplan_qc`), `scripts/run_floorplan_qc.py` → `output/<plot_id>.qc.json`, `tests/test_floorplan_qc.py`, `handoff/c2_grasshopper/QC_CHECKS.md` | BUILT 2026-11-10 — exercised on fixtures only (the illustrative sample damaged one way per test); never yet run on real Grasshopper output |
| 4 | QC Layer 3 + proposal assembly | NOT built |
| 5 | Export for the financial team | NOT built |
| 6 | Data-trust decisions (Salé mix, 8 estimated rules, Discrepancy #2) | waiting on the user/architects |
| 7 | Page-3 LEVELS DETAILS table: `dar_ai/levels_details.py` (`build_levels_details`, presentation only), written by `scripts/generate_plot_report.py` as `output/<plot_id>.levels_details.html` / `.json`; `scripts/build_dar_sala_reference_table.py` (comparison with the deck's page 3 on the hand-built Dar Sala fixture); `tests/test_levels_details.py` | BUILT 2026-11-11 |
| 8 | Rhino connection test: `scripts/rhino_smoke_test.py [--test draw|grasshopper]` starts Rhino with `rhino/draw_test.py` / `rhino/grasshopper_test.py` (scripts that run INSIDE Rhino), results in `output/rhino_test/` | BUILT + PASSED 2026-11-11 on the user's PC |
| 9 | Room lists per unit type: `unit_room_programs` in `data/arch_rules/affordable_midrise.json` (rule library v0.5), carried into the brief as `unit_modules[].room_program` (brief schema 1.3); reading of the Dar Sala plan in `docs/room_lists/README.md` | BUILT 2026-11-11 |
| 10 | Floor-plan generator step 1 — block plan: `dar_ai/floorplan_generator.py` (`generate_geometry_result`), `dar_ai/floorplan_drawing.py` (SVG + the job handed to Rhino), `dar_ai/rhino_runner.py`, `rhino/draw_plan.py`, `scripts/generate_floorplan.py <plot> [--rhino]` → `output/<plot>.geometry.json` / `.qc.json` / `.plan.svg` (+ `.plan.pdf/.dxf/.3dm`), `tests/test_floorplan_generator.py` | BUILT 2026-11-11 — CASA-MAA-002 and 001 placed and pass QC Layer 2 (first real, non-fixture QC runs); 003 reported as not placeable |
| 11 | Floor-plan generator step 2 — rooms: `dar_ai/room_layout.py` (`layout_unit_rooms`), rooms + windows in the Geometry Result and both drawings, QC check `unit.required_rooms` + new room minimums | BUILT 2026-11-11 (Checkpoint A: rooms, partitions, windows; Checkpoint B: doors with a reachability check, dimension chains) |
| 12 | Architectural Proposal sheet (page 3 of the deck): `dar_ai/proposal_sheet.py` (`render_proposal_sheet_svg`, presentation only), `scripts/generate_proposal_sheet.py <plot> [--title ...]` → `output/<plot>.proposal.svg` / `.pdf` / `.png`, `tests/test_proposal_sheet.py` | BUILT 2026-11-11 |
| 13 | 3D massing model + isometric view: `dar_ai/building_model.py` (`build_building_model`, `render_isometric_svg`, `build_rhino_model_job`), `rhino/build_model.py`, `scripts/generate_building_model.py <plot> [--rhino]` → `output/<plot>.model.svg` / `.model.json` (+ `.model.3dm` / `.model.png` from Rhino); "Isometric View" panel on the proposal sheet; `tests/test_building_model.py` | BUILT 2026-11-13 |
| 14 | Street and rear elevations: `elevation_svg_elements` / `render_elevations_svg` in `dar_ai/building_model.py`, `output/<plot>.elevations.svg` (+ Rhino `.model.street.png` / `.model.rear.png`), "Elevations" panel on the proposal sheet; kitchens on an outside wall get a window (`dar_ai/room_layout.py`) | BUILT 2026-11-13 |
| 15 | More plots get a plan: proposed plate for CES footprints (`BriefSite.plate_*`, brief schema 1.7), corridor switch in the brief, single- and double-loaded corridor layouts (`dar_ai/corridor_layout.py`), a second stair when the travel distance needs it, a "deep" apartment room template | BUILT 2026-11-23 — 16 of 20 plots placed (was 6) |
| 16 | Every flat has a door, every room light or air: regulation rules from Casablanca's Arrêté Municipal Permanent (rule library v0.11, 52 rules, brief schema 1.9), Salé room lists, room templates re-designed (kitchens on the facade, wet rooms on a ventilation shaft, "apartment_through"), floors refused rather than drawn with a roomless flat, Geometry Result schema 1.1, new QC checks | BUILT 2026-11-23 — 13 of 20 plots placed, every drawn flat complete |
| 17 | Rooms designed for the room-depth rule (art. 63): window 1.50 m (top at 2.40 m -> rooms <= 4.80 m deep), studio main room minimum 14 m² (rule library v0.12), living room capped with an entrance hall behind it, facade bands capped with the extra depth to the back band / hall / storage | BUILT 2026-11-23 — 13 plots placed, all pass every check |

Bucket 7 notes: the table reproduces the deck's layout (identical consecutive
levels merged as "(Level 1)x4", units "1x4", gross "(440.50)x4"; no total
row). Levels merge on content, not `level_role`. A commercial ground floor is
one "Commercial" line (no units; Total = the commercial gross area); unit
names are the city table's `label`s — both accepted by the user 2026-11-11.
On the Dar Sala fixture the typical and top rows match page 3 exactly; the 7
remaining cell differences are known and pinned by a test, NOT to be tuned
away: the three floor-area cells (model uses one footprint per level and a
rule-based parking area; the architect drew 411.02 / 336.20 / 538.40) and the
ground-floor unit count (model 2 Apart.A + 3 studios vs. the deck's 1 + 2 —
`sale.json`'s documented ground-floor source conflict).
`output/DAR-SALA-REFERENCE.levels_details.html` is a labelled reference
comparison, not a zoning result.

Bucket 8 findings (2026-11-11, Rhino 9.0.26300 on the user's PC):
- One command opens Rhino, runs a script, saves a .3dm, exports PDF + DXF and
  closes: ~15 s, no clicks. Works via
  `Rhino.exe /nosplash /notemplate /runscript="-_RunPythonScript <path>"`.
  The `/runscript` value must NOT contain inner double quotes (the script then
  silently never runs and Rhino stays open) — so script paths with spaces are
  not supported yet. Parameters go through a job JSON whose path is in the
  `DARAI_RHINO_JOB` environment variable.
- Grasshopper can be driven the same way: load it, open a `.gh`, set inputs
  from the brief, solve, read outputs (18 s). The test definition is trivial
  (two numbers multiplied) and built in code — it is NOT a design tool.
- NOT headless: a Rhino window opens for each run. `RhinoCode.exe` only talks
  to an already-open Rhino with its script server started. Fine on this PC;
  a server (Rhino.Compute / Rhino.Inside) is a later topic.
- **Licence: this Rhino is an EVALUATION copy ("85 Days Remaining" on
  2026-11-11, i.e. until about 2027-02-04).** After that the Rhino step stops
  working unless a licence is bought. Told the user. This is one reason the
  layout logic stays in Python and Rhino is only the drawing step.
- Scripts in `rhino/` run under Rhino's IronPython 2 (also written to be
  valid Python 3): no f-strings or type hints there. They must contain no
  layout logic and compute nothing the brief does not already state.
- The Rhino tests are not part of the regular test suites (they need Rhino
  and open a window).

Bucket 9 notes (room lists, user decisions 2026-11-11, all `estimated`):
- `studio`: 1 `main_room` (living + sleeping), open kitchen counter
  (`kitchen`, `enclosed: false`), 1 bathroom — Dar Sala Studio A as read.
- `apartment_1BR`: living, 1 bedroom, separate kitchen, 1 bathroom, 1
  separate `toilet` — Dar Sala Appart Type A (the user chose it over a
  reduced list, knowing Type A is 72.80 m2 vs. 50-65 m2 here). Its two points
  the drawing left unclear (kitchen form; what the two wet rooms are) were
  settled in Bucket 11 by Dar.AI at the user's request — see Bucket 11 notes.
- `apartment_2BR`: living, 2 bedrooms, separate kitchen, 1 bathroom, 1
  separate `toilet` — the user's decision on a Dar.AI suggestion, NOT read
  from a drawing (Dar Sala Type B's list is for 100-110 m2).
- No balconies for now (no balcony rule or size exists).
- The room lists say WHICH rooms, not their sizes. `main_room`, `toilet` and
  an open kitchen counter have no minimum in `room_rules`; do not invent one.
- The plan has no room names: the reading comes from furniture symbols and is
  documented, with crops, in `docs/room_lists/README.md`.
- Typologies without a room list get `room_program: null` and a review
  reason. Since Bucket 16 only Salé's `penthouse` has none (`apartment_A` /
  `apartment_B` were given the Dar Sala Type A / Type B lists).
- The loader rejects a rule file without `unit_room_programs`, an empty room
  list, a missing source, an unknown room kind or a bad count.

Bucket 10 notes (block floor plan, 2026-11-11):
- **The user delegated the layout decisions** ("as an expert architect
  designer in Morocco, make the right decision"). They are Dar.AI design
  assumptions, NOT architect-confirmed, written out in the module docstring
  of `dar_ai/floorplan_generator.py`: landing-access template only (one core,
  max 2 units on the street side + 2 behind); side walls always blind; larger
  units on the street (`frontage_preference`); a unit block = its net area =
  the brief's `target_net_area_m2`; the street row's depth is solved so it
  fills the frontage, rear units sit against the side walls, and everything
  the program does not use is gathered in ONE central zone beside the stair
  and reported as "unassigned common area" (never hidden, never given to a
  unit); landing depth = `corridor_min_clear_width_m`. Future design choices
  of this kind: decide, label `estimated`, proceed (business/scope/data-trust
  decisions still go to the user).
- **New rule `walls.unit_separating_wall_thickness_m` = 0.20 m** (rule
  library v0.6, 31 rules, brief schema 1.4), `estimated`: a Dar.AI assumption
  from general Moroccan practice, not a regulation, architect to confirm.
  `interior_wall_thickness_m` (0.10) is for partitions INSIDE a dwelling only.
- `DOOR_CONTACT_MIN_M = 1.0` is a generator heuristic (a unit must share 1 m
  of wall with the landing), not a brief rule. Doors are assumed at the middle
  of that wall; travel distance is measured from there.
- The generator NEVER changes the program. If the template cannot place it,
  units go to `unplaced_units` (QC fails) and nothing is drawn. Do not add
  shrinking/stretching of units or of the plate to make a plan "work".
- Results: CASA-MAA-002 — 2BR 13.17 x 6.02 and 1BR 10.13 x 6.02 on the
  street, two studios 6.12 x 7.28 at the rear; landing 15.20 m2, core 12.50,
  walls 27.57, **unassigned 51.31 m2 of 336** (15%). CASA-MAA-001 — two
  street-to-rear studios either side of the core, unassigned 11.91 m2 of 128.
  CASA-MAA-003 — not placeable (CES footprint has no shape; 12 units per
  floor). The unassigned area suggests Phase B's efficiency x circulation
  stacking is conservative for landing-access buildings; reported to the
  user, Phase B NOT changed.
- Drawing: Python SVG and Rhino draw the SAME shape list
  (`floorplan_drawing.plan_shapes`). `rhino/draw_plan.py` only draws what the
  job lists. Rhino drawing of plot 002: ~10 s.
- QC Layer 2 measures what the generator REPORTS; the tests re-check the
  geometry independently (overlap, containment, wall gaps). Extra drawing
  data sits under the `_layout` key (outside the contract).
- Not done: corridor layouts; CES-shaped plates; ground floor; more than 4
  units per landing; stair flights.

Bucket 11 notes (rooms, Checkpoint A, 2026-11-11) — design decisions again
delegated to Dar.AI by the user and approved in the plan; all `estimated`,
none architect-confirmed:
- **1BR room list settled**: separate closed kitchen; the two wet rooms are
  one bathroom + one separate WC. No open points remain in any room list.
- **Rule library v0.7, 40 rules, brief schema 1.5.** New `room_rules`:
  `kitchen_min_width_m` 1.8, `bathroom_min_width_m` 1.5, `toilet_min_area_m2`
  1.26, `toilet_min_width_m` 0.9, `main_room_min_area_m2` 21 and
  `main_room_min_width_m` 3.0 (derived: living + bedroom minimums),
  `hall_min_width_m` 1.0, `internal_door_width_m` 0.9; new
  `daylight_openings.window_height_m` 1.4.
- **Two room templates** (module docstring of `dar_ai/room_layout.py`):
  "apartment" (entered through the wall opposite the facade: living room
  full depth at the entrance; night zone = bedrooms on the facade / hall /
  service band with kitchen, bathroom, WC) and "studio" (main room on the
  facade; bathroom + open "kitchen / entry" zone at the entrance end). A
  unit fitting neither gets NO rooms and a warning — never improvised rooms
  or rooms below a minimum.
- Spare width is shared between bedrooms and living room in proportion to
  their minimum widths (changed from the plan's "leftover to the living room
  first", which left 9 m2 bedrooms beside a 42 m2 living room — told to the
  user at the checkpoint). Spare service length goes to the kitchen.
- Rooms + partitions = the unit block exactly; the program's net area is
  never touched.
- An open kitchen zone is reported as room type `kitchen_open` (no minimum
  exists for it); a separate kitchen as `kitchen`. Halls are reported as
  `hall`.
- Windows: one per living room / bedroom / main room, on the facade, sized
  to the 1/6 ratio at `window_height_m`. Kitchens, bathrooms and WCs sit
  inside the plan with no window; the generator warns that they need a shaft
  or mechanical ventilation (not a QC finding: the brief only requires
  openings for bedrooms and living rooms).
- QC: `unit.required_rooms` (severity = the room list's status) replaces the
  old "required rooms not checked" note; new minimums added to
  `_ROOM_MINIMUMS`. The illustrative sample now takes its rooms from the
  brief's room lists.
- CASA-MAA-002 result (QC 0 fail / 0 warning): 2BR — living 26.06, bedrooms
  2 x 13.05, kitchen 10.55, bathroom 3.20, WC 1.62, hall 8.74; 1BR — living
  28.02, bedroom 16.25, kitchen 4.50, bathroom 3.20, WC 1.62, hall 5.38;
  studios — main room 32.94, kitchen/entry 8.07, bathroom 3.20.
- Checkpoint B: doors (`PlacedDoor` in `room_layout.py`) — one entrance per
  unit where the block layout assumed it, opening into the living room (or a
  studio's kitchen/entry zone); one door per bedroom, kitchen, bathroom and
  WC onto the hall, swinging into the room; the hall opens onto the living
  room without a door; a studio's main room and kitchen zone are open to each
  other. Width = `internal_door_width_m`, narrower only where the wall is
  shorter (the 0.90 m-wide WC gets a 0.80 m door, with a warning).
  `DOOR_INSET_M` 0.10 / `DOOR_MIN_SIDE_M` 0.05 are drawing heuristics, not
  rules. `unreachable_rooms()` is run on every unit; a unit with a cut-off
  room gets no rooms and a warning.
- Doors live under `_layout` (the return contract has no door fields), so QC
  Layer 2 still lists doors as not checked; reachability is enforced by the
  generator and its tests, not by QC.
- Dimension chains (`floorplan_drawing.plan_dimensions`): room widths along
  the street and rear walls, depths along both sides, and overall sizes;
  segments under 0.6 m (walls) get a tick, no number. Clear dimensions,
  inside faces of walls.
- CASA-MAA-002: 17 doors (4 entrances, 11 internal, 2 hall openings), QC 0
  fail / 0 warning, Rhino drawing ~9 s.
- Still not drawn/checked: wet-area stacking, furniture, stair flights.

Bucket 12 notes (proposal sheet, 2026-11-11):
- One landscape sheet, 1587 x 1123 (the deck's page size), green header and
  footer like page 3. Panels: Site Plan, Key Figures, Section (schematic),
  Floor Plan, LEVELS DETAILS, Room Schedule, Floor Area Schedule, Status.
- **Presentation only.** Every number is read from the program, brief,
  levels table, layout or QC report; `sheet_facts()`, `status_lines()` and
  `room_schedule()` are the testable sources of the text. The plan is drawn
  by `floorplan_drawing.plan_svg_elements`, the SAME code as the standalone
  plan (refactored out of `render_floor_plan_svg`, output unchanged).
- **The Status panel is mandatory** and must stay: check result, a
  PRELIMINARY / estimates / not-for-permit statement, the unassigned area,
  unventilated wet rooms, the levels table's notes (incl. Discrepancy #2 on
  Tabriquet plots) and what is missing. Do not remove it to make the sheet
  look cleaner — the go/no-go decision needs visible uncertainty.
- `MISSING_PANELS` (facade views, interior views, concept text; plus the
  isometric view when no 3D model exists — see Bucket 13) are NAMED on the sheet, never shown as empty boxes or stand-in
  images. They need the 3D model (D1), rendering, or the narrative (G).
- The section is schematic: storey heights to scale from the program's
  floor-to-floor height, width fixed, the underground level dashed and
  labelled "depth not defined" (the program has its area, not its depth).
- The Site Plan replaces the deck's aerial view; Key Figures replaces its
  concept paragraph (calculated facts only — no narrative text yet).
- A plot whose floor cannot be laid out still gets a sheet: red Status,
  "Floor plan not generated for this plot" with the reasons, numbers intact.
- PDF and PNG come from a hidden Edge/Chrome (`--headless --print-to-pdf`);
  without a browser only the SVG is written. Rhino is not needed for the
  sheet. Footer contacts are copied from the deck; the logo is text
  ("Daba.Dar") until the user supplies an image file. Default title is
  "<plot_id> — Residential Building" (`--title` overrides).

Bucket 13 notes (3D massing model, 2026-11-13):
- **Stacking only, nothing designed.** One box per above-ground level (the
  buildable plate x `floor_to_floor_m`). A level is `designed` when its unit
  program equals the generated floor's; it then carries that plan's windows.
  A commercial level is `commercial`, any other level `plain` — NO openings
  are invented for floors without a layout (no shop fronts, no building
  entrance). Side walls blank; underground not modelled (no depth); no roof
  design, balconies, facade treatment or materials. Do not add any of these
  without a design source.
- **New rule `daylight_openings.window_sill_height_m` = 0.90 m** (rule
  library v0.8, 41 rules, brief schema 1.6), `estimated`, a Dar.AI
  assumption approved in the plan, architect to confirm. If sill + window
  height exceed the storey, windows are not drawn and a note says so.
- A CES-governed footprint (area, no shape) has no plate to stack: the model
  is `built=False` with the reason, and the sheet says "3D model not built".
  A setback plate with no generated plan gets plain volumes.
- The Python isometric (`isometric_svg_elements`) and Rhino draw the SAME
  model, from the street side, from the right, above. The sheet uses the
  Python drawing (no Rhino or licence needed); Rhino's `.model.3dm` and
  shaded `.model.png` are separate files. Rhino cuts each window as a recess
  one exterior wall deep with a glass panel; if a cut fails the panel goes on
  the wall face and the report counts it (`windows_on_face`).
- CASA-MAA-002: 24 x 14 x 10.8 m, commercial ground + 2 designed levels, 7
  windows per level (5 street, 2 rear); Rhino build ~40 s (14 boolean cuts).
  CASA-MAA-001: 4 designed levels. (Its street facade had no windows at
  this point; fixed in Bucket 14.)
- On the sheet, "isometric view" is no longer in `MISSING_PANELS`; it is
  added back to the "not yet included" line when no model could be built.
  The Status panel reserves space so that line is ALWAYS shown.

Bucket 14 notes (elevations, 2026-11-13):
- Two flat line elevations from the SAME model as the isometric: street and
  rear (the only facades with openings; side walls are party walls and are
  not drawn). The rear elevation is seen from behind, so x is mirrored
  (`elevation_windows`). Floors without a layout have no openings.
- **Named "Street" / "Rear", never "South" / "North"**: the plot data has
  coordinates but no street bearing. Do not add compass names without that.
- **Kitchens on an outside wall now get a window** (`_WINDOWED` gained
  `kitchen` and `kitchen_open`; a room gets a window where it sits on the
  unit's street or rear wall), sized by the same 1/6 ratio. This fixed
  CASA-MAA-001's windowless street facade (now 2 street + 2 rear windows per
  level). Bathrooms/WCs on an outside wall still get NONE — no size rule
  exists for a bathroom window; do not invent one. CASA-MAA-002 is unchanged
  (its kitchens are inside the plan).
- Sheet: the top row is now four panels (Site Plan, Key Figures, Section,
  Elevations). `MISSING_PANELS` = "rendered views (facade and interior)",
  "concept text"; "isometric view, elevations" are added when no model exists.
- Rhino adds two straight-on shaded pictures of the 3D model.

Bucket 15 notes (more plots, 2026-11-23) — design decisions delegated to
Dar.AI and approved in the plan; all `estimated`, none architect-confirmed:
- **Rule library v0.9, 43 rules, brief schema 1.7.** New
  `unit_placement.ces_footprint_shape` ("full_frontage_reduced_depth") and
  `circulation.max_units_per_landing` (4). The brief carries the plate the
  design uses (`site.plate_street_frontage_m` / `plate_front_to_back_m` /
  `plate_source`): the buildable rectangle, or for a CES footprint the full
  frontage x (footprint / frontage). The CES review reason stays and now
  names the proposed plate. Generator, 3D model and sheet use the plate.
- **Corridor switch** (`_resolve_circulation`): when a residential floor has
  more units than `max_units_per_landing`, `corridor_typology` resolves to
  `double_loaded` and `unit_access` to `from_corridor`, taking that rule's
  status (estimated). Daba.Dar's own note on corridor_typology anticipates
  this; the user approved changing their configured preference this way.
- **QC**: a corridor typology that differs from the brief but is one of the
  rule's permitted options is a WARNING (deviation), not a fail. Single-
  loaded plots therefore show a `circulation.typology` warning.
- **Layouts** (`dar_ai/corridor_layout.py`, module docstring): single-loaded
  (one street row, corridor behind) and double-loaded (street + rear rows,
  corridor between; needs a rear facade). Rows fill the plate width; row
  depth within 5-9 m and never shallower than `apartment_min_depth`
  (bedroom + hall + service band, derived from rules) when the row holds an
  apartment -- the landing template's street row got the same floor. Stair
  core tried in the corridor band (strips beside it are circulation) or in a
  row slot. Fewest stairs first; a SECOND stair only when no single-stair
  arrangement meets the 15 m travel distance (CASA-MAA-003), QC warning.
  Doors go at the end of the unit's corridor wall nearer the stair.
- **Room template "apartment_deep"** (`room_layout.py`): facade band
  (living + bedrooms) / hall / service band with an entry passage; tried
  when "apartment" does not fit. Leftover service-band width goes to the
  kitchen or the side's largest room.
- `FloorLayout` gained `circulation_kind`, `circulation_extra`,
  `extra_cores`, `extra_stair_doors`; `PlacedUnit.access`.
- Results: placed 16/20 (CASA 001-006, 008-010; Salé BAB-002, TAB-001/002,
  BET-002, LAA-001, MED-001/002), all with 0 QC fails. Refused: CASA-MAA-007
  (misses by ~3 cm), SALE-BET-001 / HSS-001 (5 m deep, lift core deeper),
  SALE-BAB-001 (calculation infeasible). CASA-MAA-003: 40 x 24 plate, 12
  flats, two stairs, corridor band 5.67 m (circulation 199 m2 = 21% of the
  floor, reported), 10/12 flats with rooms (two 1BRs too narrow), two living
  rooms slightly under the 1/6 window ratio (warnings). CASA-MAA-002 is
  unchanged.
- Not done: courtyard/L plates, lift layout detail, ground floor, room lists
  for Salé typologies, stair flights.

Bucket 15b notes (user request 2026-11-23: narrow CASA-MAA-003's wide
corridor into light wells; check doors everywhere):
- The spare strip was 1.77 m (corridor 3.17 m incl. nothing else; the
  "3.7 m" in Dar.AI's earlier option text was a mistake, told to the user).
- **Light wells** (`corridor_layout.py`): in a double-loaded floor whose band
  is wider than corridor + well + wall, the corridor is narrowed to
  `corridor_min_clear_width_m` on the side its core opens onto; the strip on
  the other side becomes wells open to the sky, crossed by a 1.4 m ENTRY LINK
  at each flat's door (links are circulation). Pieces narrower than
  `daylight_openings.light_well_min_width_m` (NEW rule, 1.5 m, estimated;
  rule library v0.10, 44 rules, brief schema 1.8) are unassigned. Applies
  to every double-loaded plot (003, 004, 006, 008, SALE-TAB-002), which
  changed their layouts.
- **Windows onto wells** (`room_layout._with_well_window`): kitchens, open
  kitchen zones, bathrooms and WCs on a back wall facing a well get a window,
  sized by the 1/6 ratio (an estimated choice: no wet-room window rule
  exists). `PlacedRoom.window_through` = the wall it crosses; such windows are
  NOT facade windows (3D model / elevations ignore them). The flats on the
  corridor's other side still have no window in their wet rooms (reported).
- **Doors audit**: every stair core now has a real door from the
  circulation, swinging into the stair (`FloorLayout.common_doors`, kind
  "stair"); every unassigned area touching the circulation gets a door (kind
  "common"); an unassigned area touching no circulation is REPORTED as
  unreachable, never given a door through a flat. The hall and the living
  room are separated by a door in both apartment templates. Remaining
  openings without a door by design: a studio's open kitchen zone and the
  deep layout's entry passage (part of the hall).
- 3D model: wells are cut through the levels with the generated plan
  (`BuildingModel.light_wells`) and show as openings in the roof.
- CASA-MAA-003 now: corridor 1.40 m, 5 wells (45.63 m2 total), 15 wet-room
  windows onto them, circulation 143.9 m2 (was 198.9), QC 0 fail / 3 warning.

Extra-flat OPTIONS (user decision 2026-11-23, `dar_ai/extra_unit_options.py`):
the user asked why CASA-MAA-002 has 51 m2 unassigned. Cause: Phase B's
efficiency x circulation allowance deducts ~32% of the floor; the drawn plan
needs ~17%. The user chose "per plot: after the plan is drawn, check whether
a leftover area can hold one more flat of the mix, and report it as an
option, so the calculation stays as it is" (NOT changing Phase B).
- **SUPERSEDED the same day**: the user then asked to "check carefully if the
  leftover can be used for something else, if studio can fit and add it" and
  chose "Add it to the numbers". `dar_ai/plan_adjustment.run_design(program,
  rules)` is now the ONE entry point of every command (report, floor plan,
  3D model, sheet): it builds the brief, generates the plan, and PROMOTES each
  fitting option into the plan and into the program/brief of every level
  sharing that plan (counts, averages, Levels Details, Geometry Result, QC).
  The Phase B calculation is NOT changed: `DesignRun.calculated_program`
  keeps it; the adjusted program's provenance says "Plan-adjusted: +N ...
  the unit calculation alone gives M", the report JSON has a
  `plan_adjustment` block with both counts, the sheet a Key Figures line
  "Added by the plan". Parking is re-sized for the new count with the
  calculation's own rule (`massing._compute_underground_level`).
  The adjusted brief KEEPS the calculated brief's circulation rules: a flat
  added on a landing may make it serve 5 units -- accepted because
  `max_units_per_landing` only chooses the layout and the flat meets every
  rule (travel distance 2 m). Told to the user.
- The plan is never regenerated from the adjusted brief (a different layout
  could result); the option is promoted into the same plan.
- **Leftover uses** (`floorplan_generator._leftover_uses`, labels only):
  reached by a door from the circulation -> "Storage" (>= 4 m2) or
  "Technical"; not reachable -> "Shaft" (narrow or < 4 m2) or "Enclosed"
  with a hint (could join a neighbouring flat -- not done, it would change
  that flat). Never a door from a stair enclosure into such a space. The
  area schedule line is "Other spaces (storage, shafts, unassigned)".
- `layout.options` stays empty after `run_design` (promoted); only code that
  calls `generate_geometry_result` directly still sees options.
- Checks: separating walls added all round; area within the typology's range
  (cut to its max if larger); touches a daylit facade, depth within 5-9 m,
  facade long enough; >= 1 m of wall on the circulation opposite the facade;
  travel within 15 m; the room templates can divide it. Largest typology of
  the floor's mix first. Repeats on every level with the same plan.
- Result: only CASA-MAA-002 gets one: +1 studio of 46.30 m2 per floor, 10
  flats instead of 8, parking 117.65 -> 147.06 m2, QC 0 fail / 0 warning,
  leftover 2.20 m2 (a shaft). All other leftover areas are too small.

Bucket 16 notes (user request 2026-11-23: "avoid having a studio or apartment
without a door, access to lights kitchen, WC ... re-design"; plan approved
with Dar.AI's three recommendations):
- **Source: Casablanca's Arrêté Municipal Permanent** (règlement général de
  voirie et de construction; undated copy published by the Ordre des
  Architectes, read 2026-11-23). Rules taken from it are `verified` (a broken
  one FAILS), applied to every city until local rules are digitized (user
  decision), and their sources say the architect must confirm the text is
  still in force alongside the national building regulation.
- **Rule library v0.11, 52 rules, brief schema 1.9.** Changed:
  `kitchen_min_area_m2` 4.5 -> 6.0, `living_min_area_m2` 12 -> 14,
  `bedroom_min_area_m2` 9 (now sourced), `rooms_requiring_facade_opening`
  + kitchen + main_room (art. 63). New: `room_rules.studio_kitchen_min_area_m2`
  4.0, `habitable_room_max_depth_ratio` 2.0, `toilet_door_forbidden_into`
  (art. 73); `daylight_openings.kitchen_min_window_area_m2` 1.0,
  `court_min_width_m` 4.0 (art. 31), `ventilation_shaft_min_width_m` 0.80 /
  `_depth_m` 1.00 (art. 32), `wet_rooms_require_ventilation` true.
  The courtyard-area table of art. 31 is an image not in the copy read: no
  court is used, and the 1.5 m light wells serve bathrooms/WCs only.
- **Salé room lists** (`estimated`, user approved the recommendation):
  `apartment_A` = Dar Sala Type A (as `apartment_1BR`); `apartment_B` = Type B
  (living, 2 bedrooms, 2 bathrooms, 1 WC, closed kitchen). `penthouse`: none.
- **Room templates re-designed** (`dar_ai/room_layout.py` docstring; Dar.AI
  design assumptions, estimated): kitchen + living + bedrooms (or main room +
  kitchen zone) on the facade; hall; back band of wet rooms paired on a
  ventilation shaft (bathroom | shaft | WC), spare length >= 0.90 m becomes a
  storage cupboard. New "apartment_through" (two facades, side-wall entrance:
  living + kitchen / hall / bedrooms + wet rooms with windows). Shafts are
  left out when the wet rooms get windows (facade or light well). A shaft is
  room type `shaft` inside the flat (counted like partitions, reported, never
  a room in the Geometry Result). Bathrooms/WCs on an outside wall now get a
  window (1/6 ratio, estimated choice). Kitchens no longer take windows onto
  light wells (art. 31).
- **Acceptance**: a unit layout is accepted only if every kitchen / living /
  bedroom / main room has a facade window, every bathroom/WC a window or a
  shaft, every room is reachable and no WC door opens into a kitchen or a
  habitable room. Otherwise the unit gets no rooms, and the GENERATOR tries
  other door positions along the unit's wall on the circulation, both
  orientations of a through unit, the other landing candidates and every
  corridor arrangement (`corridor_plans`, best first). A floor where no
  arrangement gives every flat its rooms is REFUSED with the reasons; a
  roomless (doorless, dark) flat is never drawn. A moved door adds the
  distance moved to the travel distance (upper bound).
- **Geometry Result schema 1.1**: rooms gain `opens_onto` ("facade" /
  "light_well" / "shaft" / "none") and `depth_from_window_m`;
  `has_facade_opening` now means a FACADE window only; units gain
  `has_entrance_door` and `ventilation_shafts`. All optional in the loader.
- **QC**: new `unit.entrance_door`, `room.ventilation`, `unit.shaft_size`,
  `room.kitchen_window`, `room.depth_to_window`; kitchens checked for a facade
  opening; a unit with no rooms now gives `unit.required_rooms` (severity =
  the room list's status). Door/reachability/WC-door rules stay generator +
  test checks (not in the contract).
- **Room depth (art. 63)** was only checked in Bucket 16 (every plan failed
  it); designed for in Bucket 17 (see below).
- Results: placed 13/20 (CASA 001, 002, 004, 006, 008, 009; Salé BAB-002,
  BET-002, LAA-001, MED-001/002, TAB-001/002), every drawn flat with rooms,
  an entrance door, facade-lit kitchens and ventilated wet rooms. No longer
  placed: CASA-MAA-003 (12 flats need more facade than 2 x 40 m), 005 (2BR
  needs 10.1 m of facade, gets 9.2), 010 (a 36 m2 studio is 4.27 m wide; it
  needs 4.90). CASA-MAA-002 keeps its added studio (10 flats). Rhino files
  of CASA-MAA-003 in `output/` are from the earlier design (not redrawn).

Bucket 17 notes (room depth, user approval 2026-11-23 of Dar.AI's plan with
its two recommendations; all `estimated`, none architect-confirmed):
- **Rule library v0.12** (52 rules, brief schema unchanged 1.9):
  `daylight_openings.window_height_m` 1.40 -> 1.50 (top of window at 2.40 m
  with the 0.90 m sill, so rooms may be 2 x 2.40 = 4.80 m deep);
  `room_rules.main_room_min_area_m2` 21 -> 14 (Dar.AI reading of art. 63: a
  studio's single room is the flat's "salle commune", >= 14 m2).
- `room_layout._rules` derives `maxd` = habitable_room_max_depth_ratio x
  (sill + window height). Every living room, bedroom and main room is at
  most `maxd` deep. "apartment": living room capped, an ENTRANCE HALL
  (hall#2) behind it takes the rest of the day column; the front door opens
  into it, a door leads to the living room, and it opens onto the night hall
  where they meet (else the living room keeps its door to the night hall).
  Facade bands deeper than `maxd` give the extra to the back band (deeper
  wet rooms / storage). "apartment_deep": same. "apartment_through": both
  facade bands capped, the middle hall takes the rest. "studio": main room
  and kitchen zone capped, the entrance end (entry, bathroom, shaft,
  storage) takes the rest. Kitchens are not limited (not a habitable room in
  art. 63) but follow their band.
- Results: same 13 plots placed, every one PASSES all checks (0 fail);
  habitable rooms <= 4.80 m everywhere (was up to 8.1 m). CASA-MAA-002:
  living rooms 4.80 m deep (18.05 / 18.96 m2) with a 1.12 m entrance hall
  behind; studio main rooms 20.27 m2. CASA-MAA-003, 005, 010 still refused
  (facade length, unchanged by this bucket). Deep flats carry larger halls
  and storage -- reported in the room schedule, not hidden.

User-facing explanations (keep them in step with the code when it changes):
`HOW_TO_RUN.md` (which command, what output, where) and `HOW_IT_WORKS.md`
(the chain step by step in plain words, how Rhino is started, what is passed
to it; written 2026-11-13 because the user understood the calculation but
not the design part). `--keep-job` on the two Rhino commands keeps the job
file so the user can read what Rhino was told.

QC Layer 2 severity policy (user decision 2026-11-10): a finding inherits
the firmness of what it was checked against — contradiction of the program/
envelope, or a broken `verified`/`configured` rule → `fail`; a broken
`estimated` rule, or a deviation from the brief that breaks no rule (extra
stair, unrequired elevator) → `warning`. Never hard-code severity per check
and never add a design tolerance (only rounding: 0.01 m / 0.01 m²) without
the user. Not covered and listed in every report's `not_checked`: doors,
wet-area adjacency/stacking, required rooms per typology, re-measuring
outlines. An illustrative sample's QC report is flagged and is not written
to `output/`.

The Geometry Result loader is STRUCTURAL ONLY (well-formed for this brief?).
It must not judge the design — a result reporting a dropped unit or a narrow
corridor must still load so QC Layer 2 can read it. The sample result file is
an illustration with placeholder values, flagged `is_illustrative_sample`;
never treat it as evidence about a design.

**Still open (do not resolve by guessing; listed in
`handoff/c2_grasshopper/README.md`):**

1. (Settled 2026-11-11, Buckets 9 and 11; Salé added in Bucket 16) Room
   lists exist for `studio`, `apartment_1BR`, `apartment_2BR`,
   `apartment_A`, `apartment_B`. Still open: Salé's `penthouse` (no
   drawing), and architect confirmation of every `estimated` list, room
   minimum and layout assumption.
2. (Settled 2026-11-10) Commercial area on larger plots: whole ground floor.
   Still undefined: how much of that floor the residential entrance/core
   takes, and any parking rule for the commercial space.
3. (Settled 2026-11-10) All-studio floors produced by the last-resort swap on
   small floors (CASA-MAA-001, SALE-TAB-001) are ACCEPTABLE to the user. Do
   not add limits or further mix rules without asking.
4. **Zone cap reading.** Maârif's "R+10 zone" is digitized as
   `max_levels = 10`; under R+N = N+1 it would be 11 levels (36 m / 11 =
   3.27 m per floor instead of 3.6). Does not change floor counts of
   GFA-bound plots; changes floor-to-floor height. Raised with the user
   2026-11-10, not acted on — needs the zoning source before touching
   `config_loader.py`.
5. The stair flight length inside the 5.0 m no-lift core depth, and the
   other `estimated` rules, await architect confirmation.
6. CES-governed footprints (e.g. CASA-MAA-003): area fixed, shape undefined
   by zoning. Since Bucket 15 a shape is PROPOSED (full frontage, reduced
   depth, estimated); other shapes are not explored.

## Things that look like bugs but are NOT to be "fixed" by guessing

1. **Setback axis assignment** (front/rear reduce `width_m`, side
   reduces `depth_m`) was reverse-engineered from one verified case, not
   derived from first principles. If a new test plot doesn't reconcile,
   investigate — don't assume the axis assignment is wrong and flip it
   without evidence.
2. **Discrepancy #2 (Dar Sala / Tabriquet, 509 m²) is OPEN and
   UNRESOLVED.** The real built project reached ~R+6; this model
   predicts far less under baseline zoning. No confirmed bonus/
   derogation mechanism exists. **Do not invent one** — no density
   bonus multiplier, no special-case override, nothing that makes this
   plot's number match without a confirmed real-world mechanism behind
   it. See `envelope.py`'s module docstring for the full investigation.
   If asked to "fix" this, the correct response is to ask for more
   information, not to patch the formula. **Status**: the user is
   following up with their team for source documentation (the original
   PA Salé 2018 planning document, or permit/dérogation paperwork for
   the Dar Sala project itself) that might confirm a real mechanism —
   one lead worth knowing about: `data/zones/morocco/sale.csv`'s
   Tabriquet row labels the zone "Densifying TOD near Salé-Ville stn,"
   and TOD (transit-oriented development) designations commonly carry
   real density/height bonuses that may not have been digitized. This
   is a plausible lead, **not** a confirmed mechanism — still do not act
   on it without real evidence. The updated MVP doc agrees ("keep it
   open"); it is surfaced as a warning in every Tabriquet Development
   Program/Design Brief via `KNOWN_OPEN_DISCREPANCIES` in
   `dar_ai/development_program.py`.
3. **Phase B applies BOTH `efficiency_ratio` and
   `circulation_allowance_pct`** (net = gross × efficiency × (1 −
   allowance)) — changed on 2026-11-10 by explicit user decision, replacing
   the earlier "efficiency only" rule. The two fields overlap in definition
   and the user chose the conservative stacking knowingly; it is not a
   double-counting bug to remove. The allowance is skipped where a city's
   table has no number (Salé), which is why Dar Sala's real per-floor unit
   counts still reconcile exactly. See `dar_ai/massing.py`'s module
   docstring. Do not revert or change the combination without the user.
4. **Every Design Brief is currently flagged for architect review.**
   No rule is `requires_review` any more, but every program still
   carries the warning that the unit-mix inputs are `estimated`, which
   correctly routes the brief to review — not a bug to silence. Likewise, Salé
   briefs flag a project-intention mismatch (Salé's table defines
   `residential_mid_market`; the MVP rule set covers
   `residential_affordable` only) and a `frontage_preference` that doesn't
   rank Salé's typology IDs (`apartment_A`/`apartment_B` vs. the rule
   set's `apartment_1BR`/`apartment_2BR`), and CES-governed footprints
   flag that Phase A fixes the footprint area but not its shape.
5. **Salé unit programs on plots other than Dar Sala come out sparse.**
   `sale.json` is calibrated to Dar Sala's actual building (mid-market
   mix 50% studio 44.15 m² / 25% apartment_A 72.8 m² / 25% apartment_B
   110 m², penthouse 180.1 m²). On smaller footprints the floor-division
   leaves very few units — e.g. SALE-BAB-002 (198 m² floor, 122 m² net)
   got 1 studio per typical floor (~78 m² unallocated) and 0 units on the
   top floor (penthouse > net area). Observed 2026-11-06. Since the
   2026-11-10 fill/shrink rules it gets apartment_A + studio per floor, but
   the top floor is still empty and the mix question is still undecided. The Dar Sala regression is correct — do not
   tweak shares, sizes or the apportionment to make other Salé plots look
   better without the user deciding how Salé's mix should generalize.

## Conventions

- Python only, stdlib where possible. No pip dependencies currently
  required for `dar_ai/`, `tests/`, or `scripts/generate_plot_report.py`.
- Tests in `tests/test_envelope.py` (Phase A), `tests/test_massing.py`
  (Phase B), `tests/test_design_brief.py` (Phase C1) and
  `tests/test_geometry_result.py` (return contract) use plain
  `assert` + a custom colored pass/fail runner (not pytest), and run ALL
  tests even if one fails, reporting a summary at the end. Run with:
  `python3 tests/test_envelope.py`, `python3 tests/test_massing.py`,
  `python3 tests/test_design_brief.py`,
  `python3 tests/test_geometry_result.py`,
  `python3 tests/test_floorplan_qc.py`,
  `python3 tests/test_levels_details.py`,
  `python3 tests/test_floorplan_generator.py`,
  `python3 tests/test_proposal_sheet.py`,
  `python3 tests/test_building_model.py`,
  `python3 tests/test_plan_adjustment.py`.
- `handoff/c2_grasshopper/briefs/` and `program_summary.md` are generated
  by `scripts/build_handoff_pack.py` — never hand-edit them. Bump
  `GEOMETRY_RESULT_SCHEMA_VERSION` on any breaking return-contract change.
- Every `BuildableEnvelope` field is documented in its dataclass
  docstring in `dar_ai/schemas.py`; every Phase B dataclass
  (`MassingProgram`, `UnitMixConvention`, etc.) is documented in
  `dar_ai/massing_schemas.py`; Phase C1 dataclasses are in
  `dar_ai/development_program.py` and `dar_ai/design_brief_schemas.py`
  — read those before adding new fields or reports that consume this
  output. Bump `DEVELOPMENT_PROGRAM_SCHEMA_VERSION` /
  `DESIGN_BRIEF_SCHEMA_VERSION` on any breaking contract change.
- Zoning data: `data/zones/morocco/<city>.csv`. Plot data (real and/or
  synthetic, labeled per-file): `data/plots/morocco/<city>/*.csv`.
  Unit-mix convention data: `data/unit_mix/morocco/<city>.json` (schema
  in `MVP/City_Unit-Mix_convention_Table.md`). Architectural rule
  library: `data/arch_rules/<rule_set>.json` (schema: `REQUIRED_RULES` /
  `RuleValue` in `dar_ai/design_brief_schemas.py`).
- `scripts/generate_plot_report.py` runs Phase A + B + C1 end to end and
  writes `output/<plot_id>.json` (boss-facing readable report),
  `output/<plot_id>.program.json` (Development Program) and
  `output/<plot_id>.brief.json` (Design Brief, QC Layer 1 checked). These
  are generated output, not source data — never hand-edit files in
  `output/`.
- Never invent zoning/GFA/unit/architectural-rule numbers that aren't
  derived from either the digitized data or an explicitly-labeled,
  sourced assumption. This mirrors the product's own core principle:
  never silently invent unavailable regulatory or financial facts. This
  applies to every future milestone too — e.g. the AI narrative (G)
  must be grounded strictly in computed outputs.

## What's next

Per the updated MVP doc §12, in order:

1. **Firm up the C1 rule values** — all 28 are filled; the 8 `estimated`
   values should be upgraded to `configured`/`verified` as the
   architects or regulations confirm them. Do not guess.
2. **C2 — Grasshopper typical floor.** Built by a computational designer
   in **local** Rhino + Grasshopper (doc §8: "Do not start with cloud
   infrastructure"), reading `output/<plot_id>.brief.json`. The `.gh`
   definition can't be designed or tested in this environment (no Rhino
   here). Python-side work done here so far: sample briefs + field guide
   (Bucket 1), the proposed return contract (Bucket 2) and QC Layer 2
   (Bucket 3). Next, if asked: Bucket 4 (QC Layer 3 + proposal assembly) —
   but the contract and the checks still need the designer's confirmation
   and a first real result. A Rhino.Compute client is
   explicitly later (doc §8 step 5) — don't start it unprompted.
3. Use a verified Phase A benchmark (CASA-MAA-001/002/003) for the first
   end-to-end demo, not Dar Sala (doc §13).

Post-MVP (doc §14, do not start without being asked): economics/scenario
optimization, special zoning overlays (e.g. a confirmed TOD bonus),
more typologies, a Phase B optimizer, a `PropertyInput` dataclass,
polygon (non-rectangular) footprints (Phase A.2, spec'd in `README.md`).
