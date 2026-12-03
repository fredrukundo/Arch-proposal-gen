"""
Dar.AI — Architectural Proposal Agent
Corridor layouts for the floor-plan generator (Bucket 15): floors that the
landing-access template (dar_ai/floorplan_generator.py) cannot lay out,
because they have more units than one landing serves, or are too shallow.

Rule-based and deterministic, like the landing template, and bound by the
same principles: unit areas are the brief's targets, never changed; every
brief rule is respected or the attempt is rejected with a reason; space the
program does not use is reported as unassigned common area.

TWO LAYOUTS (Dar.AI design assumptions, 2026-11-23, delegated by the user and
approved in the Bucket 15 plan; NOT confirmed by an architect):

  single_loaded -- every unit in ONE row along the street, side by side; a
      corridor runs along the back of the row. Units face the street only
      (the corridor is behind them). For shallow floors.

  double_loaded -- a STREET row and a REAR row, with the corridor between
      them. Needs a rear facade (rear setback > 0 or a reduced-depth plate).
      For floors with more units than one landing serves.

Which units go in which row: either the brief's frontage_preference order
(the first ones on the street) or a split balancing the two rows' areas;
both are tried. Rows are filled from one side wall to the other: a row's
depth is solved so its units span the row (as the landing template does for
the street row), within unit_min_depth_m .. unit_max_depth_m. In a
double-loaded floor whatever depth is left between the two rows is the
corridor band; a band wider than corridor_min_clear_width_m is reported.

THE STAIR CORE is tried in two places:
  * "band": inside the corridor band, against the rear row (or the rear wall
    of a single-loaded floor), long side along the corridor. The corridor
    passes in front of it; the strips of the band beside it are circulation
    (double-loaded: rear units open onto them) or unassigned (single-loaded).
  * "slot": a slot in one row, between two units, opening onto the corridor.
Its position is tried at every gap between units and at the centre.

STAIRS: one, as the brief requires for these heights. Only when no
one-stair arrangement keeps every door within max_travel_distance_m is a
SECOND stair added (band mode, the two cores near the quarter points). QC
reports it as a warning (more stairs than required -- a deviation from the
brief, not a rule breach), as agreed in the Bucket 15 plan.

LIGHT WELLS (added 2026-11-23 at the user's request): in a double-loaded
floor whose corridor band is wider than needed, the corridor is narrowed to
corridor_min_clear_width_m on the side its stair core opens onto, and the
spare strip on the other side becomes LIGHT WELLS open to the sky, separated
from the corridor by a wall. Each unit on that side reaches the corridor
through an ENTRY LINK (corridor_min_clear_width_m wide) crossing the strip at its door;
the parts of the strip between links become light wells when they are at
least light_well_min_width_m in both directions (narrower pieces are
unassigned). The street units' kitchens, bathrooms and WCs on their back wall
can then take a window onto a well (dar_ai/room_layout.py). The strip is
used only when it is at least light_well_min_width_m + one wall deep;
otherwise the corridor stays wide, as before.

Among the arrangements that respect every rule, the one with the fewest
stairs wins, then the least unused area (unassigned + corridor beyond the
minimum width), then the shortest travel distance.

DOORS: each unit's entrance is on its wall to the circulation, at the end of
that wall nearer the nearest stair (DOOR_EDGE_M from the corner) -- the room
templates put the living room or entry at the entrance end.
Travel distance: from the entrance to the nearest stair door, measured
rectilinearly (along the corridor, then across it), as in the landing template.

COORDINATES as in floorplan_generator: x along the street, y from the street
(0) to the rear. Metres.
"""

from dataclasses import dataclass, field

from .design_brief_schemas import BriefLevel, DesignBrief
from .floorplan_generator import (
    DOOR_CONTACT_MIN_M,
    PlacedUnit,
    Rect,
    _Infeasible,
    _required_facade_width,
    _rule,
)

_EPS = 1e-9
# A door this far from the corner of the unit's wall (door half-width + jamb).
DOOR_EDGE_M = 0.6


@dataclass(frozen=True)
class CorridorPlan:
    kind: str                         # "single_loaded" or "double_loaded"
    units: list[PlacedUnit]
    cores: list[Rect]                 # one, or two when the travel distance needs it
    stair_doors: list[tuple[float, float]]
    corridor: Rect                    # the main corridor (touches every core's front)
    extra_circulation: list[Rect]     # strips beside band cores that units open onto
    unassigned: list[Rect]
    corridor_excess_m2: float         # corridor area beyond the minimum width
    rear_facade: bool
    n_front: int
    core_mode: str                    # "band" or "slot"
    notes: list[str] = field(default_factory=list)
    light_wells: list[Rect] = field(default_factory=list)


def _row_depth(specs, avail: float, ts: float, dmin: float, dmax: float, what: str,
               floor: float = 0.0) -> float:
    """A row's depth: deep enough for its units to span the row, never less
    than unit_min_depth_m nor `floor` (the depth the room templates need)."""
    if not specs:
        return 0.0
    room = avail - ts * (len(specs) - 1)
    if room <= 0:
        raise _Infeasible(f"the {what} row has no room for its units")
    fill = sum(a for _, _, a in specs) / room
    if fill > dmax + _EPS:
        raise _Infeasible(f"the {what} row needs units {fill:.2f} m deep (maximum {dmax:g} m)")
    return min(max(fill, dmin, floor), dmax)


def _is_apartment(brief: DesignBrief, typology_id: str) -> bool:
    module = next((m for m in brief.unit_modules if m.typology_id == typology_id), None)
    return bool(module and module.room_program
                and any(r.room_type == "bedroom" for r in module.room_program.rooms))


def apartment_min_depth(brief: DesignBrief) -> float:
    """Shallowest unit the apartment room templates can divide: a bedroom
    (bedroom_min_width_m), the hall and a service band (the widest of the
    kitchen / bathroom minimum widths), with two partitions. Derived from the
    brief's rules only."""
    rr = brief.rules["room_rules"]
    tp = brief.rules["walls"]["interior_wall_thickness_m"].value or 0.0
    vals = [rr[n].value for n in ("bedroom_min_width_m", "hall_min_width_m",
                                  "bathroom_min_width_m", "toilet_min_area_m2",
                                  "toilet_min_width_m")]
    shaft = brief.rules["daylight_openings"]["ventilation_shaft_min_depth_m"].value
    if any(v is None for v in vals) or shaft is None:
        return 0.0
    bed, hall, bath, wc_a, wc_w = vals
    # since Bucket 16 the kitchen is on the facade; the back band holds the
    # wet rooms and their shaft
    return bed + hall + max(bath, wc_a / wc_w, shaft) + 2 * tp


def _place_row(specs, x0: float, x1: float, y0: float, depth: float, ts: float,
               slot: int | None, slot_w: float):
    """Units left to right from x0, with a gap of slot_w (+ walls) before unit
    index `slot` (or after the last when slot == len). Returns (rects, slot x-range)."""
    rects, slot_x = [], None
    x = x0
    for i, (_, _, area) in enumerate(specs):
        if slot == i:
            slot_x = (x, x + slot_w)
            x += slot_w + ts
        w = area / depth
        rects.append(Rect(x, y0, x + w, y0 + depth))
        x += w + ts
    if slot == len(specs):
        slot_x = (x, x + slot_w)
        x += slot_w + ts
    if x - ts > x1 + 1e-6:
        raise _Infeasible("row longer than the plate")
    return rects, slot_x


def try_corridor(brief: DesignBrief, level: BriefLevel, street, rear, kind: str,
                 core_wd: tuple[float, float], core_mode: str, core_pos,
                 plate: Rect, rear_facade_available: bool) -> CorridorPlan:
    """One arrangement. `street` / `rear`: the unit specs of each row.
    core_mode "band": core_pos None = centred, int = rear-row gap index (or
    street-row gap for single-loaded), "two" = two cores near the quarter
    points. core_mode "slot": core_pos = ("street"|"rear", slot index).
    Raises _Infeasible."""
    te = _rule(brief, "walls", "exterior_wall_thickness_m")
    ts = _rule(brief, "walls", "unit_separating_wall_thickness_m")
    cw = _rule(brief, "circulation", "corridor_min_clear_width_m")
    dmin = _rule(brief, "unit_placement", "unit_min_depth_m")
    dmax = _rule(brief, "unit_placement", "unit_max_depth_m")
    max_travel = _rule(brief, "circulation", "max_travel_distance_m")
    core_x, core_y = core_wd          # size along the street, size front to back

    X0, X1, Y0, Y1 = te, plate.width - te, te, plate.depth - te
    inner_w = X1 - X0
    if kind == "single_loaded" and rear:
        raise _Infeasible("single-loaded: every unit goes in the street row")
    if kind == "double_loaded":
        if not street or not rear:
            raise _Infeasible("double-loaded needs units on both sides of the corridor")
        if not rear_facade_available:
            raise _Infeasible("double-loaded: the rear units would have no facade")

    slot_row, slot_idx = (core_pos if core_mode == "slot" else (None, None))
    slot_take = core_x + ts
    floor_s = apartment_min_depth(brief) if any(_is_apartment(brief, u[0]) for u in street) else 0
    floor_r = apartment_min_depth(brief) if any(_is_apartment(brief, u[0]) for u in rear) else 0
    ds = _row_depth(street, inner_w - (slot_take if slot_row == "street" else 0), ts,
                    dmin, dmax, "street", floor_s)
    dr = _row_depth(rear, inner_w - (slot_take if slot_row == "rear" else 0), ts,
                    dmin, dmax, "rear", floor_r) if rear else 0.0

    b0 = Y0 + ds + ts                                  # corridor band: behind the street row ...
    b1 = (Y1 - dr - ts) if rear else Y1                # ... to the rear row (or the rear wall)
    band = b1 - b0
    if band < cw - _EPS:
        raise _Infeasible(f"{band:.2f} m left for the corridor; it needs {cw:g} m")
    if core_mode == "band" and band - core_y < cw - _EPS:
        raise _Infeasible(f"corridor band {band:.2f} m: no room for a {core_y:g} m deep core "
                          f"and a {cw:g} m corridor")
    corridor = Rect(X0, b0, X1, b1 - core_y) if core_mode == "band" else Rect(X0, b0, X1, b1)

    def in_range(row_len):
        return slot_idx if slot_idx is not None else row_len // 2

    street_rects, s_slot = _place_row(street, X0, X1, Y0, ds, ts,
                                      in_range(len(street)) if slot_row == "street" else None,
                                      core_x)
    rear_rects, r_slot = (_place_row(rear, X0, X1, Y1 - dr, dr, ts,
                                     in_range(len(rear)) if slot_row == "rear" else None, core_x)
                          if rear else ([], None))

    # --- cores ----------------------------------------------------------------------
    cores: list[Rect] = []
    if core_mode == "band":
        ref = rear_rects or street_rects
        gaps = [(a.x1 + b.x0) / 2 for a, b in zip(ref, ref[1:])]
        if core_pos == "two":
            targets = [X0 + inner_w / 4, X0 + 3 * inner_w / 4]
            centres = [min(gaps, key=lambda g: abs(g - t)) if gaps else t for t in targets]
        elif core_pos is None:
            centres = [(X0 + X1) / 2]
        else:
            if not 0 <= core_pos < len(gaps):
                raise _Infeasible("no such core position")
            centres = [gaps[core_pos]]
        for c in centres:
            cx0 = min(max(c - core_x / 2, X0), X1 - core_x)
            cores.append(Rect(cx0, b1 - core_y, cx0 + core_x, b1))
        cores.sort(key=lambda r: r.x0)
        if len(cores) == 2 and cores[1].x0 < cores[0].x1 + 1.0:
            raise _Infeasible("the two cores would touch")
        stair_doors = [((r.x0 + r.x1) / 2, r.y0) for r in cores]
    elif slot_row == "street":
        if core_y > ds + ts + _EPS:
            raise _Infeasible(f"the {core_y:g} m deep core does not fit the {ds:.2f} m street row")
        cores = [Rect(s_slot[0], b0 - core_y, s_slot[1], b0)]
        stair_doors = [((cores[0].x0 + cores[0].x1) / 2, cores[0].y1)]
    else:
        if core_y > dr + ts + _EPS:
            raise _Infeasible(f"the {core_y:g} m deep core does not fit the {dr:.2f} m rear row")
        cores = [Rect(r_slot[0], b1, r_slot[1], b1 + core_y)]
        stair_doors = [((cores[0].x0 + cores[0].x1) / 2, cores[0].y0)]

    # --- the band strips beside band cores --------------------------------------------
    extra: list[Rect] = []
    unassigned: list[Rect] = []
    if core_mode == "band":
        edges = [X0] + [v for r in cores for v in (r.x0, r.x1)] + [X1]
        strips = [Rect(edges[i], cores[0].y0, edges[i + 1], b1) for i in range(0, len(edges), 2)]
        strips = [r for r in strips if r.width > 0.05]
        (extra if rear_rects else unassigned).extend(strips)

    # --- light wells in the spare strip of a wide double-loaded band -----------------
    # The corridor keeps the side its core opens onto; the strip on the OTHER
    # side (next to that row's back walls) becomes light wells.
    wells: list[Rect] = []
    links: list[Rect] = []
    lw_rule = brief.rules["daylight_openings"].get("light_well_min_width_m")
    lw_min = lw_rule.value if lw_rule is not None else None
    strip_depth = 0.0
    if (rear_rects and lw_min is not None and corridor.depth - cw >= lw_min + ts - _EPS):
        core_on_street_side = core_mode == "slot" and slot_row == "street"
        if core_on_street_side:                  # corridor along the street row, wells at the rear
            corridor = Rect(X0, corridor.y0, X1, corridor.y0 + cw)
            s_y0, s_y1 = corridor.y1 + ts, b1
            link_y = (corridor.y1, b1)
            served = rear_rects
        else:                                    # corridor along the core / rear row, wells at the street
            corridor = Rect(X0, corridor.y1 - cw, X1, corridor.y1)
            s_y0, s_y1 = b0, corridor.y0 - ts
            link_y = (b0, corridor.y0)
            served = street_rects
        strip_depth = s_y1 - s_y0
        for rect in served:                      # an entry link at each door of the served row
            lo, hi = rect.x0 + DOOR_EDGE_M, rect.x1 - DOOR_EDGE_M
            sx = min(stair_doors, key=lambda d: abs(d[0] - (rect.x0 + rect.x1) / 2))[0]
            door_x = hi if abs(hi - sx) < abs(lo - sx) else lo
            x0 = min(max(door_x - cw / 2, rect.x0), rect.x1 - cw)
            links.append(Rect(x0, link_y[0], x0 + cw, link_y[1]))
        links.sort(key=lambda r: r.x0)
        edges = [X0 - ts] + [v for r in links for v in (r.x0, r.x1)] + [X1 + ts]
        for i in range(0, len(edges), 2):
            seg = Rect(edges[i] + ts, s_y0, edges[i + 1] - ts, s_y1)
            if seg.width <= 0.05:
                continue
            if seg.width >= lw_min - _EPS and seg.depth >= lw_min - _EPS:
                wells.append(seg)
            else:
                unassigned.append(seg)

    # --- units, doors, travel -----------------------------------------------------------
    placed: list[PlacedUnit] = []
    access_rects = [corridor] + extra + links

    def add(spec, rect: Rect, row: str, facades):
        typology_id, label, _ = spec
        edge = rect.y1 + ts if row == "front" else rect.y0 - ts
        touching = []
        for r in access_rects:
            face = r.y0 if row == "front" else r.y1
            if abs(face - edge) < 1e-6:
                touching.append((r, max(0.0, min(rect.x1, r.x1) - max(rect.x0, r.x0))))
        if not touching:
            raise _Infeasible(f"{typology_id} does not touch the corridor")
        access, contact = max(touching, key=lambda t: t[1])
        if contact < DOOR_CONTACT_MIN_M - _EPS:
            raise _Infeasible(f"{typology_id} shares only {contact:.2f} m of wall with the corridor")
        need = _required_facade_width(brief, typology_id)
        if rect.width < need - _EPS:
            raise _Infeasible(f"{typology_id} has {rect.width:.2f} m of facade; its rooms need "
                              f"{need:.2f} m")
        lo = max(rect.x0, access.x0) + DOOR_EDGE_M
        hi = min(rect.x1, access.x1) - DOOR_EDGE_M
        if access in links:                       # the door is in the middle of its link
            lo = hi = (max(rect.x0, access.x0) + min(rect.x1, access.x1)) / 2
        door_y = access.y0 if row == "front" else access.y1
        best = None
        for sx, sy in stair_doors:
            # the door goes at the END of the wall nearer the stair: the room
            # templates put the living room / entry at the entrance end
            if lo > hi:
                dx = (lo + hi) / 2
            else:
                dx = hi if abs(hi - sx) < abs(lo - sx) else lo
            travel = abs(dx - sx) + abs(door_y - sy)
            if best is None or travel < best[0]:
                best = (travel, dx)
        travel, door_x = best
        if travel > max_travel + _EPS:
            raise _Infeasible(f"{typology_id} would be {travel:.2f} m from the nearest stair")
        # stretches of the unit's back wall that face a light well
        back_y = rect.y1 if row == "front" else rect.y0
        spans = tuple(
            (max(rect.x0, w.x0), min(rect.x1, w.x1), back_y)
            for w in wells
            if min(rect.x1, w.x1) - max(rect.x0, w.x0) > 0.3
            and abs((w.y0 if row == "front" else w.y1) - (back_y + (ts if row == "front" else -ts))) < 1e-6
        )
        placed.append(PlacedUnit(
            unit_id=f"L{level.level}-U{len(placed) + 1:02d}", typology_id=typology_id,
            label=label, rect=rect, row=row, facades=tuple(facades),
            depth_from_facade_m=rect.depth, door=(door_x, door_y), landing_contact_m=contact,
            travel_distance_to_stair_m=travel, access=access, well_spans=spans,
        ))

    for spec, rect in zip(street, street_rects):
        add(spec, rect, "front", ["street"])
    for spec, rect in zip(rear, rear_rects):
        add(spec, rect, "rear", ["rear"])

    # --- what the program does not use --------------------------------------------------
    def row_end_gap(rects, slot, y0, depth):
        right = max([r.x1 for r in rects] + ([slot[1]] if slot else []), default=X0 - ts)
        if X1 - right > ts + 0.05:
            unassigned.append(Rect(right + ts, y0, X1, y0 + depth))

    row_end_gap(street_rects, s_slot, Y0, ds)
    if rear_rects:
        row_end_gap(rear_rects, r_slot, Y1 - dr, dr)
    if slot_row == "street" and cores[0].y0 - Y0 > ts + 0.05:
        unassigned.append(Rect(cores[0].x0, Y0, cores[0].x1, cores[0].y0 - ts))
    if slot_row == "rear" and Y1 - cores[0].y1 > ts + 0.05:
        unassigned.append(Rect(cores[0].x0, cores[0].y1 + ts, cores[0].x1, Y1))

    excess = max(0.0, corridor.depth - cw) * corridor.width
    notes = []
    if wells:
        notes.append(
            f"Light wells: the corridor is narrowed to {cw:g} m and the spare "
            f"{strip_depth + ts:.2f} m of the corridor zone becomes {len(wells)} light well(s) "
            f"open to the sky ({sum(w.area for w in wells):.2f} m², {strip_depth:.2f} m wide); "
            f"the flats on that side cross it by a {cw:g} m entry link. Kitchens, bathrooms "
            f"and WCs facing a well get a window onto it. The minimum well width "
            f"(daylight_openings.light_well_min_width_m) is an estimated Dar.AI assumption; "
            f"Moroccan rules on light wells must be checked."
        )
    if len(cores) == 2:
        notes.append(
            f"Two stairs: with one, a unit door would be more than {max_travel:g} m from the "
            f"stair. The brief requires one stair for this height; the second is a design "
            f"addition for the travel distance."
        )
    return CorridorPlan(
        kind=kind, units=placed, cores=cores, stair_doors=stair_doors, corridor=corridor,
        extra_circulation=extra + links, unassigned=unassigned, corridor_excess_m2=excess,
        rear_facade=bool(rear_rects), n_front=len(street_rects), core_mode=core_mode,
        notes=notes, light_wells=wells,
    )


def _partitions(units, kind: str):
    """Ways of splitting the units into a street row and a rear row."""
    if kind == "single_loaded":
        return [(list(units), [])]
    n = len(units)
    out = []
    for k in range(max(1, n // 2 - 2), min(n - 1, n // 2 + 2) + 1):
        out.append((list(units[:k]), list(units[k:])))         # preference order: first k on the street
    # balanced: largest first, each to the row with less area (street on ties)
    street, rear, a_s, a_r = [], [], 0.0, 0.0
    for u in sorted(units, key=lambda u: -u[2]):
        if a_s <= a_r:
            street.append(u)
            a_s += u[2]
        else:
            rear.append(u)
            a_r += u[2]
    out.append((street, rear))
    return out


def best_corridor_plan(brief: DesignBrief, level: BriefLevel, units, plate: Rect,
                       rear_facade_available: bool, kinds: list[str]):
    """The best arrangement (or None) and a short list of reasons."""
    plans, reasons = corridor_plans(brief, level, units, plate, rear_facade_available, kinds)
    return (plans[0] if plans else None), reasons


def corridor_plans(brief: DesignBrief, level: BriefLevel, units, plate: Rect,
                   rear_facade_available: bool, kinds: list[str]):
    """Every arrangement that fits, best first (kind order, fewest stairs,
    least waste, shortest travel), and a short list of reasons for the rest.
    The generator takes the first in which every flat gets its rooms."""
    found = []
    core_w = _rule(brief, "core", "core_width_m")
    core_d = _rule(brief, "core", "core_depth_m")
    n = len(units)
    reasons = []
    for kind in kinds:
        best, best_key = None, None
        for n_stairs in (1, 2):
            for street, rear in _partitions(units, kind):
                for core_wd in ((core_d, core_w), (core_w, core_d)):   # long side along x first
                    if n_stairs == 2:
                        positions = [("band", "two")]
                    else:
                        positions = [("band", None)] + [("band", i) for i in range(n)]
                        positions += [("slot", ("street", None))]
                        positions += [("slot", ("street", i)) for i in range(len(street) + 1)]
                        if rear:
                            positions += [("slot", ("rear", None))]
                            positions += [("slot", ("rear", i)) for i in range(len(rear) + 1)]
                    for core_mode, pos in positions:
                        try:
                            plan = try_corridor(brief, level, street, rear, kind, core_wd,
                                                core_mode, pos, plate, rear_facade_available)
                        except _Infeasible as e:
                            reasons.append(f"{kind}, {len(street)} unit(s) on the street, "
                                           f"{n_stairs} stair(s), core {core_wd[0]:g} x "
                                           f"{core_wd[1]:g} m ({core_mode}): {e}")
                            continue
                        waste = sum(r.area for r in plan.unassigned) + plan.corridor_excess_m2
                        key = (kinds.index(kind), n_stairs, round(waste, 3),
                               round(max(u.travel_distance_to_stair_m for u in plan.units), 3))
                        found.append((key, len(found), plan))
    if found:
        found.sort(key=lambda t: (t[0], t[1]))
        return [p for _, _, p in found], []
    seen, short = set(), []
    for r in reasons:
        tail = r.split(": ", 1)[-1].split(" m ")[0][:40]
        if tail not in seen:
            seen.add(tail)
            short.append(r)
    return [], short[:6]
