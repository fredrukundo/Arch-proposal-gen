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
| C2 | Grasshopper typical floor from the brief | NOT built — local Rhino, outside this repo's Python |
| C3 | Ground/Level 1 and top-floor variants | NOT built |
| D1 | Stacked 3D building | NOT built |
| D2 | Plan / section / elevation / isometric | NOT built |
| E | Design QC (Layers 2-3) | NOT built |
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
3. **Phase B's net-sellable-area formula uses `efficiency_ratio` only**
   — `circulation_allowance_pct` is loaded from the unit-mix JSON and
   exposed on `CirculationAllowance` objects, but deliberately NOT
   multiplied into the unit-count math. This was a confirmed decision,
   not an oversight: the two fields are defined in near-identical terms
   in the source docs (both describe shared circulation/shaft space),
   and stacking both would double-count it; only the efficiency-ratio-
   only version reconciles exactly against Dar Sala's real per-floor
   unit counts. See `dar_ai/massing.py`'s module docstring for the full
   derivation. Do not start applying `circulation_allowance_pct` to the
   math without re-confirming this with the user first.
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
   gets 1 studio per typical floor (~78 m² unallocated) and 0 units on the
   top floor (penthouse > net area). Observed 2026-11-06; not yet
   discussed with the user. The Dar Sala regression is correct — do not
   tweak shares, sizes or the apportionment to make other Salé plots look
   better without the user deciding how Salé's mix should generalize.

## Conventions

- Python only, stdlib where possible. No pip dependencies currently
  required for `dar_ai/`, `tests/`, or `scripts/generate_plot_report.py`.
- Tests in `tests/test_envelope.py` (Phase A), `tests/test_massing.py`
  (Phase B) and `tests/test_design_brief.py` (Phase C1) use plain
  `assert` + a custom colored pass/fail runner (not pytest), and run ALL
  tests even if one fails, reporting a summary at the end. Run with:
  `python3 tests/test_envelope.py`, `python3 tests/test_massing.py`,
  `python3 tests/test_design_brief.py`.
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
   here). Python-side work that IS possible here, if asked: sample briefs
   for several validated plots (doc §8 step 3), and QC Layer 2/3 checks
   on metrics the definition returns. A Rhino.Compute client is
   explicitly later (doc §8 step 5) — don't start it unprompted.
3. Use a verified Phase A benchmark (CASA-MAA-001/002/003) for the first
   end-to-end demo, not Dar Sala (doc §13).

Post-MVP (doc §14, do not start without being asked): economics/scenario
optimization, special zoning overlays (e.g. a confirmed TOD bonus),
more typologies, a Phase B optimizer, a `PropertyInput` dataclass,
polygon (non-rectangular) footprints (Phase A.2, spec'd in `README.md`).
