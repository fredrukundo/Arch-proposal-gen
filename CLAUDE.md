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
   unit-mix convention table Step 3 (massing engine) will need. Not yet
   populated with real data for any city — this is a schema, not a
   dataset.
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
6. `README.md` — technical detail for the specific piece already built
   (Step 2, this repo's code).

## The bigger picture: what Dar.AI's Architectural Proposal agent is

Dar.AI (a Daba.Dar product) generates a preliminary real-estate
feasibility report for a property. This repo builds ONE section of that
report — the Architectural Proposal — as a 7-stage agent pipeline:

| # | Stage | Type | Status |
|---|---|---|---|
| 1 | Property + zoning input | input/output | n/a — upstream data |
| 2 | **Zoning envelope calculator** | deterministic | **BUILT — this repo** |
| 3 | Massing & unit-mix engine | deterministic | NOT built |
| 4 | Grasshopper generation (plans, sections, isometric) | CAD generation | NOT built |
| 5 | Narrative generation | LLM | NOT built |
| 6 | Consistency QC validator (+ human review if flagged) | QC/review | NOT built |
| 7 | Assembled architectural proposal | input/output | NOT built — feeds Epic 9 (report generation), which is a separate, larger piece of Dar.AI not covered by this repo at all |

**This repo (`dar_ai/`, `tests/`, `scripts/`) implements ONLY Stage 2.**
Everything from Stage 3 onward is scoped in the tech spec but not
written. Do not assume any of it exists; do not start building it
without being explicitly asked.

## We are working through this step by step. Do not skip ahead.

The user is building this one stage at a time, deliberately, with each
stage validated against real data before moving to the next (Stage 2
took multiple rounds of finding and fixing real discrepancies before
being trusted -- see below). If asked a question that touches Stage 3+,
answer from the tech spec's design, but do NOT start writing Stage 3+
code unless explicitly asked to. If asked to "continue" or "move
forward" ambiguously, ask which stage before assuming it means "build
the next one."

## Current status: Stage 2 (this repo) is DONE and validated. Do not re-derive it.

The model in `dar_ai/envelope.py` is confirmed correct against real
Casablanca Maarif test plots (all 3 match exactly) and cross-validated
against a second, independently-built implementation. Treat the formula
there as settled, not a draft — read its module docstring before
touching it, it explains the full derivation and why each piece is
there.

## Two things that look like bugs but are NOT to be "fixed" by guessing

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
   information, not to patch the formula.

## Conventions

- Python only, stdlib where possible. No pip dependencies currently
  required for `dar_ai/`, `tests/`, or `scripts/generate_plot_report.py`.
- Tests in `tests/test_envelope.py` use plain `assert` + a custom
  colored pass/fail runner (not pytest), and run ALL tests even if one
  fails, reporting a summary at the end. Run with:
  `python3 tests/test_envelope.py`
- Every `BuildableEnvelope` field is documented in its dataclass
  docstring in `dar_ai/schemas.py` — read that before adding new fields
  or reports that consume this output.
- Zoning data: `data/zones/morocco/<city>.csv`. Plot data (real and/or
  synthetic, labeled per-file): `data/plots/morocco/<city>/*.csv`.
- `scripts/generate_plot_report.py` produces the boss-facing readable
  JSON report in `output/<plot_id>.json`. This is presentation output,
  not source data — never hand-edit files in `output/`.
- Never invent zoning/GFA/unit numbers that aren't derived from either
  the digitized zoning data or an explicitly-labeled synthetic
  assumption. This mirrors the product's own core principle (see the
  functional spec in `MVP/` if present): never silently invent
  unavailable regulatory or financial facts. This applies to every
  future stage too, not just Stage 2 -- e.g. Stage 5's narrative
  generation must be grounded strictly in Stage 2-4's computed outputs,
  per the tech spec.

## What's next: Stage 3 — Massing & unit-mix engine

Not built yet. Takes `BuildableEnvelope` (this repo's output) and turns
it into an actual program of units (how many studios, 1BRs, etc.) using
the unit-mix convention table (typology sizes, net-to-gross efficiency,
level-use conventions) specified in `MVP/City_Unit-Mix_convention_Table.md`
— that table's SCHEMA is designed but has NOT been populated with real
data for any city yet. If asked to build Stage 3, ask whether real
unit-mix data exists yet before assuming placeholder values are
acceptable to ship, and confirm the user actually wants to start Stage 3
now rather than continue refining Stage 2.