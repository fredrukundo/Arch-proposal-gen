# Return contract — what Grasshopper sends back (Geometry Result, schema 1.1)

Schema 1.1 (2026-11-23) adds, all optional: per unit `has_entrance_door`
and `ventilation_shafts[]`; per room `opens_onto` and
`depth_from_window_m`. `has_facade_opening` now means a window on a FACADE
only (a light-well window is reported as `opens_onto: "light_well"`).

After generating a floor from a Design Brief, the definition writes **one JSON
file**. Python loads it, checks it is well-formed for that brief, and (next
bucket) runs the floor-plan QC from the master spec §10 Layer 2 on it.

- Schema and loader: `dar_ai/geometry_result.py`
- Example: `samples/CASA-MAA-002.result.sample.json` — **an illustration
  of the format (rebuilt from the brief by `scripts/build_handoff_pack.py`),
  not Grasshopper output and not a design.** Its
  `_sample_notes` say which values are copied from the brief and which are
  placeholders.
- Check a file you produced:
  `python3 scripts/check_geometry_result.py <result.json> <plot_id>`

## Four rules

1. **Report measurements, not verdicts.** Say what was drawn (a corridor's
   narrowest width, a unit's travel distance). Python decides pass/fail
   against the brief.
2. **Never drop a unit silently.** If a prescribed unit cannot be placed,
   list it under `unplaced_units` with a reason.
3. **Units are metres and m², as numbers** (`1.4`, not `"1,40 m"`).
4. **Unknown fields are rejected** so typos fail loudly. To add a comment,
   use a key starting with `_` (e.g. `"_note": "..."`).

## Fields

`req` = required. Every level the definition generated is one entry in
`levels`; for the first milestone that is just the typical floor.

### Header

| Field | Req | Meaning |
|---|---|---|
| `schema_version` | yes | `"1.1"` |
| `brief_id` | yes | Copied from the brief. Must match the brief the result is checked against. |
| `brief_schema_version` | yes | The brief's `schema_version` that was read. |
| `generator.name`, `generator.version` | yes | The definition's file name and your own version label. |
| `generated_at` | yes | Timestamp, as text. |
| `is_illustrative_sample` | no | `true` only for hand-made examples. Real output omits it. |
| `levels[]` | yes | At least one level. |

### Per level

| Field | Req | Unit | Meaning | QC check it serves (spec §10 Layer 2) |
|---|---|---|---|---|
| `level`, `level_role` | yes | – | Must exist in the brief with the same role. | Result belongs to the brief |
| `footprint.width_m`, `depth_m`, `area_m2` | yes | m, m² | The floor plate as drawn: `width_m` along the street, `depth_m` front to back. | Geometry stays inside the Phase A envelope |
| `core.stair_count` | yes | count | Stairs drawn. | Matches `rules.core.stair_count` |
| `core.elevator_present` | yes | bool | Whether a lift was drawn. | Matches `rules.core.elevator_required` |
| `core.width_m`, `depth_m` | yes | m | Overall core as drawn. | Core size |
| `core.components_fit_inside_core` | yes | bool | Stairs, lift and shafts all inside the core outline. | "Stairs/elevator/shafts fit inside the core" |
| `circulation.corridor_typology` | yes | – | Typology actually used. | Matches `rules.circulation.corridor_typology` |
| `circulation.min_clear_width_m` | yes | m | Narrowest clear width anywhere on common circulation. | "Corridors meet configured minimum width" |
| `units[]` | yes | – | One entry per unit drawn (may be empty). | "Generated unit count and types match the allocation" |
| `overlaps[]` → `a`, `b`, `area_m2` | no | m² | Any overlapping pair (unit IDs, `core`, `circulation`). | "No major room/unit overlaps" |
| `unplaced_units[]` → `typology_id`, `count`, `reason` | no | – | Prescribed units that could not be placed. | Units never dropped silently |
| `warnings[]` | no | text | Anything else a reviewer should see. | Human review |

### Per unit (`levels[].units[]`)

| Field | Req | Unit | Meaning | QC check it serves |
|---|---|---|---|---|
| `unit_id` | yes | – | Unique within the level, e.g. `L1-U01`. | Traceability |
| `typology_id` | yes | – | A `typology_id` from the brief. | Unit types match |
| `net_area_m2` | yes | m² | Net internal area as drawn. | Within the brief's `net_area_range_m2` |
| `connected_to_circulation` | yes | bool | Entry door opens onto corridor/landing. | "All units connect to circulation" |
| `travel_distance_to_stair_m` | yes | m | Unit entry door to nearest stair door, along the travel path. | `rules.circulation.max_travel_distance_m` |
| `depth_from_facade_m` | yes | m | Deepest point of the unit from its daylit façade. | `rules.unit_placement.unit_min/max_depth_m` |
| `rooms[]` | yes | – | One entry per room (may be empty until group 07 exists). | "Required rooms exist" |
| `has_entrance_door` | no (1.1) | bool | The unit has an entrance door from the corridor/landing. | `unit.entrance_door` |
| `ventilation_shafts[]` → `width_m`, `depth_m` | no (1.1) | m | Ventilation shafts inside the unit. | `daylight_openings.ventilation_shaft_min_*` |

### Per room (`units[].rooms[]`)

| Field | Req | Unit | Meaning | QC check it serves |
|---|---|---|---|---|
| `room_type` | yes | – | `bedroom`, `living`, `kitchen`, `bathroom` (names used by the brief's rules); other names allowed. | Required rooms exist |
| `area_m2` | yes | m² | Clear area, excluding walls. | `rules.room_rules.*_min_area_m2` |
| `min_width_m` | yes | m | Smallest clear dimension. | `rules.room_rules.*_min_width_m` |
| `has_facade_opening` | yes | bool | Room has a window on a facade (not a light well). | `rules.daylight_openings.rooms_requiring_facade_opening` |
| `window_area_m2` | yes | m² | Area of its window (facade or light well); `0` when there is none. | `min_window_to_floor_area_ratio`, `kitchen_min_window_area_m2` |
| `opens_onto` | no (1.1) | – | `facade`, `light_well`, `shaft` or `none`: how the room gets light/air. | `wet_rooms_require_ventilation` |
| `depth_from_window_m` | no (1.1) | m | For a room with a facade window: its depth from that wall. | `room_rules.habitable_room_max_depth_ratio` |

### Optional outlines

`footprint`, `core`, each unit and each room may carry
`"outline": [[x, y], ...]` — a closed polygon in metres, at least 3 points,
last point not repeated. Outlines are **optional in schema 1.0**; they will
let Python re-measure areas and overlaps independently later. Use x along
the street and y from front to back (matching the brief's
`street_frontage_m` / `front_to_back_m`); the origin corner is not fixed yet.

## Not covered yet (known gaps)

- **Doors inside units and wet-area stacking** (spec §10). Schema 1.1 has
  the unit's entrance door only; internal doors, reachability and where WC
  doors open are enforced by the Python generator and its tests.
- **3D, section and elevation outputs** (C3/D1/D2) are out of scope.

## Questions for the designer

1. Can the definition produce every required field above? Which are hard?
2. Is anything missing that you would need to report?
3. Is exporting outlines as point lists practical for the first floor, or
   should they wait?
