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
| 01 INPUTS | Whole file. Check `schema_version == "1.0"`. |
| 02 ENVELOPE | `site.width_m`, `site.depth_m`, `site.front_setback_m`, `site.rear_setback_m`, `site.side_setback_m`, `site.buildable_width_m`, `site.buildable_depth_m`, `site.footprint_area_m2`, `site.footprint_source` |
| 03 CORE | `rules.core.stair_count`, `stair_type`, `elevator_required`, `core_width_m`, `core_depth_m` |
| 04 CIRCULATION | `rules.circulation.corridor_typology`, `corridor_min_clear_width_m`, `max_travel_distance_m`; `rules.entrances.primary_entrance_side`, `unit_access` |
| 05 UNIT ALLOCATION | `levels[].units[]` → `typology_id`, `count`, `target_net_area_m2`, `net_area_range_m2`; `unit_modules[]` |
| 06 UNIT PLACEMENT | `rules.unit_placement.frontage_preference`, `permissible_rotations_deg`, `unit_min_depth_m`, `unit_max_depth_m` |
| 07 ROOMS | `rules.room_rules.*` (bedroom/living/kitchen/bathroom minimums); `rules.wet_areas.*` |
| 08 OPENINGS | `rules.daylight_openings.rooms_requiring_facade_opening`, `min_window_to_floor_area_ratio`; `rules.walls.*` |
| 09 FLOORS | `levels[].level`, `level_role`, `repeats_typical_floor`; `building.typical_levels`, `typical_floor_repeat_count`, `top_floor_condition`, `floor_to_floor_m`, `above_ground_levels`, `has_underground` |
| 10 MODEL + DRAWINGS | (C3/D1/D2 — not part of the first milestone) |
| 11 QC | `total_units`, `levels[].units[]` (generated counts must equal these) |
| 12 EXPORT | Carry `brief_id`, `provenance.*` and `review.*` through to whatever is exported, so warnings stay visible. |

For the first milestone, build the level whose `level_role` is
`typical_floor` (level 1 in all three briefs).

## Things to know before drawing

- **`footprint_source`.** `setback` (plots 001, 002): the footprint is exactly
  the buildable rectangle. `ces` (plot 003): the footprint *area* is fixed
  (960 m²) but it is smaller than the buildable rectangle (26 × 40 m), and the
  brief does not prescribe its shape — the outline is a design choice that
  needs the architect's sign-off.
- **Areas.** `target_net_area_m2` is the unit's net area. A level's
  `gross_floor_area_m2` is the full footprint. Phase B converts gross to net
  with an efficiency ratio and fills the net area with whole units; what is
  left over is listed as "unallocated" in `program_summary.md`. The brief does
  not say what unallocated area becomes.
- **Height-dependent rules are already resolved.** `stair_count` and
  `elevator_required` in each brief are the values for that building's height.
- **Every brief is flagged `review.requires_architect_review = true`.** That
  is expected (the unit mix is an estimate), not an error.

## Open questions for this checkpoint

These are gaps found while preparing the pack. None has been resolved by
guessing; each needs an answer from the Daba.Dar team or the architect.

1. **Which plot first? — DECIDED 2026-11-10: CASA-MAA-002.** It has a
   14 × 24 m footprint equal to the buildable rectangle and four units per
   typical floor. Plot 001 (one 1BR per typical floor, 44% of net area
   unallocated) and plot 003 (13 units per floor around a `point_access` core
   with a 15 m travel limit and an undefined footprint shape) stay as the
   second and third test inputs once 002 works. See `program_summary.md`.
2. **Which edge is the street?** The brief gives setback distances and
   `primary_entrance_side = front`, but no coordinate convention. Phase A
   applies front/rear setbacks to `width_m` and side setbacks to `depth_m`
   (so on plot 002 the 4 m rear setback turns 18 m into 14 m). That axis
   assignment was reverse-engineered from one verified case; the designer
   needs it confirmed and written into the brief before orienting units.
3. **Rooms per unit type.** The brief gives minimum room sizes but not the
   room list for each typology (e.g. what a `studio`, `apartment_1BR`,
   `apartment_2BR` must contain). Group 07 needs this.
4. **Ground floor use.** Level 0 is labelled `commercial_plus_residential`
   but lists only residential units and no commercial area. Not needed for
   the typical floor, but needed for C3.
5. **Unallocated area.** Should it be absorbed by enlarging units within
   `net_area_range_m2`, left as common space, or does the unit program need
   revisiting? This is a decision about Phase B, not for Grasshopper.
6. **"R+N" naming.** The readable report labels plot 001 "R+4" where the
   program has 4 above-ground levels including ground, while the rule library
   describes R+4 as 5 levels including ground. The brief itself is unambiguous
   (`above_ground_levels` counts levels including ground), but the label
   convention should be settled because the stair and elevator rules are
   keyed on it.

## What comes back from Grasshopper

One JSON file per run, the **Geometry Result** — see `RETURN_CONTRACT.md` for
every field and `samples/CASA-MAA-002.result.sample.json` for the shape
(a hand-made illustration, not real output). Proposed schema 1.0, to be
confirmed with the designer. Check a file with
`python3 scripts/check_geometry_result.py <result.json> <plot_id>`.
