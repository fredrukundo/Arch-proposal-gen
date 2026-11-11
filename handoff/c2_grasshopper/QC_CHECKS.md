# What your output is checked against (QC Layer 2)

Once the definition returns a Geometry Result (`RETURN_CONTRACT.md`), Python
compares it with the Design Brief. Run it yourself:

```
python3 scripts/run_floorplan_qc.py <result.json> <plot_id>
```

It prints every finding with the measured value, the required value and the
rule it came from, and writes `output/<plot_id>.qc.json`.

## How severity is decided

Nothing is hard-coded per check — a finding takes the firmness of what it
was checked against:

| Severity | When |
|---|---|
| **fail** | The plan contradicts the program or envelope, or breaks a rule whose `status` in the brief is `verified` or `configured`. |
| **warning** | The plan breaks a rule whose `status` is `estimated`, or deviates from the brief without breaking a rule (e.g. an extra stair). |

Both send the plan to architect review. A fail also means the plan must not
be presented as matching the program. If a rule is later confirmed
(`estimated` → `configured`), its warnings become fails automatically.

The only tolerance is measurement rounding: 0.01 m and 0.01 m². There is no
design tolerance.

## The checks

| Check id | What must hold | Compared with | Severity |
|---|---|---|---|
| `program.unit_count` | Units drawn per typology equal the program | `levels[].units[]` | fail |
| `program.unplaced_units` | Nothing reported as unplaced | – | fail |
| `program.unknown_typology` | Every unit's typology exists in the brief | `unit_modules[]` | fail |
| `envelope.frontage` / `.depth` / `.area` | Floor plate within the buildable frontage, depth and footprint area | `site.buildable_street_frontage_m`, `buildable_front_to_back_m`, `footprint_area_m2` | fail |
| `core.stair_count` | At least the required stairs (more = warning) | `rules.core.stair_count` | by rule status |
| `core.elevator` | Elevator present when required (present but not required = warning) | `rules.core.elevator_required` | by rule status |
| `core.components_fit` | Stairs/elevator/shafts inside the core | – | fail |
| `core.size` | Core not smaller than the brief's, in either orientation | `rules.core.core_width_m`, `core_depth_m` | by rule status |
| `circulation.typology` | Corridor typology as prescribed | `rules.circulation.corridor_typology` | by rule status |
| `circulation.min_width` | Narrowest clear width ≥ minimum | `corridor_min_clear_width_m` | by rule status |
| `unit.connected` | Every unit opens onto circulation | – | fail |
| `unit.travel_distance` | Door-to-stair distance ≤ maximum | `max_travel_distance_m` | by rule status |
| `unit.depth_min` / `unit.depth_max` | Unit depth from façade within limits | `unit_min_depth_m`, `unit_max_depth_m` | by rule status |
| `unit.area_range` | Unit area inside its typology's range | `unit_modules[].net_area_range_m2` | warning while the unit-mix data is `estimated`, else fail |
| `unit.required_rooms` | The unit contains every room its type's room list requires (a separate kitchen is reported as `kitchen`, an open one as `kitchen_open`) | `unit_modules[].room_program` | by the room list's status |
| `room.min_area` / `room.min_width` | Bedroom, living, kitchen, bathroom, WC (`toilet`), studio `main_room` and `hall` minimums | `rules.room_rules.*` | by rule status |
| `room.facade_opening` | Rooms that need one have a façade opening | `rooms_requiring_facade_opening` | by rule status |
| `room.window_ratio` | Window area ÷ room area ≥ ratio | `min_window_to_floor_area_ratio` | by rule status |
| `overlap` | No overlap above rounding | – | fail |
| `area_budget` | Units + core fit on the drawn floor plate | – | fail |

With today's rule library: travel distance and stair count are `verified`;
corridor, room minimums and façade openings are `configured`; core size,
unit depths and window ratio are `estimated`.

## Not checked yet

- Doors and wet-area adjacency/stacking (no fields in the return contract).
- Doors inside units, and whether every room can be reached.
- Your measurements are taken as reported; outlines are not re-measured.
- Levels you did not return.

Every report lists these under `not_checked`, so a pass never implies more
than was actually verified.
