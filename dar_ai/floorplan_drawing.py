"""
Dar.AI — Architectural Proposal Agent
Drawing of a generated block floor plan (dar_ai/floorplan_generator.py).

PRESENTATION ONLY: every shape, label and number comes from a FloorLayout.
Two outputs from the SAME list of shapes, so they cannot disagree:

  * render_floor_plan_svg()  -- a standalone SVG, drawn in Python (stdlib).
  * build_rhino_job()        -- the shapes and texts handed to Rhino
                                (rhino/draw_plan.py), which only draws them.

Plan coordinates: x along the street, y from the street (0) to the rear,
in metres. In the SVG the street is at the BOTTOM of the sheet.
"""

import textwrap
from dataclasses import dataclass
from html import escape

from .floorplan_generator import FloorLayout, Rect

GREEN = "#0c4a2c"


@dataclass(frozen=True)
class PlanShape:
    # "plate", "unit" (a unit drawn as one block), "unit_frame" (a unit whose
    # rooms are drawn: its outline, filled as partitions), "room", "shaft"
    # (a ventilation shaft inside a unit, drawn crossed), "core", "landing",
    # "unassigned"
    kind: str
    rect: Rect
    lines: tuple[str, ...]    # label lines, top to bottom


@dataclass(frozen=True)
class PlanWindow:
    """A window on a facade wall: the wall segment it occupies, as a rectangle
    through the wall's thickness."""
    rect: Rect


@dataclass(frozen=True)
class PlanDoor:
    x: float
    y: float
    kind: str                 # "unit" or "stair"


def plan_shapes(layout: FloorLayout) -> list[PlanShape]:
    """Everything to draw for one placed floor, with its label text."""
    if not layout.placed:
        return [PlanShape("plate", layout.plate, ())]
    shapes = [PlanShape("plate", layout.plate, ())]
    uses = {i: label for i, label, _ in layout.leftover_uses}
    for i, r in enumerate(layout.unassigned):
        name = uses.get(i, "Unassigned")
        if r.width < 2.0:                         # narrow: two short lines
            lines = (name, f"{r.area:.2f} m²")
        elif r.depth < 1.5:                       # shallow: one line
            lines = (f"{name} {r.area:.2f} m²",)
        elif name == "Unassigned":
            lines = ("Unassigned", "common area", f"{r.area:.2f} m²")
        else:
            lines = (name, f"{r.area:.2f} m²")
        shapes.append(PlanShape("unassigned", r, lines))
    name = "Landing" if layout.circulation_kind == "point_access" else "Corridor"
    shapes.append(PlanShape(
        "landing", layout.landing,
        (f"{name}  {layout.landing.width:.2f} × {layout.landing.depth:.2f} m",),
    ))
    for r in layout.circulation_extra:
        shapes.append(PlanShape("landing", r, ()))
    for o in layout.options:                # drawn over its unassigned area
        shapes.append(PlanShape("option", o.unit.rect, ()))
        biggest = max(o.rooms.rooms, key=lambda room: room.rect.area)
        for room in o.rooms.rooms:
            lines = (room.label, f"{room.rect.area:.2f} m²")
            if room is biggest:
                lines = ("OPTION — not in the program", f"+1 {o.label} — {o.area_m2:.2f} m²",
                         "") + lines
            shapes.append(PlanShape("option_room", room.rect, lines))
    for r in layout.light_wells:
        lines = (("Light well", f"{r.area:.2f} m²") if r.width >= 2.0
                 else ("Light", "well"))
        shapes.append(PlanShape("light_well", r, lines))
    for core in [layout.core] + list(layout.extra_cores):
        shapes.append(PlanShape(
            "core", core, ("Stair", f"{core.width:.2f} ×", f"{core.depth:.2f} m"),
        ))
    for u in layout.units:
        unit_rooms = layout.rooms.get(u.unit_id)
        if unit_rooms is None or not unit_rooms.rooms:
            shapes.append(PlanShape("unit", u.rect, (
                u.label, f"{u.rect.area:.2f} m²",
                f"{u.rect.width:.2f} × {u.rect.depth:.2f} m", u.unit_id,
            )))
            continue
        shapes.append(PlanShape("unit_frame", u.rect, ()))
        biggest = max(unit_rooms.rooms, key=lambda room: room.rect.area)
        for room in unit_rooms.rooms:
            if room.room_type == "shaft":
                shapes.append(PlanShape("shaft", room.rect, ()))
                continue
            lines = (room.label, f"{room.rect.area:.2f} m²")
            if room is biggest:       # the unit's caption sits in its largest room
                lines = (f"{u.label} — {u.rect.area:.2f} m²", u.unit_id, "") + lines
            shapes.append(PlanShape("room", room.rect, lines))
    return shapes


def plan_windows(layout: FloorLayout) -> list[PlanWindow]:
    """Windows as rectangles through the outer wall they sit in."""
    windows = []
    plate = layout.plate
    all_rooms = list(layout.rooms.values()) + [o.rooms for o in layout.options]
    for unit_rooms in all_rooms:
        for room in unit_rooms.rooms:
            if room.window is None:
                continue
            (x0, y), (x1, _) = room.window
            if getattr(room, "window_through", None):   # onto a light well
                y0, y1 = room.window_through
                windows.append(PlanWindow(Rect(x0, y0, x1, y1)))
            elif y < plate.depth / 2:        # street wall: from the plate edge to the room
                windows.append(PlanWindow(Rect(x0, plate.y0, x1, y)))
            else:                            # rear wall
                windows.append(PlanWindow(Rect(x0, y, x1, plate.y1)))
    return windows


def plan_doors(layout: FloorLayout) -> list[PlanDoor]:
    """Door MARKERS (dots): the stair door, and the assumed entrance of any
    unit whose rooms -- and therefore real doors -- were not drawn."""
    if not layout.placed:
        return []
    doors = [
        PlanDoor(u.door[0], u.door[1], "unit") for u in layout.units
        if not (layout.rooms.get(u.unit_id) and layout.rooms[u.unit_id].doors)
    ]
    if not layout.common_doors:          # stair doors are drawn as real doors when known
        for sx, sy in [layout.stair_door] + list(layout.extra_stair_doors):
            doors.append(PlanDoor(sx, sy, "stair"))
    return doors


def plan_door_symbols(layout: FloorLayout) -> list:
    """Every drawn door (dar_ai.room_layout.PlacedDoor) on the floor: the
    flats' doors and the common parts' doors (stairs, unassigned areas)."""
    doors = [door for unit_rooms in layout.rooms.values() for door in unit_rooms.doors]
    # an option's own entrance replaces the common door into the area it occupies
    hosted = {f"unassigned#{o.host_index + 1}" for o in layout.options}
    doors += [d for d in layout.common_doors if d.connects[1] not in hosted]
    for o in layout.options:
        doors += list(o.rooms.doors)
    return doors


# Dimension chains sit outside the plate, in plan metres.
_DIM_INNER_M = 0.55     # chain of room / wall sizes
_DIM_OUTER_M = 1.25     # overall size
_DIM_TICK_M = 0.12
_DIM_MIN_LABEL_M = 0.6  # shorter segments (walls) get a tick but no number


def plan_dimensions(layout: FloorLayout):
    """Dimension chains around the plan. Returns (lines, labels):
    lines  = [(x0, y0, x1, y1)] in plan metres;
    labels = [(text, x, y, vertical)] -- the number sits on its chain line."""
    if not layout.placed:
        return [], []
    plate = layout.plate
    rects = [s.rect for s in plan_shapes(layout) if s.kind not in ("plate", "unit_frame")]
    lines: list[tuple[float, float, float, float]] = []
    labels: list[tuple[str, float, float, bool]] = []
    tol = 1e-6

    def chain(points, fixed: float, horizontal: bool) -> None:
        pts = sorted({round(p, 3) for p in points})
        a, b = pts[0], pts[-1]
        lines.append((a, fixed, b, fixed) if horizontal else (fixed, a, fixed, b))
        for p in pts:
            lines.append((p, fixed - _DIM_TICK_M, p, fixed + _DIM_TICK_M) if horizontal
                         else (fixed - _DIM_TICK_M, p, fixed + _DIM_TICK_M, p))
        for p, q in zip(pts, pts[1:]):
            if q - p >= _DIM_MIN_LABEL_M - tol:
                mid = (p + q) / 2
                labels.append((f"{q - p:.2f}", mid, fixed, False) if horizontal
                              else (f"{q - p:.2f}", fixed, mid, True))

    y_lo, y_hi = min(r.y0 for r in rects), max(r.y1 for r in rects)
    x_lo, x_hi = min(r.x0 for r in rects), max(r.x1 for r in rects)
    ends_x, ends_y = [plate.x0, plate.x1], [plate.y0, plate.y1]
    street = [c for r in rects if abs(r.y0 - y_lo) < tol for c in (r.x0, r.x1)]
    rear = [c for r in rects if abs(r.y1 - y_hi) < tol for c in (r.x0, r.x1)]
    left = [c for r in rects if abs(r.x0 - x_lo) < tol for c in (r.y0, r.y1)]
    right = [c for r in rects if abs(r.x1 - x_hi) < tol for c in (r.y0, r.y1)]
    chain(ends_x + street, plate.y0 - _DIM_INNER_M, True)
    chain(ends_x, plate.y0 - _DIM_OUTER_M, True)
    chain(ends_x + rear, plate.y1 + _DIM_INNER_M, True)
    chain(ends_y + left, plate.x0 - _DIM_INNER_M, False)
    chain(ends_y, plate.x0 - _DIM_OUTER_M, False)
    chain(ends_y + right, plate.x1 + _DIM_INNER_M, False)
    return lines, labels


def schedule_rows(layout: FloorLayout) -> list[tuple[str, str]]:
    names = [
        ("floor_plate_m2", "Floor plate"),
        ("units_net_m2", "Units (net)"),
        ("stair_core_m2", "Stair core"),
        ("landing_m2", "Landing / corridor"),
        ("unassigned_common_area_m2", "Other spaces (storage, shafts, unassigned)"),
        ("light_wells_m2", "Light wells (open to the sky)"),
        ("walls_m2", "Walls"),
    ]
    return [(label, f"{layout.area_schedule[key]:.2f}") for key, label in names
            if key in layout.area_schedule]


# --- SVG -------------------------------------------------------------------------

_FILL = {"unit": "#ffffff", "room": "#ffffff", "unit_frame": "#7fa08a", "core": "#dfe7e1",
         "landing": "#eef3ef", "unassigned": "#fbf6e3", "light_well": "#dcebf7",
         "option": "#a9c0a0", "option_room": "#f6faf2", "shaft": "#e4e4e4"}
_WINDOW = "#2f86d0"
_SCALE = 40.0          # px per metre
_MARGIN = 110.0        # left/right: dimension chains + side labels
_DIM = "#55635b"


def plan_margins_m() -> float:
    """Space to leave around the plate, in plan metres, for the dimension
    chains and the STREET / REAR / side labels drawn by plan_svg_elements."""
    return 2.4


def plan_svg_elements(layout: FloorLayout, X, Y, scale: float) -> list[str]:
    """The plan itself as SVG elements: walls, rooms, labels, windows, doors,
    dimension chains and orientation labels.

    `X` / `Y` map plan metres to sheet pixels and `scale` is pixels per metre.
    Used by render_floor_plan_svg() and by the proposal sheet
    (dar_ai/proposal_sheet.py), so the plan is drawn by ONE piece of code
    wherever it appears. Text sizes follow the scale (designed at 40 px/m)."""
    plate = layout.plate
    k = scale / 40.0
    out: list[str] = []

    def rect(r: Rect, **attrs) -> str:
        a = " ".join(f'{key.replace("_", "-")}="{v}"' for key, v in attrs.items())
        return (f'<rect x="{X(r.x0):.1f}" y="{Y(r.y1):.1f}" width="{r.width * scale:.1f}" '
                f'height="{r.depth * scale:.1f}" {a}/>')

    # walls: the plate filled solid; every net area is then drawn over it
    out.append(rect(plate, fill=GREEN if layout.placed else "#f3f3f3", stroke=GREEN, stroke_width=1))
    for s in plan_shapes(layout):
        if s.kind == "plate":
            continue
        extra = ({"stroke_dasharray": "6 4"} if s.kind in ("unassigned", "option", "option_room")
                 else {})
        out.append(rect(s.rect, fill=_FILL[s.kind], stroke=GREEN, stroke_width=0.6, **extra))
        if s.kind == "shaft":  # a ventilation shaft: crossed, as on architects' plans
            for (ax, ay), (bx, by) in (((s.rect.x0, s.rect.y0), (s.rect.x1, s.rect.y1)),
                                       ((s.rect.x0, s.rect.y1), (s.rect.x1, s.rect.y0))):
                out.append(f'<line x1="{X(ax):.1f}" y1="{Y(ay):.1f}" x2="{X(bx):.1f}" '
                           f'y2="{Y(by):.1f}" stroke="{GREEN}" stroke-width="0.6"/>')
        if s.kind == "core":   # symbolic treads only -- flights are not designed yet
            n = 8
            for i in range(1, n):
                y = s.rect.y0 + s.rect.depth * i / n
                out.append(f'<line x1="{X(s.rect.x0):.1f}" y1="{Y(y):.1f}" x2="{X(s.rect.x1):.1f}" '
                           f'y2="{Y(y):.1f}" stroke="{GREEN}" stroke-width="0.4" opacity="0.5"/>')
        cx, cy = X((s.rect.x0 + s.rect.x1) / 2), Y((s.rect.y0 + s.rect.y1) / 2)
        size = 13 if s.kind == "unit" else 10
        if s.kind in ("room", "unassigned", "option_room") and s.rect.width * 40.0 < 70:
            size = 8                                   # narrow rooms (WC) and slivers
        size *= k
        captioned = s.kind in ("room", "option_room") and len(s.lines) > 2
        start = cy - (len(s.lines) - 1) * (size + 3 * k) / 2
        for i, line in enumerate(s.lines):
            weight = ' font-weight="bold"' if ((s.kind == "unit" or captioned) and i == 0) else ""
            out.append(f'<text x="{cx:.1f}" y="{start + i * (size + 3 * k) + size / 3:.1f}" '
                       f'font-size="{size:g}" text-anchor="middle" fill="{GREEN}"{weight}>'
                       f'{escape(line)}</text>')
    for w in plan_windows(layout):
        out.append(rect(w.rect, fill="#ffffff", stroke=_WINDOW, stroke_width=1.6))
        mid = (w.rect.y0 + w.rect.y1) / 2
        out.append(f'<line x1="{X(w.rect.x0):.1f}" y1="{Y(mid):.1f}" x2="{X(w.rect.x1):.1f}" '
                   f'y2="{Y(mid):.1f}" stroke="{_WINDOW}" stroke-width="1.6"/>')
    for door in plan_door_symbols(layout):
        out.append(rect(door.gap, fill="#ffffff", stroke="none"))       # the opening
        if door.leaf is not None:
            (hx, hy), (tx, ty) = door.leaf
            out.append(f'<line x1="{X(hx):.1f}" y1="{Y(hy):.1f}" x2="{X(tx):.1f}" y2="{Y(ty):.1f}" '
                       f'stroke="{GREEN}" stroke-width="1.2"/>')
            path = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in door.arc)
            out.append(f'<polyline points="{path}" fill="none" stroke="{GREEN}" '
                       f'stroke-width="0.6" stroke-dasharray="2 2"/>')
    for d in plan_doors(layout):
        colour = "#c0392b" if d.kind == "unit" else GREEN
        out.append(f'<circle cx="{X(d.x):.1f}" cy="{Y(d.y):.1f}" r="{4 * k:g}" fill="{colour}"/>')

    dim_lines, dim_labels = plan_dimensions(layout)
    for x0, y0, x1, y1 in dim_lines:
        out.append(f'<line x1="{X(x0):.1f}" y1="{Y(y0):.1f}" x2="{X(x1):.1f}" y2="{Y(y1):.1f}" '
                   f'stroke="{_DIM}" stroke-width="0.6"/>')
    for text, x, y, vertical in dim_labels:
        px, py = X(x), Y(y)
        if vertical:
            out.append(f'<text x="{px - 4 * k:.1f}" y="{py:.1f}" font-size="{9 * k:g}" '
                       f'text-anchor="middle" fill="{_DIM}" '
                       f'transform="rotate(-90 {px - 4 * k:.1f} {py:.1f})">{text}</text>')
        else:
            out.append(f'<text x="{px:.1f}" y="{py - 4 * k:.1f}" font-size="{9 * k:g}" '
                       f'text-anchor="middle" fill="{_DIM}">{text}</text>')

    mid_x = X(plate.width / 2)
    if not layout.placed:
        out.append(f'<text x="{mid_x:.1f}" y="{Y(plate.depth / 2):.1f}" font-size="{16 * k:g}" '
                   f'text-anchor="middle" fill="#c0392b">NOT PLACED — see notes</text>')

    # orientation labels, outside the dimension chains
    out.append(f'<text x="{mid_x:.1f}" y="{Y(plate.depth) - 48 * k:.1f}" font-size="{12 * k:g}" '
               f'text-anchor="middle" fill="#55635b">REAR'
               f'{"" if layout.rear_facade else " (no setback: blind)"}</text>')
    out.append(f'<text x="{mid_x:.1f}" y="{Y(0) + 82 * k:.1f}" font-size="{13 * k:g}" '
               f'text-anchor="middle" fill="{GREEN}" font-weight="bold">STREET</text>')
    ly = (Y(0) + Y(plate.depth)) / 2
    for lx in (X(0) - 78 * k, X(plate.width) + 52 * k):
        out.append(f'<text x="{lx:.1f}" y="{ly:.1f}" font-size="{12 * k:g}" text-anchor="middle" '
                   f'fill="#55635b" transform="rotate(-90 {lx:.1f} {ly:.1f})">blind side wall</text>')
    return out


def render_floor_plan_svg(
    layout: FloorLayout, title: str, status_lines: list[str] | None = None
) -> str:
    """Standalone SVG of one floor. `status_lines` are printed under the title
    (e.g. the QC result and the data-trust caveats)."""
    plate = layout.plate
    status_lines = status_lines or []
    plan_w, plan_h = plate.width * _SCALE, plate.depth * _SCALE
    top = 100 + 18 * len(status_lines) + 85      # title, status lines, rear chain + label
    rows = schedule_rows(layout)
    raw_notes = layout.warnings if layout.placed else ["Nothing was drawn:"] + layout.unplaced_reasons
    wrap_at = max(int((max(plan_w + 2 * _MARGIN, 900) - 2 * _MARGIN) / 5.3), 60)
    notes = [
        ("• " if i == 0 else "   ") + part
        for note in raw_notes
        for i, part in enumerate(textwrap.wrap(note, wrap_at) or [""])
    ]
    sheet_w = max(plan_w + 2 * _MARGIN, 900)
    sheet_h = top + plan_h + 150 + 18 * (len(rows) + 2) + 16 * (len(notes) + 1) + 30

    def X(x: float) -> float:
        return _MARGIN + x * _SCALE

    def Y(y: float) -> float:              # street (y = 0) at the bottom
        return top + (plate.depth - y) * _SCALE

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{sheet_w:.0f}" height="{sheet_h:.0f}" '
        f'viewBox="0 0 {sheet_w:.0f} {sheet_h:.0f}" font-family="Arial, Helvetica, sans-serif">',
        f'<rect width="{sheet_w:.0f}" height="{sheet_h:.0f}" fill="#ffffff"/>',
        f'<text x="{_MARGIN}" y="34" font-size="18" fill="{GREEN}">{escape(title)}</text>',
    ]
    for i, line in enumerate(status_lines):
        out.append(f'<text x="{_MARGIN}" y="{56 + 18 * i}" font-size="12" fill="#55635b">'
                   f'{escape(line)}</text>')

    out.extend(plan_svg_elements(layout, X, Y, _SCALE))

    # legend + area schedule + notes
    y = top + plan_h + 112
    out.append(f'<circle cx="{_MARGIN + 5}" cy="{y - 4}" r="4" fill="#c0392b"/>'
               f'<text x="{_MARGIN + 16}" y="{y}" font-size="11" fill="#55635b">entrance (no rooms drawn)</text>'
               f'<text x="{_MARGIN + 520}" y="{y}" font-size="11" fill="#55635b">'
               f'dimensions in metres, inside faces of walls</text>'
               f'<circle cx="{_MARGIN + 175}" cy="{y - 4}" r="4" fill="{GREEN}"/>'
               f'<text x="{_MARGIN + 186}" y="{y}" font-size="11" fill="#55635b">stair door</text>'
               f'<rect x="{_MARGIN + 260}" y="{y - 10}" width="14" height="10" fill="{GREEN}"/>'
               f'<text x="{_MARGIN + 280}" y="{y}" font-size="11" fill="#55635b">walls</text>'
               f'<rect x="{_MARGIN + 325}" y="{y - 10}" width="14" height="10" fill="{_FILL["unit_frame"]}"/>'
               f'<text x="{_MARGIN + 345}" y="{y}" font-size="11" fill="#55635b">partitions</text>'
               f'<rect x="{_MARGIN + 420}" y="{y - 9}" width="18" height="7" fill="#ffffff" '
               f'stroke="{_WINDOW}" stroke-width="1.6"/>'
               f'<text x="{_MARGIN + 444}" y="{y}" font-size="11" fill="#55635b">window</text>')
    y += 28
    if rows:
        out.append(f'<text x="{_MARGIN}" y="{y}" font-size="13" fill="{GREEN}" font-weight="bold">'
                   f'Area schedule (m²)</text>')
        for label, value in rows:
            y += 18
            out.append(f'<text x="{_MARGIN}" y="{y}" font-size="12" fill="#1f2a24">{escape(label)}</text>'
                       f'<text x="{_MARGIN + 260}" y="{y}" font-size="12" text-anchor="end" '
                       f'fill="#1f2a24">{value}</text>')
        y += 12
    for note in notes:
        y += 16
        out.append(f'<text x="{_MARGIN}" y="{y}" font-size="10.5" fill="#55635b">'
                   f'{escape(note)}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


# --- Rhino job ---------------------------------------------------------------------


def build_rhino_job(layout: FloorLayout, title: str, status_lines: list[str] | None = None) -> dict:
    """The drawing handed to rhino/draw_plan.py: outlines, label texts and
    points only. Rhino draws them; it decides and computes nothing."""
    shapes = []
    for s in plan_shapes(layout):
        shapes.append({
            "layer": s.kind,
            "outline": s.rect.outline(),
            "label_lines": list(s.lines),
            "label_point": [round((s.rect.x0 + s.rect.x1) / 2, 3),
                            round((s.rect.y0 + s.rect.y1) / 2, 3)],
        })
    return {
        "title": title,
        "status_lines": list(status_lines or []),
        "plate_width_m": layout.plate.width,
        "plate_depth_m": layout.plate.depth,
        "placed": layout.placed,
        "shapes": shapes,
        "doors": [{"point": [round(d.x, 3), round(d.y, 3)], "kind": d.kind}
                  for d in plan_doors(layout)],
        "windows": [w.rect.outline() for w in plan_windows(layout)],
        # doors: the open leaf and its swing, as point lists
        "door_lines": [
            [[round(c, 3) for c in point] for point in line]
            for door in plan_door_symbols(layout) if door.leaf is not None
            for line in (list(door.leaf), list(door.arc))
        ],
        "door_openings": [door.gap.outline() for door in plan_door_symbols(layout)],
        "dimension_lines": [[round(c, 3) for c in line] for line in plan_dimensions(layout)[0]],
        "dimension_labels": [
            {"text": text, "point": [round(x, 3), round(y, 3)], "vertical": vertical}
            for text, x, y, vertical in plan_dimensions(layout)[1]
        ],
        "schedule": [list(r) for r in schedule_rows(layout)],
        "notes": list(layout.warnings if layout.placed else layout.unplaced_reasons),
    }
