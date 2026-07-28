# Dar.AI — Project Instructions for Claude Code

## Required reading before doing anything in this repo

Read these, in this order, before making changes or answering questions
about project direction:

1. `SUMMARY.md` — non-technical overview of what's been built so far.
2. `MVP/Arch_proposal_Agent_Tech_Spec.md` — the full technical
   architecture for the Architectural Proposal agent pipeline (all 7
   stages, data contracts, phased build plan). This is the master spec
   — if anything here in CLAUDE.md ever conflicts with it, the tech
   spec wins; flag the conflict rather than silently picking one.
3. `MVP/City_Unit-Mix_convention_Table.md` — data structure spec for the
   unit-mix convention table Step 3 (massing engine) needs. **Now
   populated**: `data/unit_mix/morocco/<city>.json`, one file per city
   (9 total) — `sale.json` seeded from the real Dar Sala project (every
   number traced to the source PDF, conflicts flagged in `notes` rather
   than silently resolved); the other 8 are explicitly-labeled Daba.Dar
   company estimates (`readiness: "estimated"` throughout, affordable-
   housing product standard, pending real per-city market data). This
   doc remains the schema/spec — the JSON files are the actual data.
4. `MVP/architectural_proposal_agent_pipeline.png` — the pipeline
   diagram (7 stages, color-coded by type: deterministic / CAD
   generation / LLM / QC-review / input-output). See "The full pipeline"
   below for the text equivalent.
5. `MVP/DAR SALA - Residential Green Building - July 2026.pdf` — the
   reference deck. Its site analysis, architectural proposal, and
   financial pages are the ground-truth example of what the FINAL
   assembled output (end of the pipeline) should look like. Several
   real numbers from this deck (parcel dimensions, unit sizes, GDV) are
   already used as validation benchmarks elsewhere in this repo -- see
   `dar_ai/envelope.py` and `tests/test_envelope.py`.
6. `README.md` — technical detail for the pieces already built (Steps 2
   and 3, this repo's code).

## The bigger picture: what Dar.AI's Architectural Proposal agent is

Dar.AI (a Daba.Dar product) generates a preliminary real-estate
feasibility report for a property. This repo builds ONE section of that
report — the Architectural Proposal — as a 7-stage agent pipeline:

| # | Stage | Type | Status |
|---|---|---|---|
| 1 | Property + zoning input | input/output | n/a — upstream data |
| 2 | **Zoning envelope calculator** | deterministic | **BUILT — this repo** |
| 3 | **Massing & unit-mix engine** | deterministic | **BUILT (first version) — this repo** |
| 4 | Grasshopper generation (plans, sections, isometric) | CAD generation | NOT built |
| 5 | Narrative generation | LLM | NOT built |
| 6 | Consistency QC validator (+ human review if flagged) | QC/review | NOT built |
| 7 | Assembled architectural proposal | input/output | NOT built — feeds Epic 9 (report generation), which is a separate, larger piece of Dar.AI not covered by this repo at all |

**This repo (`dar_ai/`, `tests/`, `scripts/`) implements Stage 2 and
Stage 3 (first version).** Everything from Stage 4 onward is scoped in
the tech spec but not written. Stage 4 in particular is not a pure-Python
task the way Stages 2-3 were — see "What's next" below before assuming
it can be built the same way. Do not assume any of Stage 4+ exists; do
not start building it without being explicitly asked.

## We are working through this step by step. Do not skip ahead.

The user is building this one stage at a time, deliberately, with each
stage validated against real data before moving to the next (Stage 2
took multiple rounds of finding and fixing real discrepancies before
being trusted -- see below). If asked a question that touches Stage 3+,
answer from the tech spec's design, but do NOT start writing Stage 3+
code unless explicitly asked to. If asked to "continue" or "move
forward" ambiguously, ask which stage before assuming it means "build
the next one."

## Current status: Stage 2 is DONE; Stage 3 (first version) is BUILT. Do not re-derive either.

The model in `dar_ai/envelope.py` is confirmed correct against real
Casablanca Maarif test plots (all 3 match exactly) and cross-validated
against a second, independently-built implementation. Treat the formula
there as settled, not a draft — read its module docstring before
touching it, it explains the full derivation and why each piece is
there.

`dar_ai/massing.py`'s `compute_massing_program()` (Stage 3) is validated
exactly against the real per-floor unit counts embedded in
`data/unit_mix/morocco/sale.json` (from the real Dar Sala project) — see
that module's docstring for the derivation, and `tests/test_massing.py`
for the regression test (which deliberately uses a hand-built
`BuildableEnvelope` fixture, not `compute_buildable_envelope()`'s actual
output for that plot, to stay decoupled from Discrepancy #2 below — see
that test file for why). This is the MVP heuristic the tech spec calls
sufficient for now (ground floor / typical floors / top floor, single
footprint value per level, no true optimizer) — not a placeholder to be
casually replaced. `scripts/generate_plot_report.py` now runs both
stages end to end and writes a `massing_program` section into
`output/<plot_id>.json`.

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
   on it without real evidence.
3. **Stage 3's net-sellable-area formula uses `efficiency_ratio` only**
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

## Conventions

- Python only, stdlib where possible. No pip dependencies currently
  required for `dar_ai/`, `tests/`, or `scripts/generate_plot_report.py`.
- Tests in `tests/test_envelope.py` (Stage 2) and `tests/test_massing.py`
  (Stage 3) use plain `assert` + a custom colored pass/fail runner (not
  pytest), and run ALL tests even if one fails, reporting a summary at
  the end. Run with: `python3 tests/test_envelope.py` and
  `python3 tests/test_massing.py`.
- Every `BuildableEnvelope` field is documented in its dataclass
  docstring in `dar_ai/schemas.py`; every Stage 3 dataclass
  (`MassingProgram`, `UnitMixConvention`, etc.) is documented in
  `dar_ai/massing_schemas.py` — read those before adding new fields or
  reports that consume this output.
- Zoning data: `data/zones/morocco/<city>.csv`. Plot data (real and/or
  synthetic, labeled per-file): `data/plots/morocco/<city>/*.csv`.
  Unit-mix convention data: `data/unit_mix/morocco/<city>.json` (schema
  in `MVP/City_Unit-Mix_convention_Table.md`).
- `scripts/generate_plot_report.py` runs Stage 2 + Stage 3 end to end
  and produces the boss-facing readable JSON report in
  `output/<plot_id>.json` (now including a `massing_program` section).
  This is presentation output, not source data — never hand-edit files
  in `output/`.
- Never invent zoning/GFA/unit numbers that aren't derived from either
  the digitized zoning data or an explicitly-labeled synthetic
  assumption. This mirrors the product's own core principle (see the
  functional spec in `MVP/` if present): never silently invent
  unavailable regulatory or financial facts. This applies to every
  future stage too, not just Stage 2 -- e.g. Stage 5's narrative
  generation must be grounded strictly in Stage 2-4's computed outputs,
  per the tech spec.

## What's next: Stage 4 — Grasshopper generation (CAD)

Not built, and **not** a pure-Python task the way Stages 2-3 were. It
requires Rhino + Grasshopper, invoked headlessly via Rhino.Compute (a
REST server Rhino ships), plus a `.gh` parametric definition built
visually inside Grasshopper's node-based editor by a computational
designer — that definition is not expressible as a Python/text file.
Neither piece is available in this environment: no Rhino/Rhino.Compute
installation exists here, and the `.gh` definition can't be designed
blind. The tech spec's own first step for this stage (Section 11) is
infrastructure, not code: "Stand up Rhino.Compute locally and validate
the round-trip... with a trivial test shape before building the real
definition" — that has to happen outside this environment first.

If asked to work on Stage 4, the realistic scope here is the Python-side
pieces only: the REST client that POSTs `BuildableEnvelope` +
`MassingProgram` to Rhino.Compute's `/grasshopper` endpoint and parses
the geometry response, and the JSON contract adapters — not the `.gh`
definition itself, and nothing that requires actually running or testing
against a live Rhino.Compute instance unless one exists and is reachable.

**Alternative next steps that ARE pure-Python and buildable here**, if
Stage 4 infrastructure isn't ready: extending Stage 3 with the
constraint-solver/GA optimizer the tech spec calls a "natural post-MVP
upgrade" over the current heuristic; a `PropertyInput` dataclass +
loader (currently Stage 3 just takes a bare `project_intention` string);
or polygon-based (non-rectangular) footprint support (Phase A.2, needs
`shapely`+`pyproj`, fully spec'd in `README.md`) — a shared prerequisite
for both Stage 2 and Stage 3's current rectangle-only limitation. As
always: confirm which of these the user actually wants before starting,
don't assume.