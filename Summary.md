# Dar.AI — Phase A, B & C1 Summary: What We Built and Why

## In one sentence

We built and validated the two pieces of Dar.AI that answer "given this
plot and this zoning, what's the biggest building you're legally allowed
to build, and how would that turn into actual apartments?" — using real
Moroccan zoning and unit-mix data, cross-checked against real buildings,
not assumptions.

## What we achieved

1. **Digitized real zoning data for 9 Moroccan cities** from your source
   spreadsheet into clean, usable CSVs (COS/CES/height/setbacks per
   neighbourhood).
2. **Built the calculation engine** (`compute_buildable_envelope`) that
   turns a plot + its zoning rules into: how much ground you can cover,
   how much total floor area you're allowed, and how many floors that
   works out to.
3. **Found and fixed a real modeling gap**: our first version matched
   2 of 3 real Casablanca test plots. The third (a small, narrow plot)
   was wrong — R+3 predicted, R+4 actually correct. By comparing against
   a second, independently-built implementation, we found the missing
   rule (setback erosion competing with the ground-coverage rule, plus
   deriving floor height from the zone's own numbers instead of a fixed
   assumption) and fixed it. **All three real test plots now match
   exactly.**
4. **Built a boss-readable output**: a script that takes one plot ID and
   produces a clean JSON report with a plain-English explanation of
   *why* the numbers came out the way they did — not a technical data
   dump.
5. **Documented what we don't know yet**, on purpose: one real project
   (Dar Sala) was built taller than our model says is legally possible.
   We don't have a confirmed explanation for that gap. Rather than
   guessing, it's flagged clearly in the code so nobody mistakes an
   open question for a solved one. (One lead worth knowing about: the
   zoning data itself labels this neighbourhood a "Densifying TOD
   [transit-oriented development] near Salé-Ville station" — TOD zones
   commonly carry real density bonuses. Unconfirmed so far; following up
   for source documentation.)
6. **Built the unit-mix convention table** for all 9 Moroccan cities
   (`data/unit_mix/morocco/*.json`) — the data Step 3 needs to turn
   "how much can be built" into "how many studios, 1BRs, etc." One city
   (Salé) is real data extracted from the Dar Sala project itself, with
   every internal inconsistency in the source document (conflicting
   unit sizes, a contradiction about the ground floor's use) flagged
   rather than quietly resolved. The other 8 are an explicit Daba.Dar
   company estimate for an affordable-housing product line — clearly
   labeled as an estimate throughout, not dressed up as real data.
7. **Built the massing & unit-mix engine** (Step 3): takes what Step 2
   produces and a city's unit-mix table, and works out an actual program
   of units per floor. Validated **exactly** against the real Dar Sala
   numbers — every real floor's unit count (1 apartment + 1 bigger
   apartment + 2 studios per typical floor, 1 penthouse on top) comes out
   of the engine precisely, using a formula choice (net area = gross ×
   efficiency ratio) that was tested against the real numbers rather
   than assumed from an ambiguous spec description.
8. **Wired both steps together**: one command now produces a full
   report — legally buildable envelope AND a proposed unit program — for
   any plot, in one JSON file.
9. **Started the Design Engine (Phase C1, October 2026)**, following the
   updated MVP document (`MVP/Architectural_Proposal_MVP_Updated.md`).
   The same command now also writes two machine-readable files per plot:
   - a **Development Program** (`output/<plot_id>.program.json`) — the
     Phase A/B result packaged as the official "what is to be built",
     with every warning attached (e.g. the Dar Sala discrepancy can't be
     dropped by accident);
   - an **Architectural Design Brief** (`output/<plot_id>.brief.json`) —
     that program plus the design rules Grasshopper will need (stairs,
     corridors, room sizes, windows, accessibility, walls). The brief is
     automatically checked against the program, so it can never quietly
     change the floor count or the number of apartments.

   **All 28 design rules are now filled in**
   (`data/arch_rules/affordable_midrise.json`), each one labelled with
   where it came from:
   - **3 come from Moroccan regulation**: how many stairs a building
     needs for its height and the maximum walking distance to a stair
     (fire-safety decree 2-14-499), and accessible common areas
     (accessibility decree 2-11-246 / Law 10-03).
   - **17 are Daba.Dar design recommendations**: for example corridor
     width, minimum room sizes (bedroom 9 m², living room 12 m²), 10% of
     units accessible, and — the architect's default since November 6,
     2026 — **a lift only for buildings of R+4 and above** (ground + 4
     floors or more). These are company choices, not legal minimums.
   - **8 are labelled working assumptions**: for example the size of the
     stair/lift core, unit depths and wall thicknesses. They should be
     confirmed by the architects over time.
   - **Update, November 23, 2026:** the library now has 52 rules. Room
     sizes, windows, ventilation and WC doors come from Casablanca's
     municipal building regulation (*Arrêté Municipal Permanent*): living
     room 14 m², kitchen 6 m² with a window on the facade, bathrooms and
     WCs with a window or a ventilation shaft. The architect should confirm
     that this text is still in force.

   Briefs are still flagged for architect review because the apartment
   mix itself is an estimate, which is the right caution for now.

10. **Found a weak spot in the Salé unit-mix data** (November 2026):
    Salé's unit sizes and mix come straight from the Dar Sala building,
    which works perfectly for Dar Sala but gives very few apartments on
    smaller Salé plots. For example, a 198 m² floor gets only one studio,
    and the top floor gets none because the penthouse is too big to fit.
    This needs a decision on how Salé's mix should work for other plot
    sizes. Nothing has been changed yet.

11. **Confirmed what the tool is for** (November 10, 2026): Dar.AI's
    report supports Daba.Dar's own go/no-go decision on a property, before
    paying an architect for a manual study. The financial study is built
    by another team; "renovating" an old building means demolishing and
    rebuilding; and a computational designer builds the Grasshopper
    drawing engine while this repository prepares everything around it.

12. **Prepared the hand-off to the Grasshopper designer**
    (`handoff/c2_grasshopper/`): ready-made Design Briefs for the three
    verified Casablanca plots, a one-page guide showing which part of the
    brief each part of the drawing engine reads, and a per-floor table of
    apartments and leftover area. The 423 m² plot (CASA-MAA-002, four
    apartments per typical floor) was chosen as the first test.

13. **Defined what the drawing engine must send back** (proposed, awaiting
    the designer's confirmation): one file listing what was actually
    drawn — the floor outline, the stair/lift core, the corridor width,
    every apartment and room with its size, and any apartment that could
    not be placed. The software already rejects a file that is incomplete,
    misspelt or belongs to a different plot. It does not yet judge whether
    the floor plan is good; that is the next step.

14. **Questions found while preparing the hand-off, still to be answered**
    (nothing was changed or guessed):
    - Which side of the plot faces the street.
    - Which rooms each apartment type must contain.
    - What happens to floor area the apartment mix leaves unused (on the
      smallest test plot, nearly half of each typical floor).
    - What "R+4" means: the report uses it for a building with 4 levels
      including the ground floor, while the lift and stair rules treat
      R+4 as 5 levels. This decides whether a building needs a lift.
    - The ground floor is labelled as including shops, but no shop area
      is defined.
    - On large plots the allowed floor area is fixed but its shape is not.

15. **Tightened the apartment program after a review of the smallest test
    plot** (November 10, 2026). Your review found that the numbers for
    CASA-MAA-001 did not add up. Following your decisions:
    - **Floor labels corrected.** "R+4" means ground floor plus 4 floors
      (5 levels). The smallest plot has 4 levels, so it now reads R+3;
      the other two read R+2. No floor count changed.
    - **Sellable area is more cautious.** Both the efficiency ratio and
      the circulation allowance are now deducted, leaving realistic room
      for stairs, landings and walls.
    - **Leftover area is used.** The software adds any apartment that
      still fits, then enlarges apartments within their allowed size. As
      a last resort only, when area would still be wasted, it fits one
      more apartment by making apartments smaller within their allowed
      size (never below the minimum).
    - **Small plots have no shops.** Where the floor is under 300 m², the
      ground floor is apartments only.
    - **Street side stated.** The design brief now says which dimension
      runs along the street and which runs front to back.
    - **Stair core without a lift: 2.5 × 5.0 m.** The width and landings
      come from the Moroccan fire-safety decree; the flight length is an
      assumption for the architect to confirm.
    - **New automatic check.** A brief is flagged if apartments plus the
      stair core do not fit on a floor.

    - **Larger plots have a commercial ground floor.** Where the floor
      is 300 m² or more, the whole ground floor is commercial, has no
      apartments, and is listed as its own area so the financial team
      can price it.

    Results: plot 001 has 8 apartments (was 5) — two studios of about
    42 m² per floor; plot 002 has 8 (was 13) above a 336 m² commercial
    ground floor; plot 003 has 24 (was 42) above a 960 m² one.
    Dar Sala's validated numbers are unchanged. An all-studio small building was
    accepted. Still open: how much of the
    commercial floor the building entrance and stairs take; and the zone's "R+10" height cap may need
    re-reading as 11 levels.

16. **Built the floor-plan checks** (November 10, 2026). When the drawing
    engine sends back a floor plan, the software now checks it against
    the design brief: the right number and type of apartments, the plan
    inside the allowed footprint, enough stairs, corridor width, walking
    distance to the stair, room sizes, windows, no overlaps. Breaking a
    regulation or a Daba.Dar rule is a failure; breaking a working
    assumption is a warning. Both send the plan to an architect. Every
    report also lists what it could not check (doors, plumbing stacking,
    whether each apartment has the right rooms). No real drawing exists
    yet, so the checks have only been tried on made-up test files.

## How we got there

The approach throughout: **never trust a formula until it's checked
against a real, known-correct example.** Every rule in this engine
(ground-coverage limits, floor-area limits, height limits, which one
wins when they conflict) was verified against actual Casablanca
buildings before being accepted — not derived from theory alone. When
something didn't match, we treated the mismatch as a signal to
investigate, not something to quietly force into agreement.

## Files, in short

| File | What it does |
|---|---|
| `dar_ai/schemas.py` | Defines the data shapes: a zoning rule set, a rectangular plot, and the calculation result (Step 2). |
| `dar_ai/envelope.py` | How much can be built on a given plot under given zoning. Step 2's core logic. |
| `dar_ai/config_loader.py` | Reads a city's zoning CSV and pulls out the rules for one specific neighbourhood. |
| `dar_ai/massing_schemas.py` | Defines the data shapes for the unit-mix convention table and the resulting unit program (Step 3). |
| `dar_ai/unit_mix_loader.py` | Reads a city's unit-mix convention file. |
| `dar_ai/massing.py` | Turns "how much can be built" into "how many units of what kind, per floor." Step 3's core logic. |
| `dar_ai/__init__.py` | Makes all of the above usable as one importable package. |
| `data/zones/morocco/*.csv` | The real, digitized zoning rules — one file per city, one row per neighbourhood. |
| `data/plots/morocco/*/*.csv` | Test plots (some real, some illustrative) used to validate the engine works correctly. |
| `data/unit_mix/morocco/*.json` | The unit-mix convention per city — one real (Salé, from Dar Sala), eight company estimates. |
| `tests/test_envelope.py` | Automated checks confirming Step 2's numbers match real, known-correct examples. |
| `tests/test_massing.py` | Automated checks confirming Step 3's numbers match the real Dar Sala unit counts. |
| `scripts/generate_plot_report.py` | Takes one plot ID, runs both steps, and writes a readable report to `output/`. |
| `dar_ai/development_program.py` | Packages the Phase A/B result as the Development Program (nothing recalculated). |
| `dar_ai/design_brief_schemas.py`, `dar_ai/design_brief.py` | Defines and builds the Design Brief, and checks it against the program (Phase C1). |
| `data/arch_rules/affordable_midrise.json` | The design rule library for affordable mid-rise housing — all 28 values filled, each with its source (lift only for R+4 and above). |
| `tests/test_design_brief.py` | Automated checks that the Design Brief always matches the Development Program. |
| `output/*.json` | Generated reports — the actual output you'd show someone, not source code. |
| `handoff/c2_grasshopper/` | Everything the Grasshopper designer needs: sample briefs, the field guide, the per-floor summary, and the description and example of the file to send back. |
| `scripts/build_handoff_pack.py` | Rebuilds the hand-off folder's briefs and summary table. |
| `dar_ai/geometry_result.py` | Defines the file the drawing engine sends back and rejects malformed ones. |
| `scripts/check_geometry_result.py` | One command for the designer to check a file they produced. |
| `tests/test_geometry_result.py` | Automated checks that good return files load and malformed ones are rejected. |
| `dar_ai/floorplan_qc.py` | Checks a returned floor plan against the design brief and lists failures and warnings. |
| `scripts/run_floorplan_qc.py` | One command to run those checks on a returned file and save the report. |
| `tests/test_floorplan_qc.py` | Automated checks that each kind of broken floor plan is caught with the right severity. |
| `dar_ai/levels_details.py` | Arranges the unit program into the "Levels Details" table shown on page 3 of the Dar Sala deck. It only rearranges numbers; it calculates nothing new. |
| `output/<plot>.levels_details.html` | That table for one plot, ready to open in a browser or print. |
| `scripts/build_dar_sala_reference_table.py` | Builds the table for the real Dar Sala building size and lists every cell that differs from the architect's table. |
| `tests/test_levels_details.py` | Automated checks that the table matches the page-3 layout and the program's numbers. |
| `dar_ai/floorplan_generator.py` | Places the stair, the landing and one measured block per apartment on a floor, by fixed rules from the design brief. It never changes the apartment program; if it cannot place it, it says so. |
| `dar_ai/corridor_layout.py` | For bigger or shallower floors: lays flats out along a corridor (one row, or two rows facing each other), with a second stair only when needed for the 15 m rule. |
| `dar_ai/extra_unit_options.py`, `dar_ai/plan_adjustment.py` | After a plan is drawn, checks whether a leftover area can hold one more flat; if so, the flat is added to the plan and to the building's numbers, with the calculation's own count shown beside it. Other leftovers are labelled storage, technical, shaft or enclosed. |
| `dar_ai/room_layout.py` | Divides each apartment block into its rooms (living room, bedrooms, hall, kitchen, bathroom, WC) with internal walls, doors and windows, following the room lists and Casablanca's building regulation: every kitchen, living room and bedroom on the facade with a window, every bathroom and WC with a window or a ventilation shaft. A floor where some flat cannot get its rooms, a door, light and air is not drawn; the sheet says why. |
| `dar_ai/floorplan_drawing.py`, `rhino/draw_plan.py` | Draw that plan: once as a picture made by the program itself, once by Rhino (PDF, DXF and Rhino file). |
| `scripts/generate_floorplan.py` | One command: generate the floor plan of a plot, check it, and draw it. |
| `output/<plot>.plan.svg` / `.plan.pdf` | The generated floor plan of a plot. |
| `tests/test_floorplan_generator.py` | Automated checks that the generated plan has the right apartments and sizes, nothing overlaps, and impossible cases are reported instead of drawn. |
| `dar_ai/proposal_sheet.py`, `scripts/generate_proposal_sheet.py` | Put everything on one page in the Daba.Dar look, like page 3 of the Dar Sala deck: floor plan, Levels Details table, site plan, section, key figures and a status box saying what is estimated or missing. |
| `output/<plot>.proposal.pdf` | That page for one plot — the file to show. |
| `dar_ai/building_model.py`, `rhino/build_model.py`, `scripts/generate_building_model.py` | Stack the floors into a simple 3D model of the building, with windows where the floor plan puts them, and draw it as an isometric view. Rhino builds the 3D file. It shows the building's volume, not a designed facade. |
| `output/<plot>.model.svg` / `.model.3dm` | The isometric drawing, and the 3D model to open and rotate in Rhino. |
| `output/<plot>.elevations.svg` | The street face and the rear face of the building as flat line drawings, with the windows where the floor plan puts them. |
| `docs/room_lists/` | The reading of the architect's Dar Sala floor plan: which rooms each apartment type contains, with images, and the decisions taken. |
| `scripts/rhino_smoke_test.py` | One command that opens Rhino, has it draw and export a test outline (or run a small Grasshopper file), and closes it. Proves the program can drive Rhino without anyone clicking. |
| `rhino/` | The small scripts that run inside Rhino for that test. |
| `output/rhino_test/` | The files Rhino produced in the test (drawing, PDF, DXF, Grasshopper file) and the test reports. |

## What's next

Phase A (envelope) and Phase B (unit program) are done and validated, and
Phase C1 (the Design Brief) is built. Next, in order:

1. **Confirm the 8 working assumptions** in
   `data/arch_rules/affordable_midrise.json` with the architects over time.
2. **Phase C2 — first Grasshopper floor plan**: a computational designer
   builds one Grasshopper definition, in Rhino on their own computer,
   that reads a Design Brief and draws one typical apartment floor.
   This can't be done in this code repository — it needs Rhino and
   Grasshopper's visual editor. Rhino.Compute (running it on a server)
   comes later, once the definition works. The hand-off folder for the
   designer is ready; they need to confirm the proposed return file.
3. **Floor-plan checks**: software that reads what the drawing engine
   sends back and flags a plan that drops apartments, has a corridor
   that is too narrow, or breaks another design rule.
4. Then: ground/top floor variants, the 3D building, drawings (section,
   elevation, isometric), design QC, the web application, and finally the
   AI explanation layer — see `MVP/Architectural_Proposal_MVP_Updated.md` §12.
