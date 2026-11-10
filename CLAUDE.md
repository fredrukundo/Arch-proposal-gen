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
- **A computational designer builds the Grasshopper definition** in local
  Rhino (as the MVP doc says). This repo builds only the Python side.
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

1. The room list per unit typology (the brief has room minimums only).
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
6. CES-governed footprints (e.g. CASA-MAA-003): area fixed, shape undefined.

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
  `python3 tests/test_floorplan_qc.py`.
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
