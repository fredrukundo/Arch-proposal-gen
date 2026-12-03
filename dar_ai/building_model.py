"""
Dar.AI — Architectural Proposal Agent
The 3D building model (Bucket 13): the floors of the Development Program
stacked into a MASSING MODEL, with window openings taken from the generated
floor plan, and its isometric view.

STACKING ONLY -- NOTHING IS DESIGNED HERE. Every dimension comes from the
Design Brief (floor plate, storey height, level count, wall and window
rules) or from the generated floor layout (window positions):

  * each above-ground level is a box: the buildable floor plate x the
    brief's floor_to_floor_m;
  * a level is "designed" when its unit program is identical to the level
    the floor-plan generator laid out; it then carries that plan's windows
    (street and rear facades), at window_sill_height_m and window_height_m;
  * a fully commercial level is a plain "commercial" volume and any other
    level a plain "not designed" volume -- NO openings are invented for
    floors that have no layout (so no shop fronts and no building entrance);
  * side walls are blank (party walls); the underground level is not
    modelled (the program has its area, not its depth); there is no roof
    design, balcony, facade treatment or material.

The plate is the brief's (site.plate_*): for a CES-governed footprint, the
proposed shape (full frontage, reduced depth -- Bucket 15).
A plot whose floor plan could not be generated still gets its volumes, all
plain.

Drawings from the SAME model, so they cannot disagree:
  * render_isometric_svg() / isometric_svg_elements() -- drawn in Python;
  * render_elevations_svg() / elevation_svg_elements() -- the STREET and REAR
    elevations (Bucket 14): flat line drawings of the two facades that have
    openings. They are named after the street, not "south" / "north": the
    plot data does not say which way the street faces. The rear elevation is
    seen from behind, so it is mirrored left-to-right. Side walls are blank
    party walls and are not drawn;
  * build_rhino_model_job() -- the solids handed to Rhino
    (rhino/build_model.py), which builds the 3D file and a shaded picture.

COORDINATES: x along the street, y from the street (0) to the rear, z up
from the ground-floor level (0). Metres. The isometric view looks from the
street side, from the right, down onto the roof.
"""

import math
from dataclasses import dataclass, field
from html import escape

from .design_brief_schemas import DesignBrief
from .floorplan_drawing import GREEN
from .floorplan_generator import FloorLayout

_WINDOW = "#2f86d0"
_GLASS = "#cfe3f5"
_TONES = {            # (street face, side face)
    "designed": ("#ffffff", "#e3e9e5"),
    "commercial": ("#c9d9cd", "#b3c6b8"),
    "plain": ("#fbf6e3", "#efe8cc"),
}
_KIND_LABEL = {"designed": "homes", "commercial": "commercial", "plain": "not designed"}


@dataclass(frozen=True)
class ModelWindow:
    facade: str                # "street" (y = 0) or "rear" (y = depth)
    x0: float
    x1: float
    z0: float                  # sill, above the ground-floor level
    z1: float                  # head


@dataclass(frozen=True)
class ModelLevel:
    level: int
    use: str
    kind: str                  # "designed", "commercial" or "plain"
    z0: float
    z1: float
    windows: list[ModelWindow] = field(default_factory=list)


@dataclass(frozen=True)
class BuildingModel:
    plot_id: str
    built: bool                # False when there is no floor plate to stack
    width_m: float = 0.0       # along the street
    depth_m: float = 0.0       # front to back
    levels: list[ModelLevel] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)     # why it was not built
    notes: list[str] = field(default_factory=list)
    # light wells (x0, y0, x1, y1, z0): open to the sky from z0 (the floor of
    # the lowest level with the generated plan) up through the roof
    light_wells: list[tuple] = field(default_factory=list)

    @property
    def height_m(self) -> float:
        return self.levels[-1].z1 if self.levels else 0.0


def _program_signature(level) -> tuple:
    return tuple(sorted((u.typology_id, u.count, round(float(u.target_net_area_m2), 2))
                        for u in level.units))


def build_building_model(brief: DesignBrief, layout: FloorLayout) -> BuildingModel:
    """Stack the brief's above-ground levels; add the generated plan's windows
    to every level whose unit program equals the generated level's."""
    site = brief.site
    width = site.plate_street_frontage_m or site.buildable_street_frontage_m
    depth = site.plate_front_to_back_m or site.buildable_front_to_back_m
    if width <= 0 or depth <= 0:
        return BuildingModel(brief.brief_id, built=False, reasons=[
            "the brief has no floor plate to stack"
        ])

    storey = brief.building.floor_to_floor_m
    sill = brief.rules["daylight_openings"]["window_sill_height_m"].value
    win_h = brief.rules["daylight_openings"]["window_height_m"].value
    above = sorted((l for l in brief.levels if l.level_role != "underground"), key=lambda l: l.level)

    notes: list[str] = []
    plan_windows: list[tuple[str, float, float]] = []
    designed_signature = None
    if layout.placed:
        generated = next(l for l in brief.levels if l.level == layout.level)
        designed_signature = _program_signature(generated)
        for unit_rooms in layout.rooms.values():
            for room in unit_rooms.rooms:
                if room.window is not None and not getattr(room, "window_through", None):
                    (x0, y), (x1, _) = room.window
                    plan_windows.append(("street" if y < depth / 2 else "rear", x0, x1))
        if sill is None or win_h is None or sill + win_h > storey:
            plan_windows = []
            notes.append("Windows are not shown: the sill and window heights do not fit the storey.")
    else:
        notes.append("No floor plan was generated for this plot: every level is a plain volume.")

    levels: list[ModelLevel] = []
    for i, level in enumerate(above):
        z0 = i * storey
        if level.commercial_gross_area_m2 is not None:
            kind, windows = "commercial", []
        elif designed_signature is not None and level.units \
                and _program_signature(level) == designed_signature:
            kind = "designed"
            windows = [ModelWindow(f, x0, x1, z0 + sill, z0 + sill + win_h) for f, x0, x1 in plan_windows]
        else:
            kind, windows = "plain", []
        levels.append(ModelLevel(level.level, level.use, kind, z0, z0 + storey, windows))

    if any(l.kind == "commercial" for l in levels):
        notes.append("The commercial ground floor is a plain volume: it has no layout, so no shop "
                     "front or building entrance is shown.")
    if layout.placed and any(l.kind == "plain" for l in levels):
        notes.append("Levels whose unit program differs from the generated floor are plain volumes.")
    if site.plate_source == "ces_full_frontage_reduced_depth":
        notes.append(f"The building's depth ({depth:g} m) is a proposed shape: zoning fixes the "
                     f"footprint area, not its shape (an estimated Dar.AI assumption).")
    notes.append("Massing model only: no balconies, facade design, materials or roof design. Side "
                 "walls are blank party walls; the underground level is not modelled.")
    wells = []
    designed = [l for l in levels if l.kind == "designed"]
    if layout.placed and layout.light_wells and designed:
        z0 = min(l.z0 for l in designed)
        if all(l.kind == "designed" for l in levels if l.z0 >= z0):
            wells = [(w.x0, w.y0, w.x1, w.y1, z0) for w in layout.light_wells]
            notes.append(f"{len(wells)} light well(s) open to the sky are cut through the "
                         f"levels with the generated plan.")
        else:
            notes.append("The plan's light wells are not shown: levels above have a different "
                         "layout.")
    return BuildingModel(brief.brief_id, True, width, depth, levels, notes=notes,
                         light_wells=wells)


# --- isometric drawing (Python) ------------------------------------------------------

_C, _S = math.cos(math.radians(30)), math.sin(math.radians(30))


def _project(model: BuildingModel, x: float, y: float, z: float) -> tuple[float, float]:
    """Plan metres -> isometric metres (right, up). Viewer: in the street, to
    the right of the building, above it."""
    return (-(model.width_m - x) * _C + y * _C, (model.width_m - x) * _S + y * _S + z)


def _site_corners(brief: DesignBrief, model: BuildingModel) -> list[tuple[float, float, float]]:
    s = brief.site
    x0, x1 = -s.side_setback_m, s.street_frontage_m - s.side_setback_m
    y0, y1 = -s.front_setback_m, s.front_to_back_m - s.front_setback_m
    return [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)]


def isometric_svg_elements(model: BuildingModel, brief: DesignBrief, x: float, y: float,
                           w: float, h: float) -> list[str]:
    """The isometric view fitted into the box (x, y, w, h), as SVG elements."""
    cx = x + w / 2
    if not model.built:
        out = [f'<text x="{cx:.1f}" y="{y + h / 2 - 12:.1f}" font-size="13" text-anchor="middle" '
               f'fill="#c0392b" font-weight="bold">3D model not built for this plot</text>']
        for i, reason in enumerate(model.reasons):
            for j, part in enumerate(_wrap(reason, int(w / 5.6))):
                out.append(f'<text x="{cx:.1f}" y="{y + h / 2 + 8 + 13 * (i + j):.1f}" font-size="10" '
                           f'text-anchor="middle" fill="#55635b">{escape(part)}</text>')
        return out

    W, D, H = model.width_m, model.depth_m, model.height_m
    site = _site_corners(brief, model)
    pts = [_project(model, *p) for p in site]
    pts += [_project(model, px, py, pz) for px in (0, W) for py in (0, D) for pz in (0, H)]
    min_u, max_u = min(p[0] for p in pts), max(p[0] for p in pts)
    min_v, max_v = min(p[1] for p in pts), max(p[1] for p in pts)
    pad_left, pad_right, pad_top, pad_bottom = 50, 104, 12, 26     # room for labels
    scale = min((w - pad_left - pad_right) / (max_u - min_u),
                (h - pad_top - pad_bottom) / (max_v - min_v))
    off_x = x + pad_left + ((w - pad_left - pad_right) - (max_u - min_u) * scale) / 2
    off_y = y + pad_top + ((h - pad_top - pad_bottom) - (max_v - min_v) * scale) / 2

    def P(px: float, py: float, pz: float) -> tuple[float, float]:
        u, v = _project(model, px, py, pz)
        return off_x + (u - min_u) * scale, off_y + (max_v - v) * scale

    def poly(points, fill, stroke=GREEN, width=0.8, dash=None) -> str:
        path = " ".join(f"{a:.1f},{b:.1f}" for a, b in points)
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        return (f'<polygon points="{path}" fill="{fill}" stroke="{stroke}" '
                f'stroke-width="{width}" stroke-linejoin="round"{extra}/>')

    def label(px, py, text, size=10, anchor="start", fill="#55635b", weight=None) -> str:
        bold = f' font-weight="{weight}"' if weight else ""
        return (f'<text x="{px:.1f}" y="{py:.1f}" font-size="{size}" text-anchor="{anchor}" '
                f'fill="{fill}"{bold}>{escape(text)}</text>')

    out = [poly([P(*p) for p in site], "#f1f4f1", "#9aa8a0", 0.7, "5 4")]      # the plot
    for lvl in model.levels:
        street, side = _TONES[lvl.kind]
        out.append(poly([P(0, 0, lvl.z0), P(W, 0, lvl.z0), P(W, 0, lvl.z1), P(0, 0, lvl.z1)], street))
        out.append(poly([P(W, 0, lvl.z0), P(W, D, lvl.z0), P(W, D, lvl.z1), P(W, 0, lvl.z1)], side))
        for win in lvl.windows:
            if win.facade == "street":                     # the rear facade faces away
                out.append(poly([P(win.x0, 0, win.z0), P(win.x1, 0, win.z0),
                                 P(win.x1, 0, win.z1), P(win.x0, 0, win.z1)], _GLASS, _WINDOW, 0.8))
        lx, ly = P(W, D, (lvl.z0 + lvl.z1) / 2)
        out.append(label(lx + 7, ly + 3, f"Level {lvl.level} · {_KIND_LABEL[lvl.kind]}"))
    out.append(poly([P(0, 0, H), P(W, 0, H), P(W, D, H), P(0, D, H)], "#eef3ef"))   # roof
    for x0, y0, x1, y1, _ in model.light_wells:                                     # openings in it
        out.append(poly([P(x0, y0, H), P(x1, y0, H), P(x1, y1, H), P(x0, y1, H)], "#9fb6c6",
                        "#55635b", 0.6))

    # dimensions: height on the left edge, width and depth under the two ground edges
    ax, ay = P(0, 0, 0)
    bx, by = P(0, 0, H)
    out.append(f'<line x1="{ax - 9:.1f}" y1="{ay:.1f}" x2="{bx - 9:.1f}" y2="{by:.1f}" '
               f'stroke="#55635b" stroke-width="0.7"/>')
    out.append(label(ax - 14, (ay + by) / 2 + 3, f"{H:g} m", 10, "end"))
    mx, my = P(W / 2, 0, 0)
    out.append(label(mx - 8, my + 16, f"{W:g} m", 10, "end"))
    sx, sy = P(W, D / 2, 0)
    out.append(label(sx + 8, sy + 15, f"{D:g} m", 10))
    fx, fy = P(W * 0.35, -brief.site.front_setback_m, 0)
    out.append(label(fx - 18, fy + 30, "STREET", 11, "end", GREEN, "bold"))
    return out


def _wrap(text: str, width: int) -> list[str]:
    import textwrap
    return textwrap.wrap(text, max(width, 20)) or [""]


def render_isometric_svg(model: BuildingModel, brief: DesignBrief, title: str) -> str:
    """Standalone SVG: the isometric view, a legend and the model's notes."""
    w, plan_h = 900, 560
    notes = [part for note in (model.notes or model.reasons) for part in
             [("• " if i == 0 else "   ") + p for i, p in enumerate(_wrap(note, 150))]]
    h = 60 + plan_h + 40 + 16 * (len(notes) + 1)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'font-family="Arial, Helvetica, sans-serif">',
        f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
        f'<text x="30" y="34" font-size="18" fill="{GREEN}">{escape(title)}</text>',
    ]
    out += isometric_svg_elements(model, brief, 0, 60, w, plan_h)
    y = 60 + plan_h + 20
    x = 30
    for kind, name in (("designed", "floor with a generated plan"),
                       ("commercial", "commercial floor (no layout)"),
                       ("plain", "floor without a layout")):
        out.append(f'<rect x="{x}" y="{y - 10}" width="14" height="10" fill="{_TONES[kind][0]}" '
                   f'stroke="{GREEN}" stroke-width="0.6"/>')
        out.append(f'<text x="{x + 20}" y="{y}" font-size="11" fill="#55635b">{name}</text>')
        x += 215
    out.append(f'<rect x="{x}" y="{y - 10}" width="14" height="10" fill="{_GLASS}" stroke="{_WINDOW}"/>')
    out.append(f'<text x="{x + 20}" y="{y}" font-size="11" fill="#55635b">window</text>')
    for note in notes:
        y += 16
        out.append(f'<text x="30" y="{y + 8}" font-size="10.5" fill="#55635b">{escape(note)}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


# --- elevations (Python) ---------------------------------------------------------------

ELEVATION_TITLES = {"street": "Street elevation", "rear": "Rear elevation"}


def elevation_windows(model: BuildingModel, facade: str) -> list[tuple[int, float, float, float, float]]:
    """(level, left, right, sill, head) of every window on one facade, as SEEN
    in the elevation: the rear facade is viewed from behind, so x is mirrored."""
    windows = []
    for lvl in model.levels:
        for win in lvl.windows:
            if win.facade != facade:
                continue
            if facade == "rear":
                left, right = model.width_m - win.x1, model.width_m - win.x0
            else:
                left, right = win.x0, win.x1
            windows.append((lvl.level, left, right, win.z0, win.z1))
    return windows


def elevation_svg_elements(model: BuildingModel, facade: str, x: float, y: float, w: float,
                           h: float, compact: bool = False) -> list[str]:
    """One elevation ("street" or "rear") fitted into the box (x, y, w, h)."""
    title = ELEVATION_TITLES[facade]
    if not model.built:
        return [f'<text x="{x + w / 2:.1f}" y="{y + h / 2:.1f}" font-size="10" text-anchor="middle" '
                f'fill="#c0392b">{title}: not drawn (no 3D model)</text>']
    W, H = model.width_m, model.height_m
    pad_left = 30 if compact else 64
    pad_right = 8 if compact else 118
    pad_top = 16 if compact else 26
    pad_bottom = 8 if compact else 34
    scale = min((w - pad_left - pad_right) / W, (h - pad_top - pad_bottom) / H)
    ox = x + pad_left + ((w - pad_left - pad_right) - W * scale) / 2
    ground = y + pad_top + ((h - pad_top - pad_bottom) + H * scale) / 2
    small, size = (8.5, 9.5) if compact else (10, 12)

    def X(v: float) -> float:
        return ox + v * scale

    def Z(v: float) -> float:
        return ground - v * scale

    out = [f'<text x="{X(W / 2):.1f}" y="{Z(H) - 6:.1f}" font-size="{size}" text-anchor="middle" '
           f'fill="{GREEN}" font-weight="bold">{title}</text>']
    for lvl in model.levels:
        out.append(f'<rect x="{X(0):.1f}" y="{Z(lvl.z1):.1f}" width="{W * scale:.1f}" '
                   f'height="{(lvl.z1 - lvl.z0) * scale:.1f}" fill="{_TONES[lvl.kind][0]}" '
                   f'stroke="{GREEN}" stroke-width="0.8"/>')
        if not compact:
            out.append(f'<text x="{X(W) + 8:.1f}" y="{Z((lvl.z0 + lvl.z1) / 2) + 3:.1f}" '
                       f'font-size="{small}" fill="#55635b">Level {lvl.level} · '
                       f'{_KIND_LABEL[lvl.kind]}</text>')
            out.append(f'<text x="{X(0) - 40:.1f}" y="{Z((lvl.z0 + lvl.z1) / 2) + 3:.1f}" '
                       f'font-size="{small}" text-anchor="end" fill="#55635b">'
                       f'{lvl.z1 - lvl.z0:g}</text>')
    for _, left, right, sill, head in elevation_windows(model, facade):
        out.append(f'<rect x="{X(left):.1f}" y="{Z(head):.1f}" width="{(right - left) * scale:.1f}" '
                   f'height="{(head - sill) * scale:.1f}" fill="{_GLASS}" stroke="{_WINDOW}" '
                   f'stroke-width="0.8"/>')
    # ground line, total height, width
    out.append(f'<line x1="{X(0) - 14:.1f}" y1="{ground:.1f}" x2="{X(W) + 14:.1f}" y2="{ground:.1f}" '
               f'stroke="#55635b" stroke-width="1"/>')
    hx = X(0) - (8 if compact else 14)
    out.append(f'<line x1="{hx:.1f}" y1="{Z(0):.1f}" x2="{hx:.1f}" y2="{Z(H):.1f}" stroke="#55635b" '
               f'stroke-width="0.7"/>')
    tx = hx - 4
    out.append(f'<text x="{tx:.1f}" y="{Z(H / 2):.1f}" font-size="{small}" text-anchor="middle" '
               f'fill="#55635b" transform="rotate(-90 {tx:.1f} {Z(H / 2):.1f})">{H:g} m</text>')
    if not compact:
        out.append(f'<text x="{X(W / 2):.1f}" y="{ground + 18:.1f}" font-size="{small}" '
                   f'text-anchor="middle" fill="#55635b">{W:g} m</text>')
    return out


def render_elevations_svg(model: BuildingModel, brief: DesignBrief, title: str) -> str:
    """Standalone SVG: the street and rear elevations, a legend and the notes."""
    w, each = 900, 330
    notes = [part for note in (model.notes or model.reasons) for part in
             [("• " if i == 0 else "   ") + p for i, p in enumerate(_wrap(note, 150))]]
    notes.insert(0, "• The rear elevation is seen from behind the building. The two side walls "
                    "are blank party walls and are not drawn.")
    h = 60 + 2 * each + 40 + 16 * (len(notes) + 1)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'font-family="Arial, Helvetica, sans-serif">',
        f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
        f'<text x="30" y="34" font-size="18" fill="{GREEN}">{escape(title)}</text>',
    ]
    out += elevation_svg_elements(model, "street", 0, 60, w, each)
    out += elevation_svg_elements(model, "rear", 0, 60 + each, w, each)
    y = 60 + 2 * each + 20
    x = 30
    for kind, name in (("designed", "floor with a generated plan"),
                       ("commercial", "commercial floor (no layout)"),
                       ("plain", "floor without a layout")):
        out.append(f'<rect x="{x}" y="{y - 10}" width="14" height="10" fill="{_TONES[kind][0]}" '
                   f'stroke="{GREEN}" stroke-width="0.6"/>')
        out.append(f'<text x="{x + 20}" y="{y}" font-size="11" fill="#55635b">{name}</text>')
        x += 215
    out.append(f'<rect x="{x}" y="{y - 10}" width="14" height="10" fill="{_GLASS}" stroke="{_WINDOW}"/>')
    out.append(f'<text x="{x + 20}" y="{y}" font-size="11" fill="#55635b">window</text>')
    for note in notes:
        y += 16
        out.append(f'<text x="30" y="{y + 8}" font-size="10.5" fill="#55635b">{escape(note)}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


# --- Rhino job -------------------------------------------------------------------------


def build_rhino_model_job(model: BuildingModel, brief: DesignBrief) -> dict:
    """The solids handed to rhino/build_model.py: boxes and window recesses
    only. Rhino builds them; it decides and computes nothing."""
    if not model.built:
        return {"built": False, "reasons": list(model.reasons)}
    W, D = model.width_m, model.depth_m
    wall = brief.rules["walls"]["exterior_wall_thickness_m"].value
    r = lambda v: round(v, 3)  # noqa: E731
    levels, windows = [], []
    for lvl in model.levels:
        levels.append({"name": f"Level {lvl.level}", "kind": lvl.kind,
                       "min": [0.0, 0.0, r(lvl.z0)], "max": [r(W), r(D), r(lvl.z1)]})
        for win in lvl.windows:
            y0, y1 = (0.0, wall) if win.facade == "street" else (D - wall, D)
            windows.append({"level": lvl.level, "facade": win.facade,
                            "min": [r(win.x0), r(y0), r(win.z0)],
                            "max": [r(win.x1), r(y1), r(win.z1)]})
    return {
        "built": True,
        "levels": levels,
        "windows": windows,          # recesses, one exterior wall thick
        "site": [[r(c) for c in p] for p in _site_corners(brief, model)],
        "light_wells": [{"min": [r(x0), r(y0), r(z0)], "max": [r(x1), r(y1), r(model.height_m)]}
                        for x0, y0, x1, y1, z0 in model.light_wells],
        "centre": [r(W / 2), r(D / 2), r(model.height_m / 2)],
        # from the street side, from the right, above (same view as the Python drawing)
        "camera_direction": [1.0, -1.0, 0.8],
        # straight-on pictures of the two facades that have openings
        "elevation_views": [{"name": "street", "direction": [0.0, -1.0, 0.0]},
                            {"name": "rear", "direction": [0.0, 1.0, 0.0]}],
        "notes": list(model.notes),
    }


def building_model_to_dict(model: BuildingModel) -> dict:
    from dataclasses import asdict
    data = asdict(model)
    data["height_m"] = model.height_m
    return data
