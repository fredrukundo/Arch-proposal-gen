# Phase C2 hand-off pack — Grasshopper typical floor

For the computational designer building the first Grasshopper definition
(master spec: `MVP/Architectural_Proposal_MVP_Updated.md` §5, §6, §8).

**Goal of C2 (spec §8):** one Design Brief in, one architect-reviewable
typical residential floor out — prescribed unit count, core, corridor, rooms,
doors and window opportunities, all traceable to brief fields. Local Rhino +
Grasshopper only; no Rhino.Compute yet.

## What is in this folder

| File | What it is |
|---|---|
| `briefs/CASA-MAA-00{1,2,3}.brief.json` | Sample Design Briefs (schema 1.0) for the three plots whose zoning result is verified against real Casablanca data. These are the definition's test inputs. |
| `program_summary.md` | Per-floor table of units and unallocated area for each brief. Generated — do not edit. |
| `RETURN_CONTRACT.md` | The file the definition must send back: every field, its unit, and the check it serves. |
| `samples/CASA-MAA-002.result.sample.json` | Hand-made illustration of that return file. Not Grasshopper output, not a design. |
| `QC_CHECKS.md` | The checks your returned file is run through, and how fail vs. warning is decided. |
| `README.md` | This guide. |

Regenerate everything with `python3 scripts/build_handoff_pack.py`. The briefs
are copies of `output/<plot_id>.brief.json`; never edit them by hand — if a
value is wrong, it is fixed in the Python engine or the rule library and
regenerated.

## The contract in three rules

1. **Read, never recompute.** Footprint, setbacks, floor count, floor height
   and unit counts come from the brief. The definition must not recalculate
   zoning or change the unit mix because a layout is easier (spec §5).
2. **No hard-coded project geometry.** The same definition must run on all
   three briefs (spec §8 steps 2–4).
3. **If it does not fit, say so.** If the prescribed units cannot be placed
   under the rules, return a warning — do not silently drop or add units.

## Brief field → Grasshopper group

Groups are the 12 from spec §6. Every rule under `rules.*` is an object
`{value, status, source, unit, notes}` — read `value`; `status` tells you how
firm it is (`verified` regulation, `configured` Daba.Dar default, `estimated`
working assumption).

| GH group | Brief fields it reads |
|---|---|
| 01 INPUTS | Whole file. Check `schema_version == "1.5"`. |
| 02 ENVELOPE | `site.street_frontage_m`, `site.front_to_back_m`, `site.front_setback_m`, `site.rear_setback_m`, `site.side_setback_m`, `site.buildable_street_frontage_m`, `site.buildable_front_to_back_m`, `site.footprint_area_m2`, `site.footprint_source` (ignore the older `width_m`/`depth_m` names — see "Orientation" below) |
| 03 CORE | `rules.core.stair_count`, `stair_type`, `elevator_required`, `core_width_m`, `core_depth_m` (already the right size for this building — stair-only when there is no lift; ignore `core_*_no_elevator_m`) |
| 04 CIRCULATION | `rules.circulation.corridor_typology`, `corridor_min_clear_width_m`, `max_travel_distance_m`; `rules.entrances.primary_entrance_side`, `unit_access` |
| 05 UNIT ALLOCATION | `levels[].units[]` → `typology_id`, `count`, `target_net_area_m2`, `net_area_range_m2`; `unit_modules[]` |
| 06 UNIT PLACEMENT | `rules.unit_placement.frontage_preference`, `permissible_rotations_deg`, `unit_min_depth_m`, `unit_max_depth_m` |
| 07 ROOMS | `unit_modules[].room_program.rooms[]` (which rooms each unit type contains: `room_type`, `count`, and for the kitchen `enclosed`); `rules.room_rules.*` (bedroom/living/kitchen/bathroom minimums); `rules.wet_areas.*` |
| 08 OPENINGS | `rules.daylight_openings.rooms_requiring_facade_opening`, `min_window_to_floor_area_ratio`; `rules.walls.*` |
| 09 FLOORS | `levels[].level`, `level_role`, `use`, `commercial_gross_area_m2`, `repeats_typical_floor`; `building.typical_levels`, `typical_floor_repeat_count`, `top_floor_condition`, `floor_to_floor_m`, `above_ground_levels`, `has_underground` |
| 10 MODEL + DRAWINGS | (C3/D1/D2 — not part of the first milestone) |
| 11 QC | `total_units`, `levels[].units[]` (generated counts must equal these) |
| 12 EXPORT | Carry `brief_id`, `provenance.*` and `review.*` through to whatever is exported, so warnings stay visible. |

For the first milestone, build the level whose `level_role` is
`typical_floor` (level 1 in all three briefs).

## Things to know before drawing

- **Orientation.** The street runs along `site.street_frontage_m`; the plot
  goes back from the street by `site.front_to_back_m`. The front and rear
  setbacks are taken off the front-to-back dimension, the side setbacks off
  the frontage. Plot 002: 24 m of street frontage, 18 m front to back, 4 m
  rear setback → a building 24 m along the street × 14 m deep. (The older
  `width_m`/`depth_m` fields hold the same numbers under misleading names:
  `width_m` is the front-to-back dimension.) The stated plot area can differ
  slightly from frontage × depth because real plots are not perfect
  rectangles; draw the nominal rectangle.
- **`footprint_source`.** `setback` (plots 001, 002): the footprint is exactly
  the buildable rectangle. `ces` (plot 003): the footprint *area* is fixed
  (960 m²) but it is smaller than the buildable rectangle (40 × 26 m), and the
  brief does not prescribe its shape — the outline is a design choice that
  needs the architect's sign-off.
- **Areas.** `target_net_area_m2` is the unit's net area to draw — already
  enlarged within the typology's range where the floor had spare net area, so
  it can differ between levels and plots. A level's `gross_floor_area_m2` is
  the full footprint. Net = gross × efficiency × (1 − circulation allowance);
  the difference between gross and the units is for the core, landings,
  corridors and walls.
- **Core.** Without a lift (all three sample plots) the core is a stair only:
  2.5 × 5.0 m clear, walls excluded — two 1.20 m flights with a 10 cm gap and
  1.25 m landings (Decree 2-14-499 §3.7.1.2); the flight length is an
  assumption the architect still has to confirm (`status: estimated`).
- **Ground floor.** Floors under 300 m² (plot 001) have a residential ground
  floor with the same mix as a typical floor. On larger plots (002, 003) the
  whole ground floor is commercial: `use = "commercial"`, no units, and
  `commercial_gross_area_m2` = the full floor. That figure is gross — the
  stair core and the entrance to the flats above must still be placed
  inside it.
- **Levels and "R+N".** `above_ground_levels` counts levels including the
  ground floor; R+N means N+1 levels (plot 002: 3 levels = R+2).
- **Height-dependent rules are already resolved.** `stair_count` and
  `elevator_required` in each brief are the values for that building's height.
- **Every brief is flagged `review.requires_architect_review = true`.** That
  is expected (the unit mix is an estimate), not an error.

## Open questions for this checkpoint

These are gaps found while preparing the pack. None has been resolved by
guessing; each needs an answer from the Daba.Dar team or the architect.

**Decided on 2026-11-10 (now reflected in the briefs):**

- First test plot: **CASA-MAA-002** (24 × 14 m building, commercial ground
  floor, four units on each of the two floors above). Plots 001 and 003 follow once 002 works.
- Street edge: stated explicitly in the brief (see "Orientation" above).
- "R+N": R+N = N+1 levels; report labels corrected.
- Unallocated area: Phase B now adds units that fit and enlarges units
  within their range; as a last resort it fits one more unit by making
  units smaller within their range.
- Small plots (floor under 300 m²): no commercial ground floor.
- Core without a lift: 2.5 × 5.0 m, estimated.

**Still open:**

1. **Rooms per unit type — mostly settled (2026-11-11).** Each unit type
   in the brief now lists its rooms (`unit_modules[].room_program`, all
   `estimated`; see `docs/room_lists/README.md`). Still open: for
   `apartment_1BR`, whether the kitchen is an open counter or a separate
   room (`enclosed: null`) and whether its two wet rooms are two bathrooms
   or a bathroom plus a toilet. The main room, the toilet and an open
   kitchen counter have no minimum size.
2. **Inside the commercial ground floor.** How much of it the residential
   entrance and stair take is not defined. Not needed for the typical
   floor, but needed for C3.
3. **Plot 001 is all studios.** Two studios of 41.62 m² per floor (slightly
   under the 42 m² standard, within the 35–48 m² range), because two
   standard-size units do not fit its 83 m² net area. Daba.Dar accepted
   all-studio floors on small plots on 2026-11-10.
4. **Stair flight length** (part of the 5.0 m core depth) and the other
   `estimated` rules await the architect's confirmation.
5. **Footprint shape on CES-governed plots** (plot 003) is a design choice.

## What comes back from Grasshopper

One JSON file per run, the **Geometry Result** — see `RETURN_CONTRACT.md` for
every field and `samples/CASA-MAA-002.result.sample.json` for the shape
(an illustration rebuilt from the brief, not real output). Proposed schema 1.0, to be
confirmed with the designer. Check a file with
`python3 scripts/check_geometry_result.py <result.json> <plot_id>` (structure
only), then run the design checks with
`python3 scripts/run_floorplan_qc.py <result.json> <plot_id>` — see
`QC_CHECKS.md`.
