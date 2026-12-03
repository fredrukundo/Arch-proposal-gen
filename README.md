# Dar.AI — Development Engine (Phase A & B) + Design Brief (Phase C1)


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

## 2. Quick start: the whole process for one plot

Four commands. Replace `CASA-MAA-002` with your plot id.

If you only want the finished page, Step 3 alone is enough: it reruns the
calculation and the floor plan itself.

**Step 1 — calculate what can be built, the units, and the Levels Details table:**

```bash
python scripts/generate_plot_report.py CASA-MAA-002
```

**Step 2 — generate, check and draw the floor plan:**

```bash
python scripts/generate_floorplan.py CASA-MAA-002 --rhino
```

Add `--keep-job` to keep a copy of the file that is handed to Rhino
(`output/<plot>.plan.rhino_job.json`), if you want to read exactly what
Rhino was told to draw.

Leave out `--rhino` to skip the Rhino drawing (faster, no Rhino window):

```bash
python scripts/generate_floorplan.py CASA-MAA-002
```

**Step 3 — put everything on one page (the "Architectural Proposal" sheet):**

```bash
python scripts/generate_proposal_sheet.py CASA-MAA-002
```

**Step 4 — the 3D model, to open and rotate in Rhino (optional):**

```bash
python scripts/generate_building_model.py CASA-MAA-002 --rhino
```

The sheet of Step 3 already contains the isometric view and the elevations;
Step 4 is only needed for the separate drawings and the 3D file.

To give the sheet a project name instead of the plot id:

```bash
python scripts/generate_proposal_sheet.py CASA-MAA-002 --title "Residence Maarif"
```

That is all. Then open the files listed in section 3.

---