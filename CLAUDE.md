# Dar.AI — Project Instructions for Claude Code

## What this project is

Dar.AI Feasibility Engine (Daba.Dar product). This repo is one piece of
it: the **zoning envelope calculator** — Step 2 of the Architectural
Proposal agent pipeline. Given a plot (dimensions, area) and its zoning
rules (COS/CES/height/setbacks), it computes the buildable envelope:
footprint, max GFA, max floors. Read `SUMMARY.md` first for the
non-technical version, `README.md` for the technical detail.

## Current status: Phase A is DONE and validated. Do not re-derive it.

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
  colored pass/fail runner (not pytest). Run with:
  `python3 tests/test_envelope.py`
- Every `BuildableEnvelope` field is documented in its dataclass
  docstring in `dar_ai/schemas.py` — read that before adding new fields
  or reports that consume this output.
- Zoning data: `data/zones/morocco/<city>.csv`. Plot data (real and/or
  synthetic, labeled per-file): `data/plots/morocco/<city>/*.csv`.
- Never invent zoning/GFA/unit numbers that aren't derived from either
  the digitized zoning data or an explicitly-labeled synthetic
  assumption. This mirrors the product's own core principle (see the
  original functional spec if present): never silently invent
  unavailable regulatory or financial facts.

## What's next: Step 3 — Massing & unit-mix engine

Not built yet. Takes `BuildableEnvelope` (this repo's output) and turns
it into an actual program of units (how many studios, 1BRs, etc.) using
a **unit-mix convention table** (typology sizes, net-to-gross
efficiency, level-use conventions) that has NOT been populated with
real data yet — only scoped in prior discussion. If asked to build
Step 3, ask whether that table exists yet before assuming placeholder
values are acceptable to ship.