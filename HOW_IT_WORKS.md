# How Dar.AI works, from the plot to the drawing

This file explains what happens technically, step by step, with the file
that does each step. It is written for someone who understands the
calculation part and wants to understand the design part.

For the commands to type, see `HOW_TO_RUN.md`. This file is the "why and
how"; that one is the "what to type".

---

## 1. The short answers to your questions

**Who designs the floor plan?**
Python code in this project. Not Rhino, not Grasshopper, and not an AI model.
The code follows fixed rules, so the same plot always gives the same plan.

**What does Rhino do?**
Rhino only draws. Python works out where every wall, room, door and window
goes, writes that list into a file, and Rhino draws what is in the file.
Rhino decides nothing.

**Who opens Rhino?**
A Python script opens it, by running the Rhino program with one command
line. Rhino then runs a small script, saves its files, and closes itself.
Nobody clicks anything.

**Can you do it without Claude Code?**
Yes. Claude wrote the code, but the code runs by itself. Open any terminal
(PowerShell, Command Prompt, the VS Code terminal) in the project folder and
type the same commands. No AI is involved when the commands run.

**How does the unit program reach Rhino?**
Through a chain of files. Each step reads the file of the step before and
writes a new one. The last file in the chain is a plain list of shapes, and
that is the only thing Rhino ever sees. Rhino never sees "2 studios and one
2-bedroom flat"; it sees "draw a rectangle from here to here".

**What is a "bucket"?**
Only a name for one piece of work, used to plan and review step by step. It
is not something in the code. Section 8 lists which files each bucket added.

---

## 2. The whole chain on one page

Each line is one step. The arrow shows the file it produces. All result
files are in the `output/` folder; `<plot>` is the plot id, for example
`CASA-MAA-002`.

```
 YOUR DATA                     plot (size, city)  +  zoning rules  +  unit sizes  +  design rules
                               data/plots/...       data/zones/...    data/unit_mix/...  data/arch_rules/...
                                      |
 STEP 1  legal envelope               |   dar_ai/envelope.py
                                      v
 STEP 2  unit program                 |   dar_ai/massing.py
                                      v
                               <plot>.program.json          "what must be built"
                                      |
 STEP 3  design brief                 |   dar_ai/design_brief.py
                                      v
                               <plot>.brief.json            "what must be built + the rules to design it"
                                      |
 STEP 4  place stair + flats          |   dar_ai/floorplan_generator.py
 STEP 5  divide flats into rooms      |   dar_ai/room_layout.py
 STEP 6  doors and windows            |   dar_ai/room_layout.py
                                      v
                               <plot>.geometry.json         "what was designed": every flat, room, size
                                      |
 STEP 7  check the design             |   dar_ai/floorplan_qc.py
                                      v
                               <plot>.qc.json               "does it respect the brief?"
                                      |
 STEP 8  draw the plan                |   dar_ai/floorplan_drawing.py
                                      |---->  <plot>.plan.svg                       drawn by Python
                                      |---->  rhino_job.json  --> RHINO -->  <plot>.plan.pdf / .dxf / .3dm
                                      |
 STEP 9  3D model and elevations      |   dar_ai/building_model.py
                                      |---->  <plot>.model.svg, <plot>.elevations.svg   drawn by Python
                                      |---->  rhino_job.json  --> RHINO -->  <plot>.model.3dm / .png
                                      |
 STEP 10 the one-page sheet           |   dar_ai/proposal_sheet.py
                                      v
                               <plot>.proposal.pdf          the page to show
```

Steps 1 and 2 are the calculation you already understand. Steps 3 to 10 are
the design part, explained below.

---

## 3. Step 3: the design brief (the bridge between numbers and design)

**File:** `dar_ai/design_brief.py`
**Reads:** `<plot>.program.json` and `data/arch_rules/affordable_midrise.json`
**Writes:** `<plot>.brief.json`

The unit program says *what* to build. The design brief adds *how* it may be
designed. It is one file that holds:

- the floor plate: 24 m along the street, 14 m front to back;
- the flats on each floor, each with its exact area;
- every design rule, each with a value, a source and how firm it is.

Here is one flat exactly as it appears in the brief for `CASA-MAA-002`:

```json
{"typology_id": "apartment_2BR", "count": 1, "target_net_area_m2": 79.29}
```

And some of the rules the design steps read from the same file:

| Rule | Value |
|---|---|
| Stair core size (no lift) | 2.5 × 5.0 m |
| Landing: narrowest width | 1.40 m |
| Flat depth from the window wall | between 5 and 9 m |
| Outer wall / wall between flats / wall inside a flat | 0.25 / 0.20 / 0.10 m |
| Bedroom minimum | 9 m², 2.5 m wide |
| Living room minimum | 12 m², 3.0 m wide |
| Window area | at least 1/6 of the room's floor area |
| Rooms in a 2-bedroom flat | living room, 2 bedrooms, kitchen, bathroom, WC |

**The design steps read only this brief.** They never go back to the zoning
or the unit calculation. That is the point of the brief: one agreed
instruction sheet.

---

## 4. Step 4: placing the stair and the flats

**File:** `dar_ai/floorplan_generator.py`
**Reads:** the brief. **Produces:** one rectangle for each flat, the stair
and the landing.

This is plain arithmetic, done by rule. For `CASA-MAA-002` (4 flats on a
24 × 14 m floor) it goes like this:

1. **Shrink the floor by the outer walls.** 24 m minus two 0.25 m walls
   leaves 23.5 m inside.
2. **Put the two largest flats on the street side.** The brief ranks the
   2-bedroom and the 1-bedroom first.
3. **Work out how deep that street row must be** so the two flats exactly
   fill the 23.5 m. Their areas are 79.29 + 61.00 = 140.29 m². The usable
   width is 23.5 minus one 0.20 m wall between them = 23.3 m. So the depth
   is 140.29 ÷ 23.3 = **6.02 m**.
4. **Each flat's width follows from its area:** 79.29 ÷ 6.02 = 13.17 m and
   61.00 ÷ 6.02 = 10.13 m.
5. **The two studios go behind, against the two side walls.** The space
   left behind the street row is 14 − 0.5 − 6.02 − 0.2 = 7.28 m deep, so each
   studio is 44.57 ÷ 7.28 = 6.12 m wide.
6. **The middle of the rear is what remains.** The landing (1.40 m deep)
   goes across it so that all four flats touch it. The 2.5 × 5.0 m stair goes
   behind the landing.
7. **Whatever is still empty is labelled "unassigned common area"**
   (51.31 m² here). It is shown, never hidden.
8. **Check the rules.** Is every flat between 5 and 9 m deep? Does each one
   touch the landing? Is each one within 15 m of the stair? If any answer is
   no, the code tries the next arrangement.

If no arrangement respects the rules, the code stops and reports
**"not placed"** with the reasons. It never squeezes or stretches a flat to
make things fit, because that would change the unit program.

**Bigger or shallower floors (added 2026-11-23,
`dar_ai/corridor_layout.py`).** The steps above are the "landing" layout,
for up to 4 flats. When it does not fit, two corridor layouts are tried:

- **Double-loaded corridor:** a row of flats on the street, a row at the
  rear, a corridor between them. Used for more than 4 flats per floor.
- **Single-loaded corridor:** all flats in one row along the street, a
  corridor behind them. Used for shallow floors.

The same arithmetic applies: each row's depth is solved so its flats fill
the floor's width, within 5 to 9 m. The stair is tried in every possible
place. If no single stair keeps every door within 15 m, a second stair is
added and reported as a warning (the rules require only one).

**Light wells (added the same day).** When the corridor zone of a
double-loaded floor is wider than needed, the corridor is narrowed to its
1.40 m minimum and the spare strip becomes light wells, open to the sky.
Each flat on that side crosses the strip by a short entry passage. Kitchens,
bathrooms and WCs facing a well get a window onto it. Every stair and every
spare area reached from the corridor also gets a door.

**Flats added by the plan.** The unit calculation deducts about a third of
each floor for walls, stair and corridors; a drawn plan often needs less,
which leaves an "unassigned" area. After the plan is drawn, the generator
checks whether that area can hold one more flat of the mix (size, windows,
depth, door, distance to the stair, rooms). If it can, the flat is added to
the plan and to the building's numbers, and parking is re-sized with the same
rule as before. The calculation's own count stays visible beside it ("the
unit calculation alone gives 8, the plan 10"). Every remaining leftover gets
a use: storage or a technical cupboard if a door from the landing reaches
it, otherwise a shaft or an enclosed space for the architect to decide.
`dar_ai/plan_adjustment.py` does this, and every command goes through it.

**Footprints with an area but no shape.** On some plots (CASA-MAA-003),
zoning fixes how much ground the building may cover (960 m²) but not its
shape. The brief then proposes one: the full street front, with the depth
reduced so the area matches (40 × 24 m). This is a design assumption,
marked estimated, and the plan says so.

The result is a list of rectangles with coordinates in metres. Position
(0, 0) is the street corner of the floor; x runs along the street, y runs
from the street to the rear.

---

## 5. Steps 5 and 6: rooms, doors and windows

**File:** `dar_ai/room_layout.py`
**Reads:** each flat's rectangle, plus the room list and room rules from the
brief. **Produces:** one rectangle for each room, plus doors and windows.

Again by rule, following Casablanca's building regulation (the *Arrêté
Municipal Permanent*): every kitchen, living room and bedroom has a window
on the facade; every bathroom and WC has a window or a ventilation shaft
(at least 0.80 × 1.00 m); no WC door opens into a kitchen or a living room
or bedroom. The usual Moroccan arrangement does this: the "day" rooms and
the kitchen along the facade, the bathroom and WC grouped at the back
around a shaft. There are four patterns ("templates"):

**An apartment** (living room and bedrooms), entered from the landing:

- the living room takes one end, from the window wall to the back;
- beside it, three strips parallel to the window wall: the kitchen and the
  bedrooms on the window wall, then a 1.00 m hall, then a 1.50 m strip with
  bathroom | shaft | WC (and a storage cupboard with any spare length);
- each room starts at its minimum size; spare width is shared out.

**A deep apartment:** the same three strips across the whole flat (living
room, kitchen and bedrooms on the facade), and an entry passage at the back.

**A flat with two facades** (from the street to the rear), entered from the
side: living room and kitchen on one facade, a hall across the middle,
bedrooms, bathroom and WC on the other facade (they get windows, so no
shaft is needed).

**A studio:** the main room and an open kitchen zone side by side on the
window wall; at the entrance end the entry, the bathroom and its shaft.

Then:

- **Windows:** each room on an outside wall gets one, sized to 1/6 of the
  room's area (a kitchen: at least 1 m²), 1.50 m tall with its top at
  2.40 m.
- **Room depth:** the regulation allows a living room, bedroom or main room
  to be at most twice as deep as the height to the top of its window:
  4.80 m. In a deeper flat the living room stops at 4.80 m and an entrance
  hall fills the space behind it; behind the bedrooms the bathroom strip
  and storage get deeper.
- **Doors:** one entrance per flat on the landing; one door per room onto
  the hall.
- **A safety check:** the code walks from the landing through the doors and
  confirms every room can be reached.

If a flat cannot be divided this way, the code tries the entrance door at
other places along the landing wall and the other arrangements of the
floor. If no arrangement gives every flat its rooms, door, light and air,
**the floor is not drawn** and the sheet says why. A flat without a door or
a dark kitchen is never drawn, and no room is drawn below its minimum.

**Everything from steps 4 to 6 is saved in `<plot>.geometry.json`.** This is
one bedroom from that file:

```json
{"room_type": "bedroom", "area_m2": 11.34, "min_width_m": 3.32,
 "has_facade_opening": true, "window_area_m2": 1.89,
 "opens_onto": "facade", "depth_from_window_m": 3.32,
 "outline": [[...], [...], [...], [...]]}
```

`opens_onto` says how the room gets light or air: `facade`, `light_well` or
`shaft`.

The `outline` is the four corners of the room, in metres. This is the design.
Everything after this point only checks it or draws it.

---

## 6. Step 7: checking the design

**File:** `dar_ai/floorplan_qc.py`
**Reads:** `<plot>.geometry.json` and the brief. **Writes:** `<plot>.qc.json`

A separate piece of code compares what was designed with what the brief
asked for: the right number of flats, inside the floor plate, landing wide
enough, rooms above their minimums, a window where one is required, each
flat containing its required rooms.

It reports each problem as a **fail** (breaks a firm rule or the program) or
a **warning** (breaks a rule that is still an estimate). It is deliberately
separate from the code that designs, so a mistake in one is caught by the
other.

---

## 7. Step 8: how Rhino is used, exactly

This is the part that is easy to misunderstand, so here it is in full.

### 7.1 Two drawings from one list

`dar_ai/floorplan_drawing.py` turns the design into one list of things to
draw: rectangles, labels, door swings, window marks, dimension lines.

That one list is used twice:

- **Python draws it** as `<plot>.plan.svg`. No Rhino involved.
- **Rhino draws it** as `<plot>.plan.pdf`, `.dxf` and `.3dm`.

Because both come from the same list, the two drawings cannot disagree.

### 7.2 The hand-off file

Before starting Rhino, Python writes the list into a file called
`rhino_job.json` in `output/`. This is the only thing passed to Rhino.

Here is one item from that file, the hall of the 2-bedroom flat:

```json
{"layer": "room",
 "outline": [[0.25, 3.371], [8.991, 3.371], [8.991, 4.371], [0.25, 4.371]],
 "label_lines": ["Hall", "8.74 m²"],
 "label_point": [4.62, 3.871]}
```

It says: on the layer called "room", draw a shape through these four points,
and write "Hall" and "8.74 m²" at this point. The file for `CASA-MAA-002`
holds 28 shapes, 7 windows, 30 door lines and 55 dimension lines.

Notice what is **not** in it: no unit program, no rules, no zoning. By this
point all decisions are made.

### 7.3 Starting Rhino

`dar_ai/rhino_runner.py` starts Rhino with this command line:

```
"C:\Program Files\Rhino 9\System\Rhino.exe" /nosplash /notemplate
    /runscript="-_RunPythonScript C:\...\Arch-proposal-gen\rhino\draw_plan.py"
```

In plain words: "Rhino, start without the splash screen, with an empty file,
and immediately run this script."

Python also tells Rhino where the hand-off file is, through a setting called
`DARAI_RHINO_JOB` that the Rhino script reads when it starts.

### 7.4 What happens inside Rhino

`rhino/draw_plan.py` is the script that runs inside Rhino. It does only this:

1. read `rhino_job.json`;
2. for each shape, draw a closed line through its points, on its layer;
3. write each label at its point;
4. draw the door swings, windows and dimension lines;
5. switch to the top view;
6. save a Rhino file, export a PDF and a DXF;
7. write a short report saying which steps worked;
8. close Rhino.

It contains no design logic. If you opened it, you would find only "read the
list, draw each item".

### 7.5 Back in Python

Python waits until Rhino closes, reads Rhino's report, prints
`Rhino: ... all steps ok=True`, and deletes the temporary hand-off file.

The whole round trip takes about 10 to 20 seconds. A Rhino window appears
and closes during that time.

### 7.6 See the hand-off file for yourself

Normally the hand-off file is deleted. Add `--keep-job` to keep a copy:

```bash
python scripts/generate_floorplan.py CASA-MAA-002 --rhino --keep-job
```

Then open `output/CASA-MAA-002.plan.rhino_job.json` in any text editor. That
is, word for word, everything Rhino was told.

### 7.7 Using Rhino yourself

- **To look at a result:** double-click `output/CASA-MAA-002.plan.3dm` or
  `output/CASA-MAA-002.model.3dm`. It opens in Rhino like any Rhino file. You
  can zoom, rotate, measure, and edit it by hand.
- **To produce the files:** type the commands in any terminal. You do not
  open Rhino first; the command opens and closes it.
- **Claude Code is not needed for any of this.**

### 7.8 Where is Grasshopper?

Grasshopper is **not used** to make the plan. In Bucket 8 we proved that the
same method can open a Grasshopper file, feed it numbers and read the answer
back (`rhino/grasshopper_test.py`), so it is possible. But you chose to keep
the design logic in Python, with Rhino as the drawing tool, so today nothing
in the chain depends on Grasshopper.

### 7.9 The licence

Rhino on this PC is an evaluation copy, valid until about 4 February 2027.
After that, the Rhino outputs (`.pdf`, `.dxf`, `.3dm`, `.png`) stop working
until a licence is bought. Everything drawn by Python keeps working: the
plan SVG, the isometric, the elevations and the one-page sheet.

---

## 8. Steps 9 and 10: the 3D model, the elevations and the sheet

**3D model — `dar_ai/building_model.py`.** It stacks the floors: one box per
level, as large as the floor plate and one storey (3.6 m) high. On each
level that has a floor plan, it copies the windows of that plan onto the
street and rear walls. Floors without a plan (the commercial ground floor)
stay plain boxes.

The same hand-off method is used. This is one level and one window, exactly
as passed to Rhino:

```json
{"name": "Level 1", "kind": "designed", "min": [0.0, 0.0, 3.6], "max": [24.0, 14.0, 7.2]}
{"level": 1, "facade": "street", "min": [9.703, 0.0, 4.5], "max": [12.806, 0.25, 5.9]}
```

The first says: a box from corner (0, 0, 3.6) to corner (24, 14, 7.2). The
second says: cut a window recess 0.25 m deep between these corners.
`rhino/build_model.py` builds the boxes, cuts the recesses, saves the 3D
file and takes pictures.

**Elevations.** The street and rear faces of that same model, drawn flat by
Python.

**The sheet — `dar_ai/proposal_sheet.py`.** It collects everything onto one
page. It calculates nothing: every number is copied from an earlier step.
The PDF is made with the Edge browser on this PC, running hidden. Rhino is
not needed for the sheet.

---

## 9. Which files each bucket added

"Bucket" is only a planning word. This table maps each one to real files.

| Bucket | What it added | Main files |
|---|---|---|
| (before) | Legal envelope and unit program | `dar_ai/envelope.py`, `dar_ai/massing.py`, `scripts/generate_plot_report.py` |
| (before) | Design brief | `dar_ai/design_brief.py`, `data/arch_rules/affordable_midrise.json` |
| 1 | Example briefs and a field guide | `handoff/c2_grasshopper/`, `scripts/build_handoff_pack.py` |
| 2 | The format of the design file | `dar_ai/geometry_result.py` |
| 3 | The design checks | `dar_ai/floorplan_qc.py` |
| 7 | The Levels Details table | `dar_ai/levels_details.py` |
| 8 | Proof that Rhino can be driven by a command | `scripts/rhino_smoke_test.py`, `rhino/draw_test.py`, `rhino/grasshopper_test.py` |
| 9 | The list of rooms in each flat type | `data/arch_rules/affordable_midrise.json`, `docs/room_lists/` |
| 10 | Placing the stair and flats; drawing; starting Rhino | `dar_ai/floorplan_generator.py`, `dar_ai/floorplan_drawing.py`, `dar_ai/rhino_runner.py`, `rhino/draw_plan.py`, `scripts/generate_floorplan.py` |
| 11 | Rooms, doors, windows, dimensions | `dar_ai/room_layout.py` |
| 12 | The one-page sheet | `dar_ai/proposal_sheet.py`, `scripts/generate_proposal_sheet.py` |
| 13 | The 3D model and isometric view | `dar_ai/building_model.py`, `rhino/build_model.py`, `scripts/generate_building_model.py` |
| 14 | Elevations | `dar_ai/building_model.py` |

Buckets 4, 5 and 6 were planned but not built.

**How the folders divide the work:**

| Folder | What is in it |
|---|---|
| `data/` | Your inputs: plots, zoning, unit sizes, design rules |
| `dar_ai/` | The logic: calculation, design, checks, drawing |
| `scripts/` | The commands you type; each one calls code in `dar_ai/` |
| `rhino/` | The four small scripts that run inside Rhino |
| `tests/` | Automatic checks that the logic still gives the right answers |
| `output/` | Results; safe to delete, the commands recreate them |

---

## 10. Try it yourself in five minutes

Open a terminal in the project folder and run these one at a time.

**1. The calculation.** Then open `output/CASA-MAA-002.brief.json` and find
the flats and the rules.

```bash
python scripts/generate_plot_report.py CASA-MAA-002
```

**2. The design, without Rhino.** Open `output/CASA-MAA-002.plan.svg` in a
browser. This plan was made with no Rhino at all.

```bash
python scripts/generate_floorplan.py CASA-MAA-002
```

**3. The same design, drawn by Rhino.** Watch the Rhino window open and
close. Then open `output/CASA-MAA-002.plan.rhino_job.json` to read what
Rhino was told, and double-click `output/CASA-MAA-002.plan.3dm`.

```bash
python scripts/generate_floorplan.py CASA-MAA-002 --rhino --keep-job
```

**4. Change a rule and see the design follow.** In
`data/arch_rules/affordable_midrise.json`, find `hall_min_width_m` and change
its value from `1.0` to `1.2`. Run step 2 again and reopen the plan: the
halls are wider and the bedrooms shallower. Then change it back to `1.0`.

Step 4 is the clearest proof of how it works: the design is recalculated
from the rules every time.

---

## 11. What this design method can and cannot do

- **It knows three floor arrangements:** up to four flats around one
  stair landing, a single-loaded corridor and a double-loaded corridor, on a
  rectangular floor. Of the 20 test plots, 16 get a plan; 3 are reported as
  "not placed" with the reason, and 1 cannot hold any flat at all.
- **Rooms are plain rectangles in rows.** Correct and measured, but an
  architect would arrange them with more skill.
- **Many rule values are estimates** waiting for an architect to confirm.
  Each rule in the rule file says how firm it is.
- **The 3D model is a volume with windows,** not a designed façade.
- **The result is for an architect to verify,** not a permit drawing.
