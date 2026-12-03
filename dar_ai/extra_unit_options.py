"""
Dar.AI — Architectural Proposal Agent
Extra-unit OPTIONS (user decision 2026-11-23): after a floor plan is drawn,
check whether a leftover (unassigned) area can hold ONE MORE flat of the
floor's unit mix, and report it as an option.

THE UNIT CALCULATION STAYS AS IT IS. This module only FINDS the flat. Since
2026-11-23 the user's decision is to ADD a fitting flat to the building's
numbers: dar_ai/plan_adjustment.run_design promotes it into the plan, the
program, the brief, the LEVELS DETAILS table and the checks, and states in
the provenance that the plan added it and what the calculation alone gave.
(The first decision, the same day, was to report it as an option only.)

An unassigned area offers an option for typology T when, after putting a
separating wall (walls.unit_separating_wall_thickness_m) on every side that
does not already have one:
  * its area is at least T's net_area_range_m2 min (if larger than T's max,
    the flat is cut down to the max and the rest stays unassigned);
  * it touches a facade with daylight (the street side, or the rear when the
    floor has a rear facade) and is unit_min_depth_m .. unit_max_depth_m deep
    from it, and its facade is as long as T's daylit rooms need;
  * it shares at least DOOR_CONTACT_MIN_M of wall with the common circulation
    on the side opposite its facade (where the room templates put the
    entrance), and that door is within max_travel_distance_m of a stair;
  * the room templates (dar_ai/room_layout.py) can divide it into T's rooms.
The largest typology of the floor's mix that passes is offered.

Every rule used is the brief's; the option inherits their status (most are
estimated) and is labelled as an option everywhere it appears.
"""

from dataclasses import dataclass, field

from .design_brief_schemas import DesignBrief
from .floorplan_generator import (
    DOOR_CONTACT_MIN_M,
    FloorLayout,
    PlacedUnit,
    Rect,
    _required_facade_width,
)

_EPS = 1e-9
DOOR_EDGE_M = 0.6


@dataclass(frozen=True)
class ExtraUnitOption:
    host_index: int                   # index in FloorLayout.unassigned
    typology_id: str
    label: str
    unit: PlacedUnit                  # the flat as it would be placed
    rooms: object                     # dar_ai.room_layout.UnitRooms
    floors: int                       # levels with this same plan (the option repeats on each)
    notes: list[str] = field(default_factory=list)

    @property
    def area_m2(self) -> float:
        return self.unit.rect.area


def _levels_with_this_plan(brief: DesignBrief, layout: FloorLayout) -> int:
    def sig(level):
        return tuple(sorted((u.typology_id, u.count, round(float(u.target_net_area_m2), 2))
                            for u in level.units))
    generated = next((l for l in brief.levels if l.level == layout.level), None)
    if generated is None:
        return 1
    return sum(1 for l in brief.levels if l.units and sig(l) == sig(generated)) or 1


def _neighbours(layout: FloorLayout) -> list[Rect]:
    rects = [u.rect for u in layout.units] + [layout.core, layout.landing]
    rects += list(layout.extra_cores) + list(layout.circulation_extra) + list(layout.light_wells)
    return rects


def _with_walls(area: Rect, layout: FloorLayout, ts: float, te: float) -> Rect:
    """Shrink the area so a separating wall stands between it and every
    neighbour it touches without one (outer walls stay as they are)."""
    x0, y0, x1, y1 = area.x0, area.y0, area.x1, area.y1
    W, D = layout.plate.width, layout.plate.depth
    for n in _neighbours(layout):
        over_x = min(area.x1, n.x1) - max(area.x0, n.x0) > 0.05
        over_y = min(area.y1, n.y1) - max(area.y0, n.y0) > 0.05
        if over_y and 0 <= area.x0 - n.x1 < ts - 1e-6:
            x0 = max(x0, n.x1 + ts)
        if over_y and 0 <= n.x0 - area.x1 < ts - 1e-6:
            x1 = min(x1, n.x0 - ts)
        if over_x and 0 <= area.y0 - n.y1 < ts - 1e-6:
            y0 = max(y0, n.y1 + ts)
        if over_x and 0 <= n.y0 - area.y1 < ts - 1e-6:
            y1 = min(y1, n.y0 - ts)
    x0, y0 = max(x0, te), max(y0, te)
    x1, y1 = min(x1, W - te), min(y1, D - te)
    return Rect(x0, y0, x1, y1)


def find_extra_unit_options(brief: DesignBrief, layout: FloorLayout) -> list[ExtraUnitOption]:
    if not layout.placed or not layout.unassigned:
        return []
    from .room_layout import layout_unit_rooms     # late import: it imports the generator

    rules = brief.rules
    ts = rules["walls"]["unit_separating_wall_thickness_m"].value
    te = rules["walls"]["exterior_wall_thickness_m"].value
    dmin = rules["unit_placement"]["unit_min_depth_m"].value
    dmax = rules["unit_placement"]["unit_max_depth_m"].value
    max_travel = rules["circulation"]["max_travel_distance_m"].value
    if None in (ts, te, dmin, dmax, max_travel):
        return []
    level = next(l for l in brief.levels if l.level == layout.level)
    modules = {m.typology_id: m for m in brief.unit_modules}
    # the floor's mix, largest first
    mix = sorted({u.typology_id for u in level.units},
                 key=lambda t: -modules[t].net_area_range_m2.typical)
    circulation = [layout.landing] + list(layout.circulation_extra)
    stair_doors = [layout.stair_door] + list(layout.extra_stair_doors)
    floors = _levels_with_this_plan(brief, layout)
    options: list[ExtraUnitOption] = []

    for i, host in enumerate(layout.unassigned):
        flat = _with_walls(host, layout, ts, te)
        if flat.width <= 0 or flat.depth <= 0:
            continue
        # facade: street wall or (if daylit) rear wall
        if abs(flat.y0 - te) < 1e-6:
            facade, row, door_side_y = "street", "front", flat.y1
        elif layout.rear_facade and abs(flat.y1 - (layout.plate.depth - te)) < 1e-6:
            facade, row, door_side_y = "rear", "rear", flat.y0
        else:
            continue
        # circulation on the side opposite the facade
        access, contact = None, 0.0
        for c in circulation:
            face = c.y1 if row == "rear" else c.y0
            gap = (door_side_y - face) if row == "rear" else (face - door_side_y)
            if -1e-6 <= gap <= ts + 1e-6:
                ov = min(flat.x1, c.x1) - max(flat.x0, c.x0)
                if ov > contact:
                    access, contact = c, ov
        if access is None or contact < DOOR_CONTACT_MIN_M - _EPS:
            continue
        lo = max(flat.x0, access.x0) + DOOR_EDGE_M
        hi = min(flat.x1, access.x1) - DOOR_EDGE_M
        if lo > hi:
            continue

        for typology_id in mix:
            rng = modules[typology_id].net_area_range_m2
            rect = flat
            if rect.area < rng.min - 1e-6:
                continue
            if rect.area > rng.max + 1e-6:                  # cut down to the range max
                width = rng.max / rect.depth
                sx = min(stair_doors, key=lambda d: abs(d[0] - (lo + hi) / 2))[0]
                if abs(sx - rect.x0) <= abs(sx - rect.x1):  # keep the end nearer the stair
                    rect = Rect(rect.x0, rect.y0, rect.x0 + width, rect.y1)
                else:
                    rect = Rect(rect.x1 - width, rect.y0, rect.x1, rect.y1)
            if not dmin - _EPS <= rect.depth <= dmax + _EPS:
                continue
            if rect.width < _required_facade_width(brief, typology_id) - _EPS:
                continue
            r_lo = max(rect.x0, access.x0) + DOOR_EDGE_M
            r_hi = min(rect.x1, access.x1) - DOOR_EDGE_M
            if r_lo > r_hi or min(rect.x1, access.x1) - max(rect.x0, access.x0) < DOOR_CONTACT_MIN_M:
                continue
            best = None
            for sx, sy in stair_doors:
                dx = r_hi if abs(r_hi - sx) < abs(r_lo - sx) else r_lo
                door_y = access.y1 if row == "rear" else access.y0
                travel = abs(dx - sx) + abs(door_y - sy)
                if best is None or travel < best[0]:
                    best = (travel, dx, door_y)
            travel, door_x, door_y = best
            if travel > max_travel + _EPS:
                continue
            unit = PlacedUnit(
                unit_id=f"L{layout.level}-OPT{len(options) + 1}", typology_id=typology_id,
                label=modules[typology_id].label, rect=rect, row=row, facades=(facade,),
                depth_from_facade_m=rect.depth, door=(door_x, door_y),
                landing_contact_m=min(rect.x1, access.x1) - max(rect.x0, access.x0),
                travel_distance_to_stair_m=travel, access=access,
            )
            rooms = layout_unit_rooms(brief, unit, access)
            if rooms.template is None:
                continue
            notes = [
                f"Option, not in the unit program: one more {modules[typology_id].label} "
                f"({rect.area:.2f} m²) fits in the {host.area:.2f} m² unassigned area of this "
                f"floor" + (f", on each of the {floors} floors with this plan" if floors > 1 else "")
                + ". dar_ai/plan_adjustment.run_design adds it to the building's numbers."
            ]
            options.append(ExtraUnitOption(i, typology_id, modules[typology_id].label, unit,
                                           rooms, floors, notes))
            break
    return options
