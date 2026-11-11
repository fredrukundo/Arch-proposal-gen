"""
Dar.AI — Architectural Proposal Agent
Floor-plan generator, step 1 (Bucket 10): a typical residential floor as
MEASURED BLOCKS -- stair core, landing and one rectangle per unit -- generated
from a Design Brief by fixed rules. No rooms, doors or windows yet.

Deterministic and rule-based: the same brief always gives the same plan. No
AI model draws anything. The output is a Geometry Result (the return contract
in dar_ai/geometry_result.py), so it goes through the same structural loader
and QC Layer 2 (dar_ai/floorplan_qc.py) as any other generator's output.

The generator NEVER changes the program: unit count, unit types, each unit's
net area and the floor plate come from the brief. If the template below
cannot place the program, the units are reported as `unplaced_units` (which
QC fails) -- nothing is drawn to make it look as if it worked.

LAYOUT DECISIONS (Dar.AI design assumptions, 2026-11-11). The user delegated
these ("as an expert architect designer in Morocco, make the right
decision"); they are sound general practice, NOT confirmed by an architect:

  1. LANDING-ACCESS TEMPLATE ONLY. Every unit opens directly onto the stair
     landing (brief: corridor_typology = point_access, unit_access =
     from_landing), one stair core, at most 2 units on the street side and 2
     behind (4 per landing). Anything else is reported as not placeable. A
     corridor template is later work.
  2. BLIND SIDE WALLS. The floor plate is read as built wall-to-wall between
     neighbours: units get daylight only from the street side (y = 0) and,
     when the brief's rear setback is > 0, from the rear. Side walls never
     carry windows, whatever the side setback.
  3. LARGER UNITS FACE THE STREET, in the brief's frontage_preference order.
  4. A UNIT BLOCK IS ITS NET AREA, measured inside the walls, and equals the
     brief's target_net_area_m2. Outer walls use
     walls.exterior_wall_thickness_m; walls between units and around the
     landing use walls.unit_separating_wall_thickness_m.
  5. THE FRONT ROW FILLS THE STREET FRONTAGE: its depth is solved so the
     street-side units span wall to wall. Units behind sit against the two
     side walls. Everything the program does not use is therefore gathered
     in ONE zone in the middle-rear, beside the stair, where an architect can
     use it (light well, shared space, a larger landing). It is reported as
     "unassigned common area" -- never hidden, never given to a unit.
  6. The landing is as deep as corridor_min_clear_width_m and spans the
     central zone; the core sits directly behind it, against the zone's left
     edge. The core block is the brief's clear stair size; flights are not
     drawn at this step.

GENERATOR HEURISTIC (not a brief rule): a unit must share at least
DOOR_CONTACT_MIN_M of wall with the landing, so a door can be placed. Door
positions are assumed at the middle of that shared wall; travel distance is
measured from there to the middle of the stair's landing edge, along the
landing (rectilinear).

COORDINATES: x runs along the street (0 .. buildable_street_frontage_m),
y runs from the street (0) to the rear (buildable_front_to_back_m). Metres.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone

from .design_brief_schemas import BriefLevel, DesignBrief
from .geometry_result import GEOMETRY_RESULT_SCHEMA_VERSION

GENERATOR_NAME = "dar_ai.floorplan_generator (landing-access template, blocks + rooms)"
# 0.2 (2026-11-11): rooms inside each unit (dar_ai/room_layout.py).
# 0.3 (2026-11-11): doors, with a reachability check.
GENERATOR_VERSION = "0.3"

# Generator heuristic, not a brief rule -- see the module docstring.
DOOR_CONTACT_MIN_M = 1.0

_EPS = 1e-9


@dataclass(frozen=True)
class Rect:
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:      # along the street
        return self.x1 - self.x0

    @property
    def depth(self) -> float:      # front to back
        return self.y1 - self.y0

    @property
    def area(self) -> float:
        return self.width * self.depth

    def outline(self) -> list[list[float]]:
        r = lambda v: round(v, 3)  # noqa: E731 -- millimetre precision
        return [[r(self.x0), r(self.y0)], [r(self.x1), r(self.y0)],
                [r(self.x1), r(self.y1)], [r(self.x0), r(self.y1)]]

    def overlap_area(self, other: "Rect") -> float:
        w = min(self.x1, other.x1) - max(self.x0, other.x0)
        h = min(self.y1, other.y1) - max(self.y0, other.y0)
        return w * h if w > _EPS and h > _EPS else 0.0


@dataclass(frozen=True)
class PlacedUnit:
    unit_id: str
    typology_id: str
    label: str
    rect: Rect
    row: str                       # "front", "rear" or "through" (street to rear)
    facades: tuple[str, ...]       # which of "street" / "rear" the unit touches
    depth_from_facade_m: float
    door: tuple[float, float]      # assumed door position, on the landing edge
    landing_contact_m: float       # length of wall shared with the landing
    travel_distance_to_stair_m: float


@dataclass(frozen=True)
class FloorLayout:
    """One generated floor. `placed` is False when the template could not
    place the program; then only plate, unplaced_reasons and warnings are set."""
    level: int
    level_role: str
    plate: Rect
    placed: bool
    units: list[PlacedUnit] = field(default_factory=list)
    core: Rect | None = None
    landing: Rect | None = None
    stair_door: tuple[float, float] | None = None
    unassigned: list[Rect] = field(default_factory=list)
    street_facade: bool = True
    rear_facade: bool = False
    area_schedule: dict[str, float] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    unplaced_reasons: list[str] = field(default_factory=list)
    front_units: int = 0
    # unit_id -> UnitRooms (dar_ai/room_layout.py); a unit whose rooms could
    # not be drawn has template None and a warning.
    rooms: dict = field(default_factory=dict)


class _Infeasible(Exception):
    pass


def _rule(brief: DesignBrief, family: str, name: str):
    value = brief.rules[family][name].value
    if value is None:
        raise _Infeasible(f"rule {family}.{name} has no value yet")
    return value


def _expand_units(brief: DesignBrief, level: BriefLevel) -> list[tuple[str, str, float]]:
    """(typology_id, label, target net area) per unit, street-side candidates first."""
    preference = brief.rules["unit_placement"]["frontage_preference"].value or []
    labels = {m.typology_id: m.label for m in brief.unit_modules}

    def rank(typology_id: str) -> int:
        return preference.index(typology_id) if typology_id in preference else len(preference)

    units = [
        (u.typology_id, labels.get(u.typology_id, u.typology_id), float(u.target_net_area_m2))
        for u in level.units for _ in range(u.count)
    ]
    return sorted(units, key=lambda u: (rank(u[0]), -u[2], u[0]))


def _required_facade_width(brief: DesignBrief, typology_id: str) -> float:
    """Street/rear wall length a unit needs so that every room that requires a
    facade opening can sit on the facade at its minimum width. Derived only
    from the brief (room list + room minimums); 0 when not derivable."""
    module = next((m for m in brief.unit_modules if m.typology_id == typology_id), None)
    needs = brief.rules["daylight_openings"]["rooms_requiring_facade_opening"].value
    if module is None or module.room_program is None or not needs:
        return 0.0
    min_width = {
        "bedroom": brief.rules["room_rules"]["bedroom_min_width_m"].value,
        "living": brief.rules["room_rules"]["living_min_width_m"].value,
    }
    widths = [
        min_width[r.room_type]
        for r in module.room_program.rooms
        for _ in range(r.count)
        if r.room_type in needs and min_width.get(r.room_type) is not None
    ]
    if not widths:
        return 0.0
    partition = brief.rules["walls"]["interior_wall_thickness_m"].value or 0.0
    return sum(widths) + partition * (len(widths) - 1)


def _try_layout(brief: DesignBrief, level: BriefLevel, units, k: int, core_wd: tuple[float, float]):
    """Place `units` with the first k on the street side. Raises _Infeasible."""
    site = brief.site
    W, D = site.buildable_street_frontage_m, site.buildable_front_to_back_m
    te = _rule(brief, "walls", "exterior_wall_thickness_m")
    ts = _rule(brief, "walls", "unit_separating_wall_thickness_m")
    landing_depth = _rule(brief, "circulation", "corridor_min_clear_width_m")
    dmin = _rule(brief, "unit_placement", "unit_min_depth_m")
    dmax = _rule(brief, "unit_placement", "unit_max_depth_m")
    max_travel = _rule(brief, "circulation", "max_travel_distance_m")
    core_w, core_d = core_wd
    rear_facade = site.rear_setback_m > 0

    X0, X1, Y0, Y1 = te, W - te, te, D - te
    inner_w = X1 - X0
    if inner_w <= 0 or Y1 - Y0 <= 0:
        raise _Infeasible("floor plate smaller than its own outer walls")
    if landing_depth < DOOR_CONTACT_MIN_M - _EPS:
        raise _Infeasible("landing shallower than the door-contact heuristic")

    front, rear = units[:k], units[k:]
    if len(front) > 2 or len(rear) > 2:
        raise _Infeasible("more than 2 units on one side of the landing")

    # --- front row -------------------------------------------------------------
    front_rects: list[Rect] = []
    if front:
        fill_depth = sum(a for _, _, a in front) / (inner_w - ts * (len(front) - 1))
        if fill_depth > dmax + _EPS:
            raise _Infeasible(
                f"street-side units need a depth of {fill_depth:.2f} m to fit the frontage "
                f"(maximum unit depth {dmax:g} m)"
            )
        df = max(fill_depth, dmin)
        widths = [a / df for _, _, a in front]
        front_rects.append(Rect(X0, Y0, X0 + widths[0], Y0 + df))
        if len(front) == 2:
            front_rects.append(Rect(X1 - widths[1], Y0, X1, Y0 + df))
        rear_y0 = Y0 + df + ts
    else:
        df = 0.0
        rear_y0 = Y0
    zone_depth = Y1 - rear_y0

    # --- rear / through units, against the side walls -------------------------------
    if rear:
        if front and not rear_facade:
            raise _Infeasible("units behind the landing would have no facade (rear setback is 0)")
        if zone_depth < dmin - _EPS or zone_depth > dmax + _EPS:
            raise _Infeasible(
                f"units behind the street row would be {zone_depth:.2f} m deep "
                f"(allowed {dmin:g}-{dmax:g} m)"
            )
    rear_rects: list[Rect] = []
    band_x0, band_x1 = X0, X1
    if rear:
        w0 = rear[0][2] / zone_depth
        rear_rects.append(Rect(X0, rear_y0, X0 + w0, Y1))
        band_x0 = X0 + w0 + ts
        if len(rear) == 2:
            w1 = rear[1][2] / zone_depth
            rear_rects.append(Rect(X1 - w1, rear_y0, X1, Y1))
            band_x1 = X1 - w1 - ts

    # --- central zone: landing, then the core behind it ---------------------------
    if band_x1 - band_x0 < core_w - _EPS:
        raise _Infeasible(
            f"central zone is {band_x1 - band_x0:.2f} m wide; the core needs {core_w:g} m"
        )
    if zone_depth < landing_depth + core_d - _EPS:
        raise _Infeasible(
            f"zone behind the street row is {zone_depth:.2f} m deep; landing + core need "
            f"{landing_depth + core_d:g} m"
        )
    landing = Rect(band_x0, rear_y0, band_x1, rear_y0 + landing_depth)
    core = Rect(band_x0, landing.y1, band_x0 + core_w, landing.y1 + core_d)
    stair_door = ((core.x0 + core.x1) / 2, landing.y1)

    # --- units, doors, travel distance --------------------------------------------
    placed: list[PlacedUnit] = []

    def add(spec, rect: Rect, row: str, facades, depth, door, contact):
        typology_id, label, _ = spec
        if contact < DOOR_CONTACT_MIN_M - _EPS:
            raise _Infeasible(
                f"{typology_id} shares only {contact:.2f} m of wall with the landing"
            )
        need = _required_facade_width(brief, typology_id)
        have = rect.width * len(facades)
        if have < need - _EPS:
            raise _Infeasible(
                f"{typology_id} has {have:.2f} m of facade; its rooms need {need:.2f} m"
            )
        # door -> stair door, along the landing (rectilinear)
        dx = abs(min(max(door[0], landing.x0), landing.x1) - stair_door[0])
        dy = abs(min(max(door[1], landing.y0), landing.y1) - stair_door[1])
        travel = dx + dy
        if travel > max_travel + _EPS:
            raise _Infeasible(f"{typology_id} would be {travel:.2f} m from the stair")
        placed.append(PlacedUnit(
            unit_id=f"L{level.level}-U{len(placed) + 1:02d}", typology_id=typology_id,
            label=label, rect=rect, row=row, facades=tuple(facades),
            depth_from_facade_m=depth, door=door, landing_contact_m=contact,
            travel_distance_to_stair_m=travel,
        ))

    for spec, rect in zip(front, front_rects):
        lo, hi = max(rect.x0, landing.x0), min(rect.x1, landing.x1)
        add(spec, rect, "front", ["street"], rect.depth, ((lo + hi) / 2, landing.y0), hi - lo)
    for i, (spec, rect) in enumerate(zip(rear, rear_rects)):
        door_x = landing.x0 if i == 0 else landing.x1
        facades = (["street"] if not front else []) + (["rear"] if rear_facade else [])
        add(spec, rect, "rear" if front else "through", facades, rect.depth,
            (door_x, (landing.y0 + landing.y1) / 2), landing.depth)

    # --- what the program does not use ---------------------------------------------
    unassigned: list[Rect] = []
    if core.x1 < band_x1 - _EPS:
        unassigned.append(Rect(core.x1, landing.y1, band_x1, Y1))
    if core.y1 < Y1 - _EPS:
        unassigned.append(Rect(core.x0, core.y1, core.x1, Y1))
    if len(front_rects) == 2 and front_rects[1].x0 - front_rects[0].x1 > ts + _EPS:
        unassigned.append(Rect(front_rects[0].x1 + ts, Y0, front_rects[1].x0 - ts, Y0 + df))
    if len(front_rects) == 1 and X1 - front_rects[0].x1 > ts + _EPS:
        unassigned.append(Rect(front_rects[0].x1 + ts, Y0, X1, Y0 + df))

    return placed, core, landing, stair_door, unassigned, rear_facade, len(front)


def _find_overlaps(named: list[tuple[str, Rect]]) -> list[dict]:
    overlaps = []
    for i, (a_name, a) in enumerate(named):
        for b_name, b in named[i + 1:]:
            area = a.overlap_area(b)
            if area > 0:
                overlaps.append({"a": a_name, "b": b_name, "area_m2": round(area, 4)})
    return overlaps


def generate_floor_layout(brief: DesignBrief, level_number: int) -> FloorLayout:
    """Generate the block layout of one residential level of `brief`."""
    level = next((l for l in brief.levels if l.level == level_number), None)
    if level is None:
        raise ValueError(f"brief '{brief.brief_id}' has no level {level_number}")
    site = brief.site
    plate = Rect(0.0, 0.0, site.buildable_street_frontage_m, site.buildable_front_to_back_m)

    def not_placed(reasons: list[str]) -> FloorLayout:
        return FloorLayout(level=level.level, level_role=level.level_role, plate=plate,
                           placed=False, unplaced_reasons=reasons,
                           rear_facade=site.rear_setback_m > 0)

    if not level.units:
        return not_placed([f"level {level.level} ({level.use}) has no residential units to place"])

    # --- can this template be used at all? -------------------------------------------
    blockers: list[str] = []
    if site.footprint_source != "setback":
        blockers.append(
            f"the footprint is governed by '{site.footprint_source}', which fixes its area "
            f"({site.footprint_area_m2:g} m²) but not its shape -- no floor plate to lay out"
        )
    typology = brief.rules["circulation"]["corridor_typology"].value
    access = brief.rules["entrances"]["unit_access"].value
    if typology != "point_access" or access != "from_landing":
        blockers.append(
            f"the brief prescribes '{typology}' / '{access}'; this generator only does "
            f"landing access (point_access / from_landing)"
        )
    stairs = brief.rules["core"]["stair_count"].value
    if stairs != 1:
        blockers.append(f"the brief prescribes {stairs} stairs; this template has one core")
    units = _expand_units(brief, level)
    if len(units) > 4:
        blockers.append(
            f"{len(units)} units on the floor; one landing serves at most 4 in this template"
        )
    if blockers:
        return not_placed(blockers)

    core_w = brief.rules["core"]["core_width_m"].value
    core_d = brief.rules["core"]["core_depth_m"].value
    n = len(units)
    attempts: list[str] = []
    for k in range(max(0, n - 2), min(2, n) + 1):
        for core_wd in ((core_w, core_d), (core_d, core_w)):
            try:
                placed, core, landing, stair_door, unassigned, rear_facade, n_front = _try_layout(
                    brief, level, units, k, core_wd
                )
            except _Infeasible as e:
                attempts.append(
                    f"{k} unit(s) on the street side, core {core_wd[0]:g} x {core_wd[1]:g} m: {e}"
                )
                continue

            unit_area = sum(u.rect.area for u in placed)
            unassigned_area = sum(r.area for r in unassigned)
            walls = plate.area - unit_area - core.area - landing.area - unassigned_area
            schedule = {
                "floor_plate_m2": round(plate.area, 2),
                "units_net_m2": round(unit_area, 2),
                "stair_core_m2": round(core.area, 2),
                "landing_m2": round(landing.area, 2),
                "unassigned_common_area_m2": round(unassigned_area, 2),
                "walls_m2": round(walls, 2),
            }
            warnings = [
                f"Unassigned common area: {unassigned_area:.2f} m² of the "
                f"{plate.area:.2f} m² floor belongs to no unit, core or landing (the unit "
                f"program uses {unit_area:.2f} m²). It is gathered beside the stair; its use "
                f"(light well, shared space, larger landing) is for the architect to decide.",
                "Entrance doors are assumed at the middle of each unit's wall on the landing. "
                "Stair flights are not drawn.",
                "Side walls are treated as blind party walls; daylight comes from the street"
                + (" and the rear." if rear_facade else " only (rear setback is 0)."),
                "Walls between units and around the landing use "
                "walls.unit_separating_wall_thickness_m, an estimated Dar.AI assumption "
                "awaiting architect confirmation.",
            ]
            from .room_layout import layout_unit_rooms   # late import: it imports this module
            rooms = {u.unit_id: layout_unit_rooms(brief, u, landing) for u in placed}
            for unit_rooms in rooms.values():
                warnings.extend(unit_rooms.warnings)
            return FloorLayout(
                level=level.level, level_role=level.level_role, plate=plate, placed=True,
                units=placed, core=core, landing=landing, stair_door=stair_door,
                unassigned=unassigned, rear_facade=rear_facade, area_schedule=schedule,
                warnings=warnings, front_units=n_front, rooms=rooms,
            )
    return not_placed(["no arrangement of the landing-access template fits:"] + attempts)


def _level_to_dict(brief: DesignBrief, layout: FloorLayout) -> dict:
    rules = brief.rules
    site = brief.site
    if not layout.placed:
        level = next(l for l in brief.levels if l.level == layout.level)
        reason = " ".join(layout.unplaced_reasons)
        return {
            "level": layout.level,
            "level_role": layout.level_role,
            # Nothing was drawn. The plate reported is the brief's buildable
            # rectangle/area; the core and circulation are reported as absent.
            "footprint": {"width_m": site.buildable_street_frontage_m,
                          "depth_m": site.buildable_front_to_back_m,
                          "area_m2": site.footprint_area_m2},
            "core": {"stair_count": 0, "elevator_present": False, "width_m": 0, "depth_m": 0,
                     "components_fit_inside_core": True},
            "circulation": {"corridor_typology": "none_drawn", "min_clear_width_m": 0},
            "units": [],
            "overlaps": [],
            "unplaced_units": [
                {"typology_id": u.typology_id, "count": u.count, "reason": reason}
                for u in level.units
            ],
            "warnings": ["Nothing was drawn for this level: " + reason],
            "_layout": {"placed": False, "reasons": layout.unplaced_reasons},
        }

    named = [(u.unit_id, u.rect) for u in layout.units]
    named += [("core", layout.core), ("circulation", layout.landing)]
    return {
        "level": layout.level,
        "level_role": layout.level_role,
        "footprint": {
            "width_m": round(layout.plate.width, 3), "depth_m": round(layout.plate.depth, 3),
            "area_m2": round(layout.plate.area, 2), "outline": layout.plate.outline(),
        },
        "core": {
            "stair_count": 1,
            "elevator_present": bool(rules["core"]["elevator_required"].value),
            "width_m": round(layout.core.width, 3), "depth_m": round(layout.core.depth, 3),
            "components_fit_inside_core": True,
            "outline": layout.core.outline(),
        },
        "circulation": {
            "corridor_typology": "point_access",
            "min_clear_width_m": round(min(layout.landing.width, layout.landing.depth), 3),
        },
        "units": [
            {
                "unit_id": u.unit_id,
                "typology_id": u.typology_id,
                "net_area_m2": round(u.rect.area, 2),
                "connected_to_circulation": u.landing_contact_m >= DOOR_CONTACT_MIN_M - _EPS,
                "travel_distance_to_stair_m": round(u.travel_distance_to_stair_m, 2),
                "depth_from_facade_m": round(u.depth_from_facade_m, 3),
                "rooms": [
                    {
                        "room_type": room.room_type,
                        "area_m2": round(room.rect.area, 2),
                        "min_width_m": round(room.min_width, 3),
                        "has_facade_opening": room.window is not None,
                        "window_area_m2": round(room.window_area_m2, 2),
                        "outline": room.rect.outline(),
                    }
                    for room in layout.rooms[u.unit_id].rooms
                ],
                "outline": u.rect.outline(),
            }
            for u in layout.units
        ],
        "overlaps": _find_overlaps(named),
        "unplaced_units": [],
        "warnings": list(layout.warnings),
        # Extra drawing data. Keys starting with "_" are outside the contract.
        "_layout": {
            "placed": True,
            "landing_outline": layout.landing.outline(),
            "unassigned_outlines": [r.outline() for r in layout.unassigned],
            "stair_door": [round(v, 3) for v in layout.stair_door],
            "units": {
                u.unit_id: {
                    "label": u.label, "row": u.row, "facades": list(u.facades),
                    "width_m": round(u.rect.width, 3), "depth_m": round(u.rect.depth, 3),
                    "door": [round(v, 3) for v in u.door],
                    "landing_contact_m": round(u.landing_contact_m, 3),
                    "room_template": layout.rooms[u.unit_id].template,
                    "partitions_area_m2": round(layout.rooms[u.unit_id].partitions_area_m2, 2),
                    "windows": [
                        [[round(c, 3) for c in point] for point in room.window]
                        for room in layout.rooms[u.unit_id].rooms if room.window is not None
                    ],
                    "doors": [
                        {"kind": d.kind, "connects": list(d.connects),
                         "width_m": round(d.width, 3), "opening": d.gap.outline()}
                        for d in layout.rooms[u.unit_id].doors
                    ],
                    "open_connections": [list(c) for c in layout.rooms[u.unit_id].open_connections],
                }
                for u in layout.units
            },
            "street_facade": True,
            "rear_facade": layout.rear_facade,
            "area_schedule_m2": layout.area_schedule,
        },
    }


def generate_geometry_result(
    brief: DesignBrief, levels: list[int] | None = None, generated_at: str | None = None
) -> tuple[dict, list[FloorLayout]]:
    """Generate block layouts and package them as a Geometry Result dict.

    `levels` defaults to the brief's typical floor(s); when the building has
    none (e.g. a ground floor plus one identical top floor), the first
    residential level with units is used. Returns (result dict, layouts);
    load the dict with parse_geometry_result(result, brief) before QC.
    """
    if levels is None:
        levels = [l.level for l in brief.levels if l.level_role == "typical_floor" and l.units]
        if not levels:
            levels = [l.level for l in brief.levels if l.units][:1]
    layouts = [generate_floor_layout(brief, n) for n in levels]
    result = {
        "schema_version": GEOMETRY_RESULT_SCHEMA_VERSION,
        "brief_id": brief.brief_id,
        "brief_schema_version": brief.schema_version,
        "is_illustrative_sample": False,
        "generator": {"name": GENERATOR_NAME, "version": GENERATOR_VERSION},
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "levels": [_level_to_dict(brief, layout) for layout in layouts],
    }
    return result, layouts
