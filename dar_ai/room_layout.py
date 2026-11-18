"""
Dar.AI — Architectural Proposal Agent
Room layout, step 2 of the floor-plan generator (Bucket 11): divides one
placed unit block (dar_ai/floorplan_generator.py) into its rooms.

Rule-based and deterministic, like the block layout. WHICH rooms a unit
contains comes from the brief (`unit_modules[].room_program`); their minimum
sizes come from `rules.room_rules`; partitions use
`walls.interior_wall_thickness_m`. Nothing here changes the unit's outline
or area: rooms + partitions always add up to the unit block exactly.

TEMPLATES (Dar.AI design assumptions, 2026-11-11, delegated by the user and
approved in the Bucket 11 plan; NOT confirmed by an architect):

  "apartment" -- a unit with a living room and bedrooms, entered through the
  wall OPPOSITE its facade (street-row units). Two zones side by side:
    * day zone: the living room, full depth, where the entrance door is;
    * night zone, in three bands parallel to the facade:
        facade band   bedrooms side by side
        hall          hall_min_width_m, reaching every room of the zone
        service band  kitchen (next to the living room), bathroom(s), WC(s)
    Spare width is SHARED between the bedrooms and the living room in
    proportion to their minimum widths, so bedrooms are not left at their bare
    minimum beside an oversized living room; the night zone is never narrower
    than its service rooms need. Spare service-band length goes to the kitchen.

  "studio" -- a unit with one main room, entered at the end AWAY from its
  facade (through a side wall or the back wall):
    * main room on the facade, full width;
    * at the entrance end: the bathroom in the corner away from the door, and
      an open kitchen / entry zone on the door side (not a separate room).

  A unit that fits neither template (e.g. an apartment entered through a side
  wall) gets NO rooms and a warning -- nothing is improvised.

WINDOWS: every living room, bedroom and main room gets one window on its
facade wall, sized to min_window_to_floor_area_ratio at window_height_m and
never wider than the room's facade wall. A kitchen or open kitchen zone gets
one too WHEN it sits on an outside wall of the unit (street or rear) -- e.g.
the street end of a street-to-rear studio (added 2026-11-13: without it such
a building had a street facade with no windows). Kitchens in the service
band, and all bathrooms and WCs, have none: no size rule exists for a
bathroom window and none is invented (see the warning the generator adds).

DOORS (Checkpoint B): the entrance door sits where the block layout assumed
it, on the unit's wall to the landing, and opens into the living room (or a
studio's kitchen / entry zone). Every bedroom, kitchen, bathroom and WC has
one door, onto the hall (studio bathroom: onto the entry zone), swinging into
the room; the hall opens onto the living room without a door. Doors are
internal_door_width_m wide (narrower only where the room's wall is shorter)
and sit DOOR_INSET_M from the corner nearest the living room. After placing
them, the generator verifies that every room can be reached from the landing.

Rooms never shrink below a minimum silently: if a template cannot respect
the minimums, the unit gets no rooms and a warning says why.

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

ROOM_LABELS = {
    "living": "Living room",
    "bedroom": "Bedroom",
    "kitchen": "Kitchen",
    "kitchen_open": "Kitchen / entry",
    "bathroom": "Bathroom",
    "toilet": "WC",
    "hall": "Hall",
    "main_room": "Main room",
}
# Rooms that get a window when they touch a facade.
_WINDOWED = ("living", "bedroom", "main_room", "kitchen", "kitchen_open")


@dataclass(frozen=True)
class PlacedRoom:
    room_type: str
    label: str
    rect: Rect
    # Window on the facade wall: ((x0, y0), (x1, y1)) in plan coordinates.
    window: tuple[tuple[float, float], tuple[float, float]] | None = None
    window_area_m2: float = 0.0
    key: str = ""                        # unique within the unit, e.g. "bedroom#2"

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
    template: str | None                 # "apartment", "studio" or None (no rooms drawn)
    rooms: list[PlacedRoom] = field(default_factory=list)
    partitions_area_m2: float = 0.0
    warnings: list[str] = field(default_factory=list)
    doors: list[PlacedDoor] = field(default_factory=list)
    # pairs of room keys that are open to each other without a door
    open_connections: list[tuple[str, str]] = field(default_factory=list)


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

    rr = "room_rules"
    return {
        "tp": get("walls", "interior_wall_thickness_m"),
        "hall": get(rr, "hall_min_width_m"),
        "bed_a": get(rr, "bedroom_min_area_m2"), "bed_w": get(rr, "bedroom_min_width_m"),
        "liv_a": get(rr, "living_min_area_m2"), "liv_w": get(rr, "living_min_width_m"),
        "kit_a": get(rr, "kitchen_min_area_m2"), "kit_w": get(rr, "kitchen_min_width_m"),
        "bath_a": get(rr, "bathroom_min_area_m2"), "bath_w": get(rr, "bathroom_min_width_m"),
        "wc_a": get(rr, "toilet_min_area_m2"), "wc_w": get(rr, "toilet_min_width_m"),
        "main_a": get(rr, "main_room_min_area_m2"), "main_w": get(rr, "main_room_min_width_m"),
        "door": get(rr, "internal_door_width_m"),
        "win_ratio": get("daylight_openings", "min_window_to_floor_area_ratio"),
        "win_h": get("daylight_openings", "window_height_m"),
    }


def _room(frame: _Frame, room_type: str, local: tuple[float, float, float, float]) -> PlacedRoom:
    return PlacedRoom(room_type, ROOM_LABELS[room_type], frame.to_plan(*local))


def _apartment(frame: _Frame, counts: dict[str, int], r: dict, door_u: float) -> list[PlacedRoom]:
    W, D, tp, hall = frame.width, frame.depth, r["tp"], r["hall"]
    n_bed, n_bath, n_wc = counts.get("bedroom", 0), counts.get("bathroom", 0), counts.get("toilet", 0)

    service = max(r["kit_w"], r["bath_w"] if n_bath else 0.0, (r["wc_a"] / r["wc_w"]) if n_wc else 0.0)
    band = D - hall - 2 * tp - service                 # depth of the bedroom band
    if band < r["bed_w"] - _EPS:
        raise _NoLayout(f"unit is {D:.2f} m deep: no room for bedrooms, a hall and a service band")

    bed_min = max(r["bed_w"], r["bed_a"] / band)
    wc_len = max(r["wc_w"], r["wc_a"] / service)
    bath_len = max(r["bath_w"], r["bath_a"] / service)
    kit_len = max(r["kit_w"], r["kit_a"] / service)
    beds_need = n_bed * bed_min + tp * (n_bed - 1)
    service_need = kit_len + n_bath * bath_len + n_wc * wc_len + tp * (n_bath + n_wc)
    living_need = max(r["liv_w"], r["liv_a"] / D)
    # share the width between bedrooms and living room in proportion to their
    # minimum widths; never less than what the service rooms need
    shared = beds_need * (W - tp) / (beds_need + living_need)
    night = max(beds_need, service_need, shared)
    living_w = W - night - tp
    if living_w < living_need - _EPS:
        raise _NoLayout(
            f"unit is {W:.2f} m wide: the night zone needs {night:.2f} m, leaving "
            f"{living_w:.2f} m for the living room"
        )
    bed_w = (night - tp * (n_bed - 1)) / n_bed
    kit_len += night - service_need                    # spare service length -> kitchen

    # the living room takes the end where the entrance door is
    sides = ["left", "right"] if door_u >= W / 2 else ["right", "left"]
    margin = r["door"] / 2
    for night_side in sides:
        n0 = 0.0 if night_side == "left" else W - night
        l0, l1 = (night + tp, W) if night_side == "left" else (0.0, W - night - tp)
        if l0 + margin - _EPS <= door_u <= l1 - margin + _EPS:
            break
    else:
        raise _NoLayout("the entrance door does not fall inside the living room on either side")

    rooms = [_room(frame, "living", (l0, 0.0, l1, D))]
    for i in range(n_bed):
        u = n0 + i * (bed_w + tp)
        rooms.append(_room(frame, "bedroom", (u, 0.0, u + bed_w, band)))
    rooms.append(_room(frame, "hall", (n0, band + tp, n0 + night, band + tp + hall)))

    v0 = band + 2 * tp + hall
    pieces = [("kitchen", kit_len)] + [("bathroom", bath_len)] * n_bath + [("toilet", wc_len)] * n_wc
    if night_side == "left":                           # kitchen at the living-room end
        u = n0 + night
        for room_type, length in pieces:
            rooms.append(_room(frame, room_type, (u - length, v0, u, D)))
            u -= length + tp
    else:
        u = n0
        for room_type, length in pieces:
            rooms.append(_room(frame, room_type, (u, v0, u + length, D)))
            u += length + tp
    return rooms


def _studio(frame: _Frame, r: dict, door_uv: tuple[float, float]) -> list[PlacedRoom]:
    W, D, tp = frame.width, frame.depth, r["tp"]
    end = max(r["bath_w"], r["kit_w"])                 # depth of the entrance-end zone
    bath_len = max(r["bath_w"], r["bath_a"] / end)
    nook_w = W - bath_len - tp
    if nook_w < r["kit_w"] - _EPS:
        raise _NoLayout(f"unit is {W:.2f} m wide: no room for a bathroom and a kitchen/entry zone")
    main_depth = D - end - tp
    if main_depth <= 0:
        raise _NoLayout(f"unit is {D:.2f} m deep: no room for a main room")

    door_u, door_v = door_uv
    nook_v0 = main_depth                                # the open zone includes the partition line
    on_back_wall = abs(door_v - D) < 1e-6
    if on_back_wall:
        door_on_right = door_u >= W / 2
    else:
        door_on_right = door_u >= W / 2
        margin = r["door"] / 2
        if not (nook_v0 + margin - _EPS <= door_v <= D - margin + _EPS):
            raise _NoLayout("the entrance door does not open into the kitchen/entry zone")

    if door_on_right:
        bath = (0.0, D - end, bath_len, D)
        nook = (bath_len + tp, nook_v0, W, D)
    else:
        bath = (W - bath_len, D - end, W, D)
        nook = (0.0, nook_v0, W - bath_len - tp, D)
    if on_back_wall and not (nook[0] + r["door"] / 2 - _EPS <= door_u <= nook[2] - r["door"] / 2 + _EPS):
        raise _NoLayout("the entrance door does not open into the kitchen/entry zone")

    return [
        _room(frame, "main_room", (0.0, 0.0, W, main_depth)),
        _room(frame, "kitchen_open", nook),
        _room(frame, "bathroom", bath),
    ]


def _with_window(room: PlacedRoom, unit: PlacedUnit, r: dict) -> PlacedRoom:
    """One window where the room sits on an outside wall of the unit (the
    street wall at unit.rect.y0, the rear wall at unit.rect.y1), sized to the
    daylight ratio."""
    if room.room_type not in _WINDOWED:
        return room
    y = None
    if "street" in unit.facades and abs(room.rect.y0 - unit.rect.y0) < 1e-6:
        y = unit.rect.y0
    elif "rear" in unit.facades and abs(room.rect.y1 - unit.rect.y1) < 1e-6:
        y = unit.rect.y1
    if y is None:
        return room
    wanted = r["win_ratio"] * room.rect.area / r["win_h"]
    width = min(wanted, room.rect.width)
    mid = (room.rect.x0 + room.rect.x1) / 2
    return PlacedRoom(
        room.room_type, room.label, room.rect,
        window=((mid - width / 2, y), (mid + width / 2, y)),
        window_area_m2=width * r["win_h"],
    )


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
    w = width if fits else available - 2 * DOOR_MIN_SIDE_M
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
    template: str, rooms: list[PlacedRoom], unit: PlacedUnit, landing: Rect, width: float
) -> tuple[list[PlacedDoor], list[tuple[str, str]]]:
    by_type: dict[str, list[PlacedRoom]] = {}
    for room in rooms:
        by_type.setdefault(room.room_type, []).append(room)
    doors: list[PlacedDoor] = []
    open_connections: list[tuple[str, str]] = []

    if template == "apartment":
        living, hall = by_type["living"][0], by_type["hall"][0]
        doors.append(_door_between(landing, living.rect, width, "entrance",
                                   ("landing", living.key), into=living.rect, at=unit.door))
        doors.append(_door_between(hall.rect, living.rect, width, "opening",
                                   (hall.key, living.key), into=None, prefer="center"))
        living_mid = (living.rect.x0 + living.rect.x1) / 2
        for room in rooms:
            if room.room_type in ("living", "hall"):
                continue
            room_mid = (room.rect.x0 + room.rect.x1) / 2
            doors.append(_door_between(
                room.rect, hall.rect, width, "internal", (hall.key, room.key), into=room.rect,
                prefer="hi" if living_mid > room_mid else "lo",
            ))
    else:   # studio
        nook, bath, main = by_type["kitchen_open"][0], by_type["bathroom"][0], by_type["main_room"][0]
        doors.append(_door_between(landing, nook.rect, width, "entrance",
                                   ("landing", nook.key), into=nook.rect, at=unit.door))
        doors.append(_door_between(bath.rect, nook.rect, width, "internal",
                                   (nook.key, bath.key), into=bath.rect, prefer="center"))
        open_connections.append((nook.key, main.key))
    return doors, open_connections


def unreachable_rooms(unit_rooms: "UnitRooms") -> list[str]:
    """Room keys that cannot be reached from the landing through the doors and
    open connections of `unit_rooms` (empty = every room is reachable)."""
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
    return [room.key for room in unit_rooms.rooms if room.key not in seen]


def layout_unit_rooms(brief: DesignBrief, unit: PlacedUnit, landing: Rect) -> UnitRooms:
    """Divide one placed unit into rooms with doors, or return no rooms and a
    warning. `landing` is the common landing the unit is entered from."""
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

    # facade the rooms are organised on: the street for street-row units, the
    # rear for units behind the landing and for street-to-rear units
    frame = _Frame(unit.rect, "street" if unit.row == "front" else "rear")
    # The door point lies on the landing side of the separating wall; bring it
    # onto the unit's own wall before reading where it is.
    door_x = min(max(unit.door[0], unit.rect.x0), unit.rect.x1)
    door_y = min(max(unit.door[1], unit.rect.y0), unit.rect.y1)
    door_u, door_v = frame.to_local(door_x, door_y)

    try:
        r = _rules(brief)
        if "main_room" in counts:
            if set(counts) != {"main_room", "kitchen", "bathroom"} or counts["bathroom"] != 1 \
                    or kitchen is None or kitchen.enclosed is not False:
                return none("the studio template needs exactly a main room, an open kitchen "
                            "and one bathroom")
            rooms, template = _studio(frame, r, (door_u, door_v)), "studio"
        elif "living" in counts:
            if counts.get("living") != 1 or counts.get("bedroom", 0) < 1 \
                    or kitchen is None or kitchen.enclosed is not True:
                return none("the apartment template needs one living room, at least one "
                            "bedroom and a separate kitchen")
            if abs(door_v - frame.depth) > 1e-6:
                return none("the apartment template needs the entrance on the wall opposite "
                            "the facade; this unit is entered through a side wall")
            rooms, template = _apartment(frame, counts, r, door_u), "apartment"
        else:
            return none("its room list has neither a living room nor a main room")
    except _NoLayout as e:
        return none(str(e))

    rooms = [_with_window(room, unit, r) for room in rooms]
    numbered: list[PlacedRoom] = []
    seen: dict[str, int] = {}
    for room in rooms:
        seen[room.room_type] = seen.get(room.room_type, 0) + 1
        numbered.append(dataclasses.replace(room, key=f"{room.room_type}#{seen[room.room_type]}"))
    rooms = numbered
    try:
        doors, open_connections = _place_doors(template, rooms, unit, landing, r["door"])
    except _NoLayout as e:
        return none(str(e))
    warnings: list[str] = []
    for room in rooms:
        if room.window is not None:
            needed = r["win_ratio"] * room.rect.area
            if room.window_area_m2 < needed - 1e-6:
                warnings.append(
                    f"{unit.unit_id} {room.label}: the facade wall is too short for a window of "
                    f"{needed:.2f} m² ({room.window_area_m2:.2f} m² drawn)."
                )
    internal = [room.label for room in rooms if room.room_type in ("kitchen", "bathroom", "toilet")
                and room.window is None]
    if internal:
        warnings.append(
            f"{unit.unit_id} ({unit.label}): no window in {', '.join(internal)} -- a "
            f"ventilation shaft or mechanical ventilation is needed."
        )
    partitions = unit.rect.area - sum(room.rect.area for room in rooms)
    result = UnitRooms(unit.unit_id, template, rooms, partitions, warnings, doors, open_connections)
    cut_off = unreachable_rooms(result)
    if cut_off:
        return none(f"room(s) {', '.join(cut_off)} could not be reached from the entrance")
    for door in doors:
        if door.kind != "opening" and door.width < r["door"] - 1e-6:
            a, b = door.connects
            warnings.append(
                f"{unit.unit_id}: the door between {a} and {b} is {door.width:.2f} m wide "
                f"(the wall is too short for {r['door']:g} m)."
            )
    return result
