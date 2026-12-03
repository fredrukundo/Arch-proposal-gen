"""
Dar.AI — Architectural Proposal Agent
Room layout, step 2 of the floor-plan generator (Bucket 11, re-designed in
Bucket 16): divides one placed unit block (dar_ai/floorplan_generator.py)
into its rooms.

Rule-based and deterministic, like the block layout. WHICH rooms a unit
contains comes from the brief (`unit_modules[].room_program`); their minimum
sizes come from `rules.room_rules`; partitions use
`walls.interior_wall_thickness_m`. Nothing here changes the unit's outline
or area: rooms + partitions (+ a ventilation shaft) add up to the unit block.

LIGHT AND AIR (Bucket 16, 2026-11-23; Casablanca's Arrete Municipal
Permanent, arts. 31-33, 63, 73 -- rules daylight_openings.* and room_rules.*):
  * every living room, bedroom, main room AND KITCHEN has a window on a
    facade (a light well narrower than court_min_width_m does not count);
  * every bathroom and WC has a window (facade or light well) or shares a
    wall with a ventilation shaft of at least the minimum section;
  * no WC door opens into a kitchen or a habitable room;
  * every room is reachable from the entrance door.
A layout that cannot meet all of these is REJECTED (the unit gets no rooms
and a warning); the floor generator then tries another arrangement or
refuses the floor. Nothing is drawn dark or without a door.

TEMPLATES (Dar.AI design assumptions, delegated by the user; NOT confirmed
by an architect -- the usual Moroccan arrangement: day and night rooms and
the kitchen on the facade, wet rooms grouped on a shaft at the back):

  "apartment" -- entered through the wall opposite the facade. Living room
  full depth at the entrance; night zone in three bands:
      facade band   kitchen (next to the living room) + bedrooms
      hall          hall_min_width_m
      back band     bathroom | shaft | WC (+ a storage cupboard with the spare)
  "apartment_deep" -- same entrance; three bands the full unit width:
      facade band   living room, kitchen, bedrooms
      hall
      back band     entry passage from the door, wet rooms + shaft, storage
  "apartment_through" -- a unit with BOTH facades, entered through a side
  wall: living room + kitchen on one facade / hall across the unit at the
  door / bedrooms + wet rooms on the other facade (wet rooms get windows).
  "studio" -- main room and an open kitchen zone side by side on the
  facade; at the entrance end the entry (behind the kitchen) and the
  bathroom (+ shaft at the far side wall).

A shaft is left out when the wet rooms get windows (the back wall is a
facade or faces a light well). One shaft serves at most two wet rooms (one
on each side), stacked floor to floor. It is reported as room type "shaft"
(not a room: no door, no minimum) and its area is counted inside the flat,
like the partitions. Spare length in the back band of STORAGE_MIN_LEN_M or
more becomes a storage cupboard off the hall ("storage").

WINDOWS: one per room on its outside wall, sized to
min_window_to_floor_area_ratio at window_height_m (kitchens: at least
kitchen_min_window_area_m2), never wider than the wall. Bathrooms and WCs
on an outside wall or a light well get one by the same ratio (an estimated
choice: no size rule exists for a wet-room window beyond the WC's 8 dm2).
`PlacedRoom.vent` says how each room gets air: "facade", "light_well",
"shaft" or None.

DOORS: the entrance sits where the block layout assumed it; every room
(except a studio's open kitchen and the deep layout's entry passage, which
belong to the hall) has a door onto the hall, swinging into the room.
Doors are internal_door_width_m wide (narrower only where the wall is
shorter) and sit DOOR_INSET_M from a corner or centred on the wall.

LOCAL FRAME of a unit: u runs along its facade wall (0 .. width), v runs from
the facade (0) to the back of the unit (depth).
"""

import dataclasses
import math
from dataclasses import dataclass, field

from .design_brief_schemas import DesignBrief
from .floorplan_generator import PlacedUnit, Rect

_EPS = 1e-9
# Generator heuristics for drawing doors (not brief rules).
DOOR_INSET_M = 0.10          # door jamb to the room corner
DOOR_MIN_SIDE_M = 0.05       # wall left each side of a door narrower than the rule
STORAGE_MIN_LEN_M = 0.90     # spare back-band length kept as a storage cupboard (heuristic)

ROOM_LABELS = {
    "living": "Living room",
    "bedroom": "Bedroom",
    "kitchen": "Kitchen",
    "kitchen_open": "Kitchen / entry",
    "bathroom": "Bathroom",
    "toilet": "WC",
    "hall": "Hall",
    "main_room": "Main room",
    "storage": "Storage",
    "shaft": "Shaft",
}
# Rooms that get a window when they touch a facade.
_WINDOWED = ("living", "bedroom", "main_room", "kitchen", "kitchen_open", "bathroom", "toilet")
_WET = ("bathroom", "toilet")
# Rooms that may take their window onto a light well (wet rooms only: a well
# narrower than court_min_width_m may not light a kitchen, art. 31).
_WELL_WINDOWED = _WET


@dataclass(frozen=True)
class PlacedRoom:
    room_type: str
    label: str
    rect: Rect
    # Window on the facade wall: ((x0, y0), (x1, y1)) in plan coordinates.
    window: tuple[tuple[float, float], tuple[float, float]] | None = None
    window_area_m2: float = 0.0
    key: str = ""                        # unique within the unit, e.g. "bedroom#2"
    # For a window onto a LIGHT WELL (not the facade): the (y0, y1) of the
    # wall it crosses. None for a facade window.
    window_through: tuple[float, float] | None = None
    # how the room gets light / air: "facade", "light_well", "shaft" or None
    vent: str | None = None

    @property
    def min_width(self) -> float:
        return min(self.rect.width, self.rect.depth)


@dataclass(frozen=True)
class PlacedDoor:
    kind: str                            # "entrance", "internal" or "opening" (no leaf)
    gap: Rect                            # the opening, through the wall's thickness
    connects: tuple[str, str]            # room keys; "landing" is the common landing
    # the leaf drawn open at 90 degrees: hinge -> tip; None for an opening
    leaf: tuple[tuple[float, float], tuple[float, float]] | None = None
    arc: tuple[tuple[float, float], ...] = ()    # swing, from the leaf tip to the far jamb

    @property
    def width(self) -> float:
        return max(self.gap.width, self.gap.depth) if self.leaf is None else math.dist(*self.leaf)


@dataclass(frozen=True)
class UnitRooms:
    unit_id: str
    template: str | None                 # "apartment", "apartment_deep", "apartment_through",
                                         # "studio" or None (no rooms drawn)
    rooms: list[PlacedRoom] = field(default_factory=list)
    partitions_area_m2: float = 0.0
    warnings: list[str] = field(default_factory=list)
    doors: list[PlacedDoor] = field(default_factory=list)
    # pairs of room keys that are open to each other without a door
    open_connections: list[tuple[str, str]] = field(default_factory=list)
    # where the entrance door was put, in plan coordinates, when the layout
    # moved it along the unit's wall on the circulation (None = not moved)
    door: tuple[float, float] | None = None


class _NoLayout(Exception):
    pass


@dataclass(frozen=True)
class _Frame:
    """Maps a unit's local (u, v) to plan (x, y). v = 0 is the facade wall."""
    rect: Rect
    facade: str                          # "street" (facade at rect.y0) or "rear" (at rect.y1)

    @property
    def width(self) -> float:
        return self.rect.width

    @property
    def depth(self) -> float:
        return self.rect.depth

    def to_plan(self, u0: float, v0: float, u1: float, v1: float) -> Rect:
        x0 = self.rect.x0
        if self.facade == "street":
            return Rect(x0 + u0, self.rect.y0 + v0, x0 + u1, self.rect.y0 + v1)
        return Rect(x0 + u0, self.rect.y1 - v1, x0 + u1, self.rect.y1 - v0)

    def to_local(self, x: float, y: float) -> tuple[float, float]:
        u = x - self.rect.x0
        v = (y - self.rect.y0) if self.facade == "street" else (self.rect.y1 - y)
        return u, v

    def facade_y(self) -> float:
        return self.rect.y0 if self.facade == "street" else self.rect.y1


def _rules(brief: DesignBrief) -> dict[str, float]:
    def get(family: str, name: str):
        value = brief.rules[family][name].value
        if value is None:
            raise _NoLayout(f"rule {family}.{name} has no value yet")
        return value

    rr, do = "room_rules", "daylight_openings"
    return {
        "tp": get("walls", "interior_wall_thickness_m"),
        "ts": get("walls", "unit_separating_wall_thickness_m"),
        "hall": get(rr, "hall_min_width_m"),
        "bed_a": get(rr, "bedroom_min_area_m2"), "bed_w": get(rr, "bedroom_min_width_m"),
        "liv_a": get(rr, "living_min_area_m2"), "liv_w": get(rr, "living_min_width_m"),
        "kit_a": get(rr, "kitchen_min_area_m2"), "kit_w": get(rr, "kitchen_min_width_m"),
        "skit_a": get(rr, "studio_kitchen_min_area_m2"),
        "bath_a": get(rr, "bathroom_min_area_m2"), "bath_w": get(rr, "bathroom_min_width_m"),
        "wc_a": get(rr, "toilet_min_area_m2"), "wc_w": get(rr, "toilet_min_width_m"),
        "main_a": get(rr, "main_room_min_area_m2"), "main_w": get(rr, "main_room_min_width_m"),
        "door": get(rr, "internal_door_width_m"),
        "win_ratio": get(do, "min_window_to_floor_area_ratio"),
        "win_h": get(do, "window_height_m"),
        "kit_win": get(do, "kitchen_min_window_area_m2"),
        "shaft_w": get(do, "ventilation_shaft_min_width_m"),
        "shaft_d": get(do, "ventilation_shaft_min_depth_m"),
        "lit": tuple(get(do, "rooms_requiring_facade_opening")),
        # deepest a living room, bedroom or main room may be from its window
        # wall (Arrete Municipal Permanent art. 63): ratio x top of the window
        "maxd": get(rr, "habitable_room_max_depth_ratio")
                * (get(do, "window_sill_height_m") + get(do, "window_height_m")),
    }


def _room(frame: _Frame, room_type: str, local: tuple[float, float, float, float]) -> PlacedRoom:
    return PlacedRoom(room_type, ROOM_LABELS[room_type], frame.to_plan(*local))


# --- building blocks -------------------------------------------------------------------

def _service_depth(n_bath: int, n_wc: int, r: dict, shaft: bool) -> float:
    """Depth of a band of wet rooms: the widest of their minimum widths (a WC
    of toilet_min_width_m is toilet_min_area / toilet_min_width deep) and,
    with a shaft, the shaft's minimum section."""
    d = [r["bath_w"]] if n_bath else []
    d += [r["wc_a"] / r["wc_w"]] if n_wc else []
    d += [r["shaft_d"]] if shaft else []
    return max(d) if d else 0.0


def _wet_groups(n_bath: int, n_wc: int, r: dict, depth: float, shaft: bool) -> list[list]:
    """Wet rooms as groups that stay together. With a shaft, rooms go in pairs
    on either side of one shaft (bathroom | shaft | WC), so each wet room
    touches a shaft; one shaft serves at most two rooms."""
    wets = ([("bathroom", max(r["bath_w"], r["bath_a"] / depth))] * n_bath
            + [("toilet", max(r["wc_w"], r["wc_a"] / depth))] * n_wc)
    if not shaft:
        return [[w] for w in wets]
    groups = []
    for i in range(0, len(wets), 2):
        g = [wets[i], ("shaft", r["shaft_w"])]
        if i + 1 < len(wets):
            g.append(wets[i + 1])
        groups.append(g)
    return groups


def _length(pieces, tp: float) -> float:
    return sum(l for _, l in pieces) + tp * max(len(pieces) - 1, 0)


def _fill(pieces: list, room: float, tp: float) -> list:
    """Make `pieces` span exactly `room`: spare length of STORAGE_MIN_LEN_M or
    more becomes a storage cupboard; less is added to the first wet room."""
    spare = room - _length(pieces, tp)
    if spare < -_EPS:
        raise _NoLayout("the wet rooms do not fit")
    if not pieces:
        return [("storage", room)] if room >= STORAGE_MIN_LEN_M else []
    if spare >= STORAGE_MIN_LEN_M + tp:
        return pieces + [("storage", spare - tp)]
    out, done = [], False
    for name, length in pieces:
        if not done and name != "shaft":
            out.append((name, length + spare))
            done = True
        else:
            out.append((name, length))
    return out


def _row(frame: _Frame, pieces, start: float, direction: int, v0: float, v1: float, tp: float):
    rooms, u = [], start
    for name, length in pieces:
        if direction > 0:
            rooms.append(_room(frame, name, (u, v0, u + length, v1)))
            u += length + tp
        else:
            rooms.append(_room(frame, name, (u - length, v0, u, v1)))
            u -= length + tp
    return rooms


def _share(mins: list[float], room: float, tp: float) -> list[float]:
    """Widths for rooms side by side that fill `room`, in proportion to their
    minimum widths (never below them)."""
    need = sum(mins) + tp * (len(mins) - 1)
    if need > room + _EPS:
        raise _NoLayout(f"needs {need:.2f} m of facade, the unit has {room:.2f} m")
    k = (room - tp * (len(mins) - 1)) / sum(mins)
    return [m * k for m in mins]


# --- templates -------------------------------------------------------------------------

def _apartment(frame: _Frame, counts: dict[str, int], r: dict, door_u: float,
               shaft: bool) -> list[PlacedRoom]:
    """Day column at the entrance: living room on the facade (no deeper than
    r["maxd"]) and, behind it, the entrance hall. Night zone = kitchen +
    bedrooms on the facade / hall / wet rooms (+ shaft, storage) at the back;
    a facade band deeper than r["maxd"] gives its extra depth to the back band."""
    W, D, tp, hall = frame.width, frame.depth, r["tp"], r["hall"]
    n_bed, n_bath, n_wc = counts.get("bedroom", 0), counts.get("bathroom", 0), counts.get("toilet", 0)
    sd0 = _service_depth(n_bath, n_wc, r, shaft)
    band = min(D - hall - 2 * tp - sd0, r["maxd"])    # depth of the facade band
    sd = D - hall - 2 * tp - band
    if band < max(r["bed_w"], r["kit_w"]) - _EPS:
        raise _NoLayout(f"unit is {D:.2f} m deep: no room for bedrooms, a hall and wet rooms")
    # the living room's depth; an entrance hall takes the rest of the column
    lz = D if D <= r["maxd"] + _EPS else min(r["maxd"], D - hall - tp)
    mins = [max(r["kit_w"], r["kit_a"] / band)] + [max(r["bed_w"], r["bed_a"] / band)] * n_bed
    facade_need = sum(mins) + tp * n_bed
    wets = [p for g in _wet_groups(n_bath, n_wc, r, sd, shaft) for p in g]
    living_need = max(r["liv_w"], r["liv_a"] / lz)
    shared = facade_need * (W - tp) / (facade_need + living_need)
    night = max(facade_need, _length(wets, tp), shared)
    living_w = W - night - tp
    if living_w < living_need - _EPS:
        raise _NoLayout(f"unit is {W:.2f} m wide: the night zone needs {night:.2f} m, leaving "
                        f"{living_w:.2f} m for the living room")
    widths = _share(mins, night, tp)
    service = _fill(wets, night, tp)

    sides = ["left", "right"] if door_u >= W / 2 else ["right", "left"]
    margin = r["door"] / 2
    for night_side in sides:
        n0 = 0.0 if night_side == "left" else W - night
        l0, l1 = (night + tp, W) if night_side == "left" else (0.0, W - night - tp)
        if l0 + margin - _EPS <= door_u <= l1 - margin + _EPS:
            break
    else:
        raise _NoLayout("the entrance door does not fall inside the living room on either side")
    # rooms are laid from the living-room end of the night zone (kitchen first)
    start, direction = (n0 + night, -1) if night_side == "left" else (n0, 1)
    rooms = [_room(frame, "living", (l0, 0.0, l1, lz))]
    names = ["kitchen"] + ["bedroom"] * n_bed
    rooms += _row(frame, list(zip(names, widths)), start, direction, 0.0, band, tp)
    rooms.append(_room(frame, "hall", (n0, band + tp, n0 + night, band + tp + hall)))
    rooms += _row(frame, service, start, direction, band + 2 * tp + hall, D, tp)
    if lz < D - _EPS:                                  # the entrance hall (hall#2)
        rooms.append(_room(frame, "hall", (l0, lz + tp, l1, D)))
    return rooms


def _entry_span(door_u: float, W: float, entry: float) -> tuple[float, float]:
    e0 = min(max(door_u - entry / 2, 0.0), W - entry)
    if e0 < 0.5:                       # within half a metre of a side wall: against it
        e0 = 0.0
    elif W - (e0 + entry) < 0.5:
        e0 = W - entry
    return e0, e0 + entry


def _apartment_deep(frame: _Frame, counts: dict[str, int], r: dict, door_u: float,
                    shaft: bool) -> list[PlacedRoom]:
    """Facade band = living, kitchen, bedrooms (all on the facade) / hall /
    back band = entry passage + wet rooms (+ shaft, storage)."""
    W, D, tp, hall = frame.width, frame.depth, r["tp"], r["hall"]
    n_bed, n_bath, n_wc = counts.get("bedroom", 0), counts.get("bathroom", 0), counts.get("toilet", 0)
    sd0 = _service_depth(n_bath, n_wc, r, shaft)
    fd = min(D - sd0 - hall - 2 * tp, r["maxd"])       # facade band, never deeper than maxd
    sd = D - fd - hall - 2 * tp
    if fd < max(r["bed_w"], r["liv_w"], r["kit_w"]) - _EPS:
        raise _NoLayout(f"unit is {D:.2f} m deep: no room for a facade band, a hall and wet rooms")
    names = ["living", "kitchen"] + ["bedroom"] * n_bed
    mins = ([max(r["liv_w"], r["liv_a"] / fd), max(r["kit_w"], r["kit_a"] / fd)]
            + [max(r["bed_w"], r["bed_a"] / fd)] * n_bed)
    widths = _share(mins, W, tp)
    if door_u >= W / 2:                                # living room at the entrance end
        names, widths = names[::-1], widths[::-1]

    entry = max(hall, r["door"] + 2 * DOOR_INSET_M)
    e0, e1 = _entry_span(door_u, W, entry)
    left_room = e0 - tp if e0 > _EPS else 0.0
    right_room = W - e1 - tp if W - e1 > _EPS else 0.0
    groups = _wet_groups(n_bath, n_wc, r, sd, shaft)
    choice = None
    for mask in range(2 ** len(groups)):
        l_side = [p for i, g in enumerate(groups) if mask >> i & 1 for p in g]
        r_side = [p for i, g in enumerate(groups) if not mask >> i & 1 for p in g]
        if _length(l_side, tp) <= left_room + _EPS and _length(r_side, tp) <= right_room + _EPS:
            choice = (l_side, r_side)
            break
    if choice is None:
        raise _NoLayout(f"unit is {W:.2f} m wide: the wet rooms do not fit beside the entry")
    left = _fill(choice[0], left_room, tp) if left_room > _EPS else []
    right = _fill(choice[1], right_room, tp) if right_room > _EPS else []

    rooms = _row(frame, list(zip(names, widths)), 0.0, 1, 0.0, fd, tp)
    rooms.append(_room(frame, "hall", (0.0, fd + tp, W, fd + tp + hall)))
    v0 = fd + 2 * tp + hall
    rooms.append(_room(frame, "hall", (e0, v0, e1, D)))           # the entry passage
    rooms += _row(frame, left, e0 - tp, -1, v0, D, tp)
    rooms += _row(frame, right, e1 + tp, 1, v0, D, tp)
    return rooms


def _apartment_through(frame: _Frame, counts: dict[str, int], r: dict,
                       door_uv: tuple[float, float]) -> list[PlacedRoom]:
    """A unit with BOTH facades, entered through a side wall: living room and
    kitchen on one facade / hall across the unit at the door / bedrooms and
    wet rooms on the other facade (the wet rooms get windows: no shaft)."""
    W, D, tp = frame.width, frame.depth, r["tp"]
    n_bed, n_bath, n_wc = counts.get("bedroom", 0), counts.get("bathroom", 0), counts.get("toilet", 0)
    hw = max(r["hall"], r["door"] + 2 * DOOR_INSET_M)
    door_u, door_v = door_uv
    a_min, b_min = max(r["liv_w"], r["kit_w"]), max(r["bed_w"], r["bath_w"])
    lo, hi = a_min + tp, D - b_min - tp - hw
    if lo > hi + _EPS:
        raise _NoLayout(f"unit is {D:.2f} m deep: no room for two facade bands and a hall")
    # each facade band is at most maxd deep; the hall between them takes the rest
    h0_max = min(hi, r["maxd"] + tp)
    h1_min = D - tp - r["maxd"]
    found = None
    for h0 in (min(max(door_v - hw / 2, lo), h0_max), lo, h0_max,
               min(max(door_v + r["door"] / 2 + DOOR_INSET_M - hw, lo), h0_max)):
        h1 = max(h0 + hw, h1_min)
        if h1 > D - tp - b_min + _EPS:
            continue
        if h0 + r["door"] / 2 - _EPS <= door_v <= h1 - r["door"] / 2 + _EPS:
            found = (h0, h1)
            break
    if found is None:
        raise _NoLayout("the entrance door does not open into the hall")
    h0, h1 = found
    ad, bd = h0 - tp, D - h1 - tp
    a = _share([max(r["liv_w"], r["liv_a"] / ad), max(r["kit_w"], r["kit_a"] / ad)], W, tp)
    wets = ([("bathroom", max(r["bath_w"], r["bath_a"] / bd))] * n_bath
            + [("toilet", max(r["wc_w"], r["wc_a"] / bd))] * n_wc)
    bed_min = max(r["bed_w"], r["bed_a"] / bd)
    room_for_beds = W - _length(wets, tp) - tp * len(wets)
    beds = _share([bed_min] * n_bed, room_for_beds, tp)
    # the living room at the entrance side
    a_pieces = [("living", a[0]), ("kitchen", a[1])]
    b_pieces = [("bedroom", w) for w in beds] + wets
    if door_u >= W / 2:
        a_pieces, b_pieces = a_pieces[::-1], b_pieces[::-1]
    rooms = _row(frame, a_pieces, 0.0, 1, 0.0, ad, tp)
    rooms.append(_room(frame, "hall", (0.0, h0, W, h1)))
    rooms += _row(frame, b_pieces, 0.0, 1, h1 + tp, D, tp)
    return rooms


def _studio(frame: _Frame, r: dict, door_uv: tuple[float, float], shaft: bool) -> list[PlacedRoom]:
    """Main room and an open kitchen zone side by side on the facade; at the
    entrance end, the entry (behind the kitchen) and the bathroom (+ shaft)."""
    W, D, tp = frame.width, frame.depth, r["tp"]
    door_u, door_v = door_uv
    on_back_wall = abs(door_v - D) < 1e-6
    left = door_u < W / 2                          # kitchen / entry column on the door side
    col = max(r["kit_w"], r["door"] + 2 * DOOR_INSET_M)
    if on_back_wall:                               # the column must contain the door
        reach = (door_u if left else W - door_u) + r["door"] / 2 + DOOR_INSET_M
        col = max(col, reach)
    main_w = W - col - tp
    if main_w < r["main_w"] - _EPS:
        raise _NoLayout(f"unit is {W:.2f} m wide: the main room and the kitchen need "
                        f"{r['main_w'] + tp + col:.2f} m of facade")
    avail = main_w - (tp + r["shaft_w"] if shaft else 0.0)     # bathroom (+ storage) length
    if avail < r["bath_w"] - _EPS:
        raise _NoLayout(f"unit is {W:.2f} m wide: no room for a bathroom beside the entry")
    end = max(r["bath_w"], r["shaft_d"] if shaft else 0.0,
              r["door"] + 2 * DOOR_INSET_M if not on_back_wall else 0.0,
              D - tp - r["maxd"])                      # the main room is at most maxd deep
    bath_need = max(r["bath_w"], r["bath_a"] / end)
    if bath_need > avail + _EPS:
        end = r["bath_a"] / avail
        bath_need = avail
    # spare length beyond the bathroom (and its shaft) becomes a storage
    # cupboard off the main room, rather than an oversized bathroom
    spare = avail - bath_need
    store = spare - tp if spare >= STORAGE_MIN_LEN_M + tp else 0.0
    bath_len = bath_need if store else avail
    md = D - end - tp
    if md < r["main_w"] - _EPS:
        raise _NoLayout(f"unit is {D:.2f} m deep: no room for a main room")
    if not on_back_wall and not (md + tp + r["door"] / 2 - _EPS <= door_v <= D - r["door"] / 2 + _EPS):
        raise _NoLayout("the entrance door does not open into the entry")
    c0, c1 = (0.0, col) if left else (W - col, W)
    m0, m1 = (col + tp, W) if left else (0.0, W - col - tp)
    rooms = [_room(frame, "main_room", (m0, 0.0, m1, md)),
             _room(frame, "kitchen_open", (c0, 0.0, c1, md)),
             _room(frame, "hall", (c0, md + tp, c1, D))]
    # from the entry: bathroom | shaft | storage (to the far side wall)
    pieces = [("bathroom", bath_len)] + ([("shaft", r["shaft_w"])] if shaft else []) \
        + ([("storage", store)] if store else [])
    if left:
        rooms += _row(frame, pieces, m0, 1, md + tp, D, tp)
    else:
        rooms += _row(frame, pieces, m1, -1, md + tp, D, tp)
    return rooms


# --- windows and ventilation -------------------------------------------------------------

def _window_area(room: PlacedRoom, r: dict) -> float:
    need = r["win_ratio"] * room.rect.area
    if room.room_type in ("kitchen", "kitchen_open"):
        need = max(need, r["kit_win"])
    return need


def _with_window(room: PlacedRoom, unit: PlacedUnit, r: dict) -> PlacedRoom:
    """One window where the room sits on an outside wall of the unit (the
    street wall at unit.rect.y0, the rear wall at unit.rect.y1), sized to the
    daylight ratio (kitchens: at least kitchen_min_window_area_m2)."""
    if room.room_type not in _WINDOWED:
        return room
    y = None
    if "street" in unit.facades and abs(room.rect.y0 - unit.rect.y0) < 1e-6:
        y = unit.rect.y0
    elif "rear" in unit.facades and abs(room.rect.y1 - unit.rect.y1) < 1e-6:
        y = unit.rect.y1
    if y is None:
        return _with_well_window(room, unit, r)
    width = min(_window_area(room, r) / r["win_h"], room.rect.width)
    mid = (room.rect.x0 + room.rect.x1) / 2
    return dataclasses.replace(room, window=((mid - width / 2, y), (mid + width / 2, y)),
                               window_area_m2=width * r["win_h"], vent="facade")


def _with_well_window(room: PlacedRoom, unit: PlacedUnit, r: dict) -> PlacedRoom:
    """A window onto a light well for a bathroom or WC on the unit's back wall
    where that wall faces a well (a well narrower than court_min_width_m may
    not light a kitchen: Arrete Municipal Permanent, art. 31)."""
    if room.room_type not in _WELL_WINDOWED or not unit.well_spans:
        return room
    for x0, x1, y in unit.well_spans:
        on_back = abs(room.rect.y1 - y) < 1e-6 or abs(room.rect.y0 - y) < 1e-6
        lo, hi = max(room.rect.x0, x0) + 0.1, min(room.rect.x1, x1) - 0.1
        if not on_back or hi - lo < 0.3:
            continue
        width = min(_window_area(room, r) / r["win_h"], hi - lo)
        mid = (lo + hi) / 2
        through = (y, y + r["ts"]) if abs(room.rect.y1 - y) < 1e-6 else (y - r["ts"], y)
        return dataclasses.replace(
            room, window=((mid - width / 2, y), (mid + width / 2, y)),
            window_area_m2=width * r["win_h"], window_through=through, vent="light_well",
        )
    return room


def _touch(a: Rect, b: Rect, gap: float) -> float:
    """Length of wall shared by two rectangles `gap` apart (0 if none)."""
    xo = min(a.x1, b.x1) - max(a.x0, b.x0)
    yo = min(a.y1, b.y1) - max(a.y0, b.y0)
    if xo > _EPS and abs(max(a.y0, b.y0) - min(a.y1, b.y1) - gap) < 1e-6:
        return xo
    if yo > _EPS and abs(max(a.x0, b.x0) - min(a.x1, b.x1) - gap) < 1e-6:
        return yo
    return 0.0


def _gap_between(a: Rect, b: Rect) -> float:
    """Clear distance between two rectangles facing each other across a wall."""
    return max(a.x0 - b.x1, b.x0 - a.x1, a.y0 - b.y1, b.y0 - a.y1)


def _ventilate(rooms: list[PlacedRoom], r: dict) -> list[PlacedRoom]:
    """A bathroom or WC without a window is ventilated by a shaft it shares a
    wall with (at least the shaft's minimum section along that wall)."""
    shafts = [x for x in rooms if x.room_type == "shaft"]
    out = []
    for room in rooms:
        if room.room_type in _WET and room.vent is None:
            if any(_touch(room.rect, s.rect, r["tp"]) >= min(r["shaft_w"], r["shaft_d"]) - _EPS
                   for s in shafts):
                room = dataclasses.replace(room, vent="shaft")
        out.append(room)
    return out


def _light_and_air_problems(rooms: list[PlacedRoom], r: dict) -> list[str]:
    lit = set(r["lit"]) | ({"kitchen_open"} if "kitchen" in r["lit"] else set())
    out = []
    for room in rooms:
        if room.room_type in lit and room.vent != "facade":
            out.append(f"{room.label} has no window on a facade")
        elif room.room_type in _WET and room.vent is None:
            out.append(f"{room.label} has no window or ventilation shaft")
    return out


# --- doors -------------------------------------------------------------------------------

def _door_between(
    a: Rect, b: Rect, width: float, kind: str, connects: tuple[str, str],
    into: Rect | None, at: tuple[float, float] | None = None, prefer: str = "lo",
) -> PlacedDoor:
    """A door in the wall between two rectangles that face each other.

    `into` is the room the leaf swings into (None = an opening without a
    leaf). `at` asks for the door to be centred on a point (the entrance);
    otherwise it sits DOOR_INSET_M from the `prefer` end ("lo"/"hi") of the
    shared wall, or centred ("center")."""
    x_overlap = (max(a.x0, b.x0), min(a.x1, b.x1))
    y_overlap = (max(a.y0, b.y0), min(a.y1, b.y1))
    if x_overlap[1] - x_overlap[0] > _EPS and y_overlap[1] - y_overlap[0] <= _EPS:
        horizontal_wall = True                      # rooms one above the other
        s0, s1 = x_overlap
        lo, hi = min(a.y1, b.y1), max(a.y0, b.y0)
    elif y_overlap[1] - y_overlap[0] > _EPS and x_overlap[1] - x_overlap[0] <= _EPS:
        horizontal_wall = False                     # rooms side by side
        s0, s1 = y_overlap
        lo, hi = min(a.x1, b.x1), max(a.x0, b.x0)
    else:
        raise _NoLayout(f"no shared wall between {connects[0]} and {connects[1]} for a door")

    available = s1 - s0
    fits = available >= width + 2 * DOOR_INSET_M - _EPS
    w = width if fits else min(width, available - 2 * DOOR_MIN_SIDE_M)
    if w <= 0:
        raise _NoLayout(f"the wall between {connects[0]} and {connects[1]} is too short for a door")
    inset = DOOR_INSET_M if fits else DOOR_MIN_SIDE_M
    if at is not None:
        centre = at[0] if horizontal_wall else at[1]
        o0 = min(max(centre - w / 2, s0 + inset), s1 - inset - w)
    elif prefer == "hi":
        o0 = s1 - inset - w
    elif prefer == "center":
        o0 = (s0 + s1 - w) / 2
    else:
        o0 = s0 + inset

    gap = Rect(o0, lo, o0 + w, hi) if horizontal_wall else Rect(lo, o0, hi, o0 + w)
    if into is None:
        return PlacedDoor(kind, gap, connects)

    into_mid = (into.y0 + into.y1) / 2 if horizontal_wall else (into.x0 + into.x1) / 2
    side = 1.0 if into_mid > hi else -1.0           # which side of the wall the leaf swings to
    base = hi if side > 0 else lo
    hinge = o0 if (o0 - s0) <= (s1 - (o0 + w)) else o0 + w     # hinge at the nearer corner
    direction = 1.0 if hinge == o0 else -1.0

    def point(along: float, across: float) -> tuple[float, float]:
        return (along, across) if horizontal_wall else (across, along)

    arc = tuple(
        point(hinge + direction * w * math.sin(math.radians(t)),
              base + side * w * math.cos(math.radians(t)))
        for t in range(0, 91, 15)
    )
    return PlacedDoor(kind, gap, connects, leaf=(point(hinge, base), arc[0]), arc=arc)


def _place_doors(
    template: str, rooms: list[PlacedRoom], unit: PlacedUnit, landing: Rect, width: float,
    door_xy: tuple[float, float],
) -> tuple[list[PlacedDoor], list[tuple[str, str]]]:
    by_type: dict[str, list[PlacedRoom]] = {}
    for room in rooms:
        by_type.setdefault(room.room_type, []).append(room)
    doors: list[PlacedDoor] = []
    open_connections: list[tuple[str, str]] = []

    def onto_hall(hall: PlacedRoom, skip: tuple[str, ...]) -> None:
        for room in rooms:
            if room.room_type in skip or room.room_type == "shaft":
                continue
            doors.append(_door_between(room.rect, hall.rect, width, "internal",
                                       (hall.key, room.key), into=room.rect, prefer="center"))

    if template == "apartment_deep":
        hall, entry = by_type["hall"][0], by_type["hall"][1]
        doors.append(_door_between(landing, entry.rect, width, "entrance",
                                   ("landing", entry.key), into=entry.rect, at=door_xy))
        doors.append(_door_between(entry.rect, hall.rect, width, "opening",
                                   (hall.key, entry.key), into=None, prefer="center"))
        onto_hall(hall, ("hall",))
    elif template == "apartment_through":
        hall = by_type["hall"][0]
        doors.append(_door_between(landing, hall.rect, width, "entrance",
                                   ("landing", hall.key), into=hall.rect, at=door_xy))
        onto_hall(hall, ("hall",))
    elif template == "apartment":
        living, hall = by_type["living"][0], by_type["hall"][0]
        entry = by_type["hall"][1] if len(by_type["hall"]) > 1 else None
        if entry is None:
            doors.append(_door_between(landing, living.rect, width, "entrance",
                                       ("landing", living.key), into=living.rect, at=door_xy))
            doors.append(_door_between(hall.rect, living.rect, width, "internal",
                                       (hall.key, living.key), into=living.rect, prefer="center"))
        else:
            # entrance hall behind the living room: door into the living room;
            # it opens onto the night hall where they meet, else the living
            # room has the door to the night hall
            doors.append(_door_between(landing, entry.rect, width, "entrance",
                                       ("landing", entry.key), into=entry.rect, at=door_xy))
            doors.append(_door_between(entry.rect, living.rect, width, "internal",
                                       (entry.key, living.key), into=living.rect, prefer="center"))
            if _touch(entry.rect, hall.rect, _gap_between(entry.rect, hall.rect)) >= width + 2 * DOOR_INSET_M - _EPS:
                doors.append(_door_between(entry.rect, hall.rect, width, "opening",
                                           (hall.key, entry.key), into=None, prefer="center"))
            else:
                doors.append(_door_between(hall.rect, living.rect, width, "internal",
                                           (hall.key, living.key), into=living.rect, prefer="center"))
        onto_hall(hall, ("living", "hall"))
    else:   # studio
        entry, nook = by_type["hall"][0], by_type["kitchen_open"][0]
        bath, main = by_type["bathroom"][0], by_type["main_room"][0]
        doors.append(_door_between(landing, entry.rect, width, "entrance",
                                   ("landing", entry.key), into=entry.rect, at=door_xy))
        doors.append(_door_between(bath.rect, entry.rect, width, "internal",
                                   (entry.key, bath.key), into=bath.rect, prefer="center"))
        for store in by_type.get("storage", []):
            doors.append(_door_between(store.rect, main.rect, width, "internal",
                                       (main.key, store.key), into=store.rect, prefer="center"))
        open_connections += [(entry.key, nook.key), (nook.key, main.key)]
    return doors, open_connections


def unreachable_rooms(unit_rooms: "UnitRooms") -> list[str]:
    """Room keys that cannot be reached from the landing through the doors and
    open connections of `unit_rooms` (empty = every room is reachable). A
    ventilation shaft is not a room and is not entered."""
    links: dict[str, set[str]] = {}
    pairs = [d.connects for d in unit_rooms.doors] + list(unit_rooms.open_connections)
    for a, b in pairs:
        links.setdefault(a, set()).add(b)
        links.setdefault(b, set()).add(a)
    seen, queue = {"landing"}, ["landing"]
    while queue:
        for nxt in links.get(queue.pop(), ()):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return [room.key for room in unit_rooms.rooms
            if room.key not in seen and room.room_type != "shaft"]


def _toilet_door_problems(rooms: list[PlacedRoom], doors: list[PlacedDoor],
                          forbidden: tuple[str, ...]) -> list[str]:
    types = {room.key: room.room_type for room in rooms}
    out = []
    for d in doors:
        a, b = d.connects
        for wc, other in ((a, b), (b, a)):
            if types.get(wc) == "toilet" and types.get(other) in forbidden:
                out.append(f"the WC door opens into the {types[other]}")
    return out


# --- entry point -------------------------------------------------------------------------

def layout_unit_rooms(brief: DesignBrief, unit: PlacedUnit, landing: Rect) -> UnitRooms:
    """Divide one placed unit into rooms with doors, or return no rooms and a
    warning. `landing` is the common landing the unit is entered from.

    A layout is accepted only if every room has its entrance, every kitchen,
    living room, bedroom and main room a window on a facade, every bathroom
    and WC a window or a ventilation shaft, every room is reachable and no WC
    door opens into a kitchen or a habitable room."""
    def none(reason: str) -> UnitRooms:
        return UnitRooms(unit.unit_id, None, warnings=[
            f"{unit.unit_id} ({unit.label}): rooms not drawn -- {reason}."
        ])

    module = next((m for m in brief.unit_modules if m.typology_id == unit.typology_id), None)
    if module is None or module.room_program is None:
        return none("the rule set has no room list for this unit type")
    program = module.room_program
    counts = {room.room_type: room.count for room in program.rooms}
    kitchen = next((room for room in program.rooms if room.room_type == "kitchen"), None)

    both_facades = "street" in unit.facades and "rear" in unit.facades
    # the back wall may light the wet rooms: another facade, or a light well
    shaft_options = (False, True) if (both_facades or unit.well_spans) else (True,)
    try:
        r = _rules(brief)
    except _NoLayout as e:
        return none(str(e))
    forbidden = tuple(brief.rules["room_rules"]["toilet_door_forbidden_into"].value or ())
    is_studio = "main_room" in counts
    if is_studio:
        if set(counts) != {"main_room", "kitchen", "bathroom"} or counts["bathroom"] != 1 \
                or kitchen is None or kitchen.enclosed is not False:
            return none("the studio template needs exactly a main room, an open kitchen "
                        "and one bathroom")
    elif "living" in counts:
        if counts.get("living") != 1 or counts.get("bedroom", 0) < 1 \
                or kitchen is None or kitchen.enclosed is not True:
            return none("the apartment template needs one living room, at least one "
                        "bedroom and a separate kitchen")
    else:
        return none("its room list has neither a living room nor a main room")

    # The door point lies on the landing side of the separating wall; bring it
    # onto the unit's own wall. The door may slide along the stretch of wall
    # the unit shares with the circulation (to fall inside the room the
    # template enters through); the generator then re-measures travel.
    door_x = min(max(unit.door[0], unit.rect.x0), unit.rect.x1)
    door_y = min(max(unit.door[1], unit.rect.y0), unit.rect.y1)
    on_horizontal = abs(door_y - unit.rect.y0) < 1e-6 or abs(door_y - unit.rect.y1) < 1e-6
    if on_horizontal:
        c0, c1 = max(landing.x0, unit.rect.x0), min(landing.x1, unit.rect.x1)
    else:
        c0, c1 = max(landing.y0, unit.rect.y0), min(landing.y1, unit.rect.y1)
    m = r["door"] / 2 + DOOR_INSET_M
    along = door_x if on_horizontal else door_y
    points = [along]
    if c1 - c0 >= 2 * m:
        points += [c0 + m, c1 - m, (c0 + c1) / 2]
    door_points = []
    for a in points:
        xy = (a, door_y) if on_horizontal else (door_x, a)
        if all(abs(xy[0] - q[0]) + abs(xy[1] - q[1]) > 0.05 for q in door_points):
            door_points.append(xy)

    frames = [_Frame(unit.rect, "street" if unit.row == "front" else "rear")]
    if both_facades:                   # a through unit may be organised either way round
        frames.append(_Frame(unit.rect, "street" if frames[0].facade == "rear" else "rear"))

    candidates = []          # (template, frame, door point, builder(shaft))
    for frame in frames:
        for xy in door_points:
            du, dv = frame.to_local(*xy)
            on_back_wall = abs(dv - frame.depth) < 1e-6
            if is_studio:
                if on_back_wall or abs(du) < 1e-6 or abs(du - frame.width) < 1e-6:
                    candidates.append(("studio", frame, xy,
                                       lambda s, f=frame, d=(du, dv): _studio(f, r, d, s)))
            elif on_back_wall:
                candidates.append(("apartment", frame, xy,
                                   lambda s, f=frame, d=du: _apartment(f, counts, r, d, s)))
                candidates.append(("apartment_deep", frame, xy,
                                   lambda s, f=frame, d=du: _apartment_deep(f, counts, r, d, s)))
            elif both_facades:
                candidates.append(("apartment_through", frame, xy,
                                   lambda s, f=frame, d=(du, dv): _apartment_through(f, counts, r, d)))
    if not candidates:
        return none("the entrance is on a side wall of a unit with one facade; no "
                    "template enters an apartment that way")
    # templates in order, the assumed door position first
    order = {"studio": 0, "apartment": 0, "apartment_through": 0, "apartment_deep": 1}
    candidates.sort(key=lambda c: order[c[0]])

    failures: list[str] = []
    for template, frame, xy, build in candidates:
        for shaft in ((False,) if template == "apartment_through" else shaft_options):
            try:
                rooms = build(shaft)
            except _NoLayout as e:
                failures.append(f"{template}: {e}")
                continue
            rooms = _ventilate([_with_window(room, unit, r) for room in rooms], r)
            problems = _light_and_air_problems(rooms, r)
            if problems:
                failures.append(f"{template}: {'; '.join(problems)}")
                continue
            numbered, seen = [], {}
            for room in rooms:
                seen[room.room_type] = seen.get(room.room_type, 0) + 1
                numbered.append(dataclasses.replace(room, key=f"{room.room_type}#{seen[room.room_type]}"))
            rooms = numbered
            try:
                doors, open_connections = _place_doors(template, rooms, unit, landing, r["door"], xy)
            except _NoLayout as e:
                failures.append(f"{template}: {e}")
                continue
            partitions = unit.rect.area - sum(room.rect.area for room in rooms)
            moved = None if xy == door_points[0] else xy
            result = UnitRooms(unit.unit_id, template, rooms, partitions, [], doors,
                               open_connections, moved)
            cut_off = unreachable_rooms(result)
            bad_wc = _toilet_door_problems(rooms, doors, forbidden)
            if cut_off or bad_wc:
                failures.append(f"{template}: " + "; ".join(
                    ([f"room(s) {', '.join(cut_off)} cannot be reached"] if cut_off else []) + bad_wc))
                continue
            return dataclasses.replace(result, warnings=_room_warnings(unit, rooms, doors, r))
    seen_f, short = set(), []
    for f in failures:
        if f not in seen_f:
            seen_f.add(f)
            short.append(f)
    return none("; ".join(short[:3]))


def _room_warnings(unit: PlacedUnit, rooms: list[PlacedRoom], doors: list[PlacedDoor],
                   r: dict) -> list[str]:
    warnings = []
    for room in rooms:
        if room.window is not None:
            needed = _window_area(room, r)
            if room.window_area_m2 < needed - 1e-6:
                warnings.append(
                    f"{unit.unit_id} {room.label}: the wall is too short for a window of "
                    f"{needed:.2f} m² ({room.window_area_m2:.2f} m² drawn)."
                )
    shafted = [room.label for room in rooms if room.vent == "shaft"]
    if shafted:
        warnings.append(f"{unit.unit_id} ({unit.label}): {', '.join(shafted)} ventilated by a "
                        f"shaft (min. {r['shaft_w']:g} x {r['shaft_d']:g} m, Arrete Municipal "
                        f"Permanent art. 32), stacked floor to floor.")
    for door in doors:
        if door.kind != "opening" and door.width < r["door"] - 1e-6:
            a, b = door.connects
            warnings.append(
                f"{unit.unit_id}: the door between {a} and {b} is {door.width:.2f} m wide "
                f"(the wall is too short for {r['door']:g} m)."
            )
    return warnings
