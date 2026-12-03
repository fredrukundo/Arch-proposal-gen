# How to run Dar.AI — step by step

A practical guide: which command to type, what you should see, and where the
files land. To understand what happens behind each command (how the plan is
designed, how Rhino is used), read `HOW_IT_WORKS.md`. Written on 2026-11-11, updated 2026-11-13 after Bucket 14. Every command below was
run on this PC before being written here.

---

## 1. Before you start

| Thing | What you need to know |
|---|---|
| Where to type commands | Open a terminal in the project folder: `C:\Users\ACER\Desktop\Arch-proposal-gen` |
| Python | Type `python` on this PC (version 3.15). On other machines it may be `python3`. Nothing needs to be installed. |
| Rhino | Only needed for the Rhino drawings (`--rhino`). Rhino 9 is installed here as an **evaluation copy valid until about 4 February 2027**. Everything else works without it. |
| Results | Everything is written to the `output/` folder. Never edit those files by hand: rerun the command instead. |
| A plot | Every command takes a **plot id**, for example `CASA-MAA-002`. Section 5 lists the ids and explains how to add your own. |

---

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

## 3. What you get, and where

All files are in `output/`. `<plot>` is the plot id.

| File | What it is | Open it with | Made by |
|---|---|---|---|
| `<plot>.json` | The readable report: plot, zoning used, what can be built, units, explanations | Any text editor | Step 1 |
| `<plot>.levels_details.html` | **The Levels Details table** in the page-3 format | A web browser | Step 1 |
| `<plot>.levels_details.json` | The same table as data | Text editor | Step 1 |
| `<plot>.program.json` | The unit program as data (for other tools) | Text editor | Step 1 |
| `<plot>.brief.json` | The design brief: the program plus all design rules | Text editor | Step 1 |
| `<plot>.plan.svg` | **The floor plan**, drawn by Python | A web browser | Step 2 |
| `<plot>.plan.pdf` | **The floor plan**, drawn by Rhino | A PDF reader | Step 2 with `--rhino` |
| `<plot>.plan.dxf` | The floor plan for AutoCAD and similar | A CAD program | Step 2 with `--rhino` |
| `<plot>.plan.3dm` | The floor plan as a Rhino file | Rhino | Step 2 with `--rhino` |
| `<plot>.proposal.pdf` | **The Architectural Proposal sheet** (one page, like page 3 of the Dar Sala deck) | A PDF reader | Step 3 |
| `<plot>.proposal.svg` | The same sheet, sharp at any zoom | A web browser | Step 3 |
| `<plot>.proposal.png` | The same sheet as a picture | Any image viewer | Step 3 |
| `<plot>.model.svg` | **The isometric view** of the building (a volume model) | A web browser | Step 4 |
| `<plot>.elevations.svg` | **The street and rear elevations** (line drawings) | A web browser | Step 4 |
| `<plot>.model.3dm` | **The 3D model**, to open and rotate | Rhino | Step 4 with `--rhino` |
| `<plot>.model.street.png` / `.model.rear.png` | Straight-on pictures of the street and rear faces from Rhino | Any image viewer | Step 4 with `--rhino` |
| `<plot>.model.png` | A shaded picture of the 3D model from Rhino | Any image viewer | Step 4 with `--rhino` |
| `<plot>.model.json` | The model as data: each level, its height and windows | Text editor | Step 4 |
| `<plot>.geometry.json` | Everything that was generated: each unit, room, size | Text editor | Step 2 |
| `<plot>.qc.json` | The check report: every failure and warning | Text editor | Step 2 |

Rhino may also leave `.3dmbak` and `.dxfbak` files. They are Rhino's own
backups and can be deleted.

### What Step 2 prints, and how to read it

```
Checks: PASSED (0 fail, 0 warning)
```

| You see | It means |
|---|---|
| `Checks: PASSED` | The plan respects the program and every rule that was checked |
| `Checks: FAILED` | At least one check failed. The lines below say which |
| `NOT PLACED:` | The generator could not lay this floor out. It lists why, and draws nothing |
| `rooms: NOT DRAWN` | That unit was placed as a block, but could not be divided into rooms. A `NOTE` line says why |
| `NOTE Level 1: ...` | Things to know that are not failures (unassigned area, rooms without a window, and so on) |
| `Rhino: ... all steps ok=True` | Rhino produced the PDF, DXF and Rhino file |

---

## 4. Every bucket: the command, what to expect, where it goes

### Calculation (built before the buckets)

```bash
python scripts/generate_plot_report.py CASA-MAA-002
```

- **Does:** reads the plot and its zoning, calculates the legal envelope and
  the unit program, writes the design brief.
- **Expect:** the report printed on screen, then four `Written:` lines.
- **Where:** `output/<plot>.json`, `.program.json`, `.brief.json`,
  `.levels_details.html` and `.levels_details.json`.

### Bucket 1 — the hand-off folder

```bash
python scripts/build_handoff_pack.py
```

- **Does:** rebuilds the briefs, the per-floor summary and the example
  result file for plots 001, 002 and 003.
- **Expect:** `Written:` and `Briefs copied to:` lines.
- **Where:** `handoff/c2_grasshopper/` (subfolders `briefs/` and `samples/`,
  and `program_summary.md`).
- **When to run it:** after any change to the rules or the calculation, so
  the example files stay in step.

### Bucket 2 — is a result file well-formed?

```bash
python scripts/check_geometry_result.py output/CASA-MAA-002.geometry.json CASA-MAA-002
```

- **Does:** checks that a result file is complete and belongs to this plot.
  It does not judge the design.
- **Expect:** `OK: well-formed Geometry Result ...` or `REJECTED ...` with
  the reason.
- **Where:** nothing is written.

### Bucket 3 — check a floor plan against the brief

```bash
python scripts/run_floorplan_qc.py output/CASA-MAA-002.geometry.json CASA-MAA-002
```

- **Does:** runs all floor-plan checks on a result file.
- **Expect:** `Result: PASSED (...)` or `FAILED (...)`, then every finding.
- **Where:** `output/<plot>.qc.json`.
- **Note:** Step 2 of the quick start already does this for you.

### Buckets 4, 5, 6 — not built

Whole-proposal checks, the export for the financial team, and the open data
decisions. There is nothing to run.

### Bucket 7 — the Levels Details table

Produced by the calculation command above. To compare with the architect's
Dar Sala page 3:

```bash
python scripts/build_dar_sala_reference_table.py
```

- **Does:** builds the table for the real Dar Sala building size and lists
  every cell that differs from the architect's table.
- **Expect:** the table, then `Differences from page 3: 7` and the seven
  lines. Seven is the correct, known number.
- **Where:** `output/DAR-SALA-REFERENCE.levels_details.html`.

### Bucket 8 — is Rhino reachable?

```bash
python scripts/rhino_smoke_test.py
```

```bash
python scripts/rhino_smoke_test.py --test grasshopper
```

- **Does:** the first makes Rhino draw and export a test outline; the second
  makes Rhino load Grasshopper and run a small Grasshopper file.
- **Expect:** a Rhino window opens and closes by itself (about 15 seconds),
  then a list of `OK` steps.
- **Where:** `output/rhino_test/`.
- **When to run it:** if the Rhino drawing stops working, to see whether
  Rhino itself is the problem.

### Bucket 9 — room lists

Nothing to run. The room lists are data:

- **Where:** `data/arch_rules/affordable_midrise.json`, in the section
  `unit_room_programs`.
- **Explained in:** `docs/room_lists/README.md`.

### Buckets 10 and 11 — the floor plan

```bash
python scripts/generate_floorplan.py CASA-MAA-002 --rhino
```

- **Does:** places the stair, landing and units; divides each unit into
  rooms with doors and windows; checks the result; draws it.
- **Expect:** a table of units, the area schedule, the room list of each
  unit, `Checks: PASSED`, then `Rhino: ... all steps ok=True`.
- **Where:** `output/<plot>.plan.svg`, `.plan.pdf`, `.plan.dxf`, `.plan.3dm`,
  `.geometry.json`, `.qc.json`.

### Bucket 12 — the Architectural Proposal sheet

```bash
python scripts/generate_proposal_sheet.py CASA-MAA-002
```

- **Does:** runs the whole chain for the plot and lays the results out on
  one landscape page: site plan, key figures, section, floor plan, Levels
  Details table, room schedule, and a status box.
- **Expect:** three `Written:` lines, then
  `Floor plan: generated. Checks: PASSED (0 fail, 0 warning)`.
- **Where:** `output/<plot>.proposal.svg`, `.proposal.pdf`, `.proposal.png`.
- **Rhino:** not needed. The PDF is made with the Edge or Chrome browser on
  this PC, running hidden. If neither is installed, only the SVG is written.
- **If the floor cannot be laid out:** you still get the sheet, with all the
  numbers, a red status box, and "Floor plan not generated for this plot"
  with the reasons.
- **Not on the sheet yet:** rendered views (façade and interior) and concept
  text. The status box says so.

### Buckets 13 and 14 — the 3D model, isometric view and elevations

```bash
python scripts/generate_building_model.py CASA-MAA-002 --rhino
```

- **Does:** stacks the floors into a simple 3D model (windows where the
  floor plan puts them) and draws its isometric view and its street and rear
  elevations. With `--rhino`, Rhino builds the 3D file and three shaded
  pictures (isometric, street face, rear face).
- **Expect:** the building size, one line per level (`designed`,
  `commercial` or `plain`, with its window count), then
  `Rhino: ... all steps ok=True`. The Rhino step takes about 40 seconds.
- **Where:** `output/<plot>.model.svg`, `.elevations.svg`, `.model.json`,
  and with `--rhino` `.model.3dm`, `.model.png`, `.model.street.png` and
  `.model.rear.png`.
- **Elevation names:** "street" and "rear", not "south" and "north" — the
  plot file does not say which way the street faces.
- **What it is:** a volume model. No façade design, balconies, materials or
  roof design. Floors that have no layout (for example a commercial ground
  floor) are plain boxes with no openings.
- **If the plot has no defined footprint shape:** it prints
  `3D model NOT built` with the reason.

---

## 5. Testing a different plot

### Plots that already exist

| City | Plot ids | File |
|---|---|---|
| Casablanca (Maârif) | `CASA-MAA-001` to `CASA-MAA-010` | `data/plots/morocco/casablanca/maarif_plots.csv` |
| Salé | `SALE-BAB-001`, `SALE-BAB-002`, `SALE-TAB-001`, `SALE-TAB-002`, `SALE-BET-001`, `SALE-BET-002`, `SALE-HSS-001`, `SALE-LAA-001`, `SALE-MED-001`, `SALE-MED-002` | `data/plots/morocco/sale/sale_plot.csv` |

Just run the commands of section 2 with another id.

### What to expect today (tested on all 20 plots, 2026-11-23)

The calculation (Step 1) works for 19 of the 20 plots. The floor plan
(Step 2) places 13 of them. Since 2026-11-23 a plan is drawn ONLY if every
flat gets its rooms, an entrance door, a facade window for each kitchen,
living room and bedroom, and a window or ventilation shaft for each
bathroom and WC; otherwise the floor is refused and the reason is given.

| Result of Step 2 | Plots | Layout |
|---|---|---|
| **Full plan: every flat with rooms, doors, light and air** | `CASA-MAA-001`, `002`, `004`, `006`, `008`, `009`, `SALE-BAB-002`, `SALE-BET-002`, `SALE-LAA-001`, `SALE-MED-001`, `SALE-MED-002`, `SALE-TAB-001`, `SALE-TAB-002` | Landing, or a corridor |
| **Not placed**, checks fail | `CASA-MAA-003`, `005`, `010` | The flats need more facade than the plot has once every kitchen is on a facade (003: 12 flats on 2 x 40 m; 005: the 2-bedroom flat needs 10.1 m, gets 9.2; 010: a 36 m² studio 4.27 m wide needs 4.90) |
| **Not placed**, checks fail | `CASA-MAA-007`, `SALE-BET-001`, `SALE-HSS-001` | No arrangement respects the rules (007 misses by a few centimetres; the two Salé plots are 5 m deep, less than the stair) |

All 13 placed plans pass every check. That includes the room-depth rule
of Casablanca's regulation (art. 63): a living room, bedroom or main room
is at most twice as deep as the height to the top of its window, 4.80 m
here. Deeper flats get an entrance hall and storage behind those rooms.
| Stops with an error | `SALE-BAB-001` | The plot is too small for any unit; the calculation itself says so |

Three floor arrangements exist: flats around one **landing** (up to 4
flats), a **single-loaded corridor** (all flats along the street, for
shallow floors) and a **double-loaded corridor** (flats on both sides, for
more than 4 flats). The generator picks the one that fits. When zoning
fixes only the footprint's area (CES), it proposes a shape: the full street
frontage with a reduced depth.

"Not placed" is the honest answer, not a bug: the generator refuses to draw
a plan it cannot do properly.

### Adding your own plot

1. Open the plot file for the city (see the table above) in Excel or a text
   editor.
2. Add one line. The columns are:

| Column | Meaning | Example |
|---|---|---|
| `plot_id` | A unique name you choose | `CASA-MAA-011` |
| `lat`, `lng` | Coordinates | `33.5685`, `-7.6380` |
| `area_sqm` | Plot area in m² | `423` |
| `width_m` | **Front-to-back** dimension, in metres | `18` |
| `depth_m` | Dimension **along the street**, in metres | `24` |
| `shape` | `rectangular` | `rectangular` |
| `neighbourhood` | Must match the zoning file **exactly**, accents included | `Maârif (core)` |
| `city` | City name | `Casablanca` |
| `current_floors`, `current_gfa_sqm` | The existing building, or leave empty | `1`, `200` |
| `zone_code` | A label, free text | `Maârif-core-mixed` |

3. Save the file as CSV (UTF-8), then run the commands of section 2 with
   your new `plot_id`.

**Three things that commonly go wrong:**

- **`width_m` and `depth_m` are the opposite of what the names suggest.**
  `width_m` is front to back; `depth_m` runs along the street.
- **The neighbourhood must exist in the zoning file.** Look in
  `data/zones/morocco/<city>.csv`, column `neighbourhood`, and copy the name
  exactly. If it is wrong, the error message lists the valid names.
- **Only rectangular plots are supported.**

### A plot in another city

Zoning and unit data exist for nine cities: Agadir, Casablanca, Fès,
Kénitra, Marrakech, Rabat, Salé, Tanger, Tétouan. To use a city other than
Casablanca or Salé, create a folder and a CSV file for it, with the same
columns:

```
data/plots/morocco/<city>/<any_name>.csv
```

For example `data/plots/morocco/rabat/rabat_plots.csv`. No plot of these
other cities has been tested yet.

---

## 6. Repeating the process

### Regenerate one plot from scratch

Run the commands of section 2 again. They overwrite the old files.

### Regenerate the three reference plots

```bash
python scripts/build_handoff_pack.py
```

```bash
python scripts/generate_floorplan.py CASA-MAA-001 --rhino
```

```bash
python scripts/generate_floorplan.py CASA-MAA-002 --rhino
```

```bash
python scripts/generate_floorplan.py CASA-MAA-003
```

```bash
python scripts/generate_proposal_sheet.py CASA-MAA-002
```

```bash
python scripts/generate_building_model.py CASA-MAA-002 --rhino
```

The first command also reruns the calculation for plots 001, 002 and 003.

### After you change a rule or a number

Rules live in `data/arch_rules/affordable_midrise.json`; unit sizes and
mixes in `data/unit_mix/morocco/<city>.json`; zoning in
`data/zones/morocco/<city>.csv`. After any change:

1. Run all the tests (below). They tell you if something broke.
2. Run `python scripts/build_handoff_pack.py`.
3. Rerun section 2 for the plots you care about.

### Run all the tests

Ten commands. Each should end with `All N tests passed`.

```bash
python tests/test_envelope.py
```

```bash
python tests/test_massing.py
```

```bash
python tests/test_design_brief.py
```

```bash
python tests/test_geometry_result.py
```

```bash
python tests/test_floorplan_qc.py
```

```bash
python tests/test_levels_details.py
```

```bash
python tests/test_floorplan_generator.py
```

```bash
python tests/test_proposal_sheet.py
```

```bash
python tests/test_building_model.py
```

```bash
python tests/test_plan_adjustment.py
```

Expected today: 5, 14, 25, 10, 15, 9, 28, 8, 9 and 6 tests — 129 in total.

**Note on unit counts.** When the drawn plan fits an extra flat in leftover
floor area, every command reports the plan's count (for example 10 flats on
CASA-MAA-002) and states the unit calculation's own count beside it (8).

---

## 7. If something goes wrong

| What you see | What to do |
|---|---|
| `Python was not found` | Type `python` instead of `python3` |
| `No plot found with plot_id=...` | The id is not in any plot file. Check the spelling, or add the plot (section 5) |
| `no neighbourhood matching ...` | The `neighbourhood` in your plot line does not match the zoning file. The message lists the valid names |
| `MassingInfeasibleError ... footprint too small` | The plot is too small for any unit of that city's unit table |
| `<plot>.brief.json is missing` | Run Step 1 before the Rhino test |
| `Checks: FAILED` with `NOT PLACED` | The generator cannot lay this floor out yet. See section 5 |
| `Rhino.exe not found` | Rhino is not installed, or is somewhere unusual. Run without `--rhino` |
| A Rhino window opens and **stays open** | Rhino is probably asking for a licence or sign-in. Complete it in that window, close Rhino, run the command again |
| `Rhino did not close in time` | Same as above. After 4 February 2027 this will happen because the evaluation licence has ended |
| `No Edge or Chrome browser found` | The sheet's PDF and PNG need one of those browsers. The SVG is still complete; open it in any browser and print it to PDF |
| `Script path contains spaces` | The project folder path must not contain spaces. Move the project to a path without spaces |
| The plan looks wrong but the checks pass | The checks cover the rules listed in `handoff/c2_grasshopper/QC_CHECKS.md`. Doors, furniture and stair steps are not checked. Tell Claude what looks wrong |

---

## 8. What not to do

- **Do not edit files in `output/` by hand.** Rerun the command.
- **Do not edit `handoff/c2_grasshopper/briefs/` or `program_summary.md`.**
  They are generated by `scripts/build_handoff_pack.py`.
- **Do not change a rule value without a source.** Every value in the rule
  file carries where it came from and how firm it is (`verified`,
  `configured`, `estimated`).
- **Do not treat a plan as final.** Many inputs are estimates. Every plan
  says so, and is meant for an architect to verify.
