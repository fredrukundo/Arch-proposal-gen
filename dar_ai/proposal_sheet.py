"""
Dar.AI — Architectural Proposal Agent
The "Architectural Proposal" sheet (Bucket 12): one landscape page in the
look of page 3 of the reference deck
(MVP/DAR SALA - Residential Green Building - July 2026.pdf), assembled
automatically for one plot.

PRESENTATION ONLY -- NOTHING IS COMPUTED HERE. Every number comes from the
Development Program, the Design Brief, the LEVELS DETAILS table, the
generated floor layout or the QC report. The floor plan is drawn by the same
code as the standalone plan (floorplan_drawing.plan_svg_elements).

Panels (2026-11-11). Of the reference page's panels, this sheet has:
  * Floor Plan (typical level)        -- the generated plan
  * LEVELS DETAILS                    -- the table, same columns
  * Section (schematic)               -- stacked levels with the program's
                                         floor-to-floor height (heights to
                                         scale, width not); NOT a section cut
                                         through rooms
  * Site Plan                         -- plot, setbacks, buildable footprint
                                         (replaces the reference's aerial view)
  * Isometric View (massing model)    -- the stacked levels with the plan's
                                         windows (dar_ai/building_model.py);
                                         a volume model, not a rendered facade
  * Elevations                        -- street and rear, line drawings from
                                         the same model (the reference's
                                         "South View" / "North View" are
                                         renders; the street's orientation is
                                         not in the data, so no compass names)
  * Key Figures                       -- calculated facts (replaces the
                                         reference's concept paragraph, which
                                         is narrative text: milestone G)
and adds a Room Schedule and a Status panel. MISSING_PANELS lists what the
reference page has and this sheet does not (they need a 3D model, rendering
or narrative text); the sheet names them rather than showing empty boxes.

The Status panel is mandatory: the sheet must never look more final than the
data behind it (CLAUDE.md: go/no-go needs visible uncertainty).

Underground level in the section: the program has its AREA but no depth, so
it is drawn dashed at one storey height and labelled "depth not defined".

Contact details in the footer are copied from the reference deck's footer.
"""

import textwrap
from html import escape

from .building_model import BuildingModel, elevation_svg_elements, isometric_svg_elements
from .design_brief_schemas import DesignBrief
from .development_program import DevelopmentProgram
from .floorplan_drawing import GREEN, plan_margins_m, plan_svg_elements, schedule_rows
from .floorplan_generator import FloorLayout
from .floorplan_qc import QCReport
from .levels_details import COLUMN_HEADERS, LevelsDetails

SHEET_W, SHEET_H = 1587, 1123            # the reference page, in points
SAGE = "#c9d9cd"
PANEL_BG = "#f7f9f7"
INK = "#1f2a24"
MUTED = "#55635b"

# What page 3 of the reference deck has and this sheet does not. "isometric
# view" and "elevations" are added when no 3D model could be built for the plot.
MISSING_PANELS = ("rendered views (façade and interior)", "concept text")

# From the reference deck's own footer.
COMPANY = "Daba.Dar"
CONTACT_LEFT = ("+212 693 456 433", "Casablanca, Morocco")
CONTACT_RIGHT = ("www.dabacities.com", "hello@dabacities.com")

_ENVELOPE_STATUS = {
    "validated_benchmark": "checked against a benchmark plot",
    "not_benchmarked": "not checked against a benchmark",
    "known_open_discrepancy": "OPEN QUESTION for this zone (not a confirmed legal result)",
}


def _m2(value: float) -> str:
    return f"{value:,.2f} m²".replace(",", " ")


def r_plus_label(levels_incl_ground: int) -> str:
    """R+N = N+1 levels (ground + N upper floors) -- see CLAUDE.md."""
    return f"R+{levels_incl_ground - 1}"


def option_facts(layout: FloorLayout) -> list[tuple[str, str]]:
    """Key-figure line for extra-flat options still not added (empty when none)."""
    if not layout.placed or not layout.options:
        return []
    parts = [f"+{o.floors} {o.label} ({o.area_m2:.2f} m² each)" for o in layout.options]
    return [("Possible extra", ", ".join(parts) + " — option, not counted")]


def added_facts(program: DevelopmentProgram) -> list[tuple[str, str]]:
    """Key-figure line when the floor plan added flats to the numbers."""
    for w in program.provenance.warnings:
        if w.startswith("Plan-adjusted:"):
            calc = w.split("the unit calculation alone gives ")[1].split(" units")[0]
            what = w.split("Plan-adjusted: ")[1].split(" added by")[0]
            return [("Added by the plan", f"{what}; the calculation alone gives {calc}")]
    return []


def sheet_facts(program: DevelopmentProgram, brief: DesignBrief) -> list[tuple[str, str]]:
    """The Key Figures panel: (label, value) pairs, all read from the program/brief."""
    site, env, b = brief.site, program.envelope, program.building
    labels = {t.typology_id: t.label for t in program.typologies}
    units = ", ".join(
        f"{count} × {labels.get(tid, tid)}" for tid, count in program.units_by_typology.items()
    )
    facts = [
        ("Plot", f"{program.plot.plot_id} — {program.plot.neighbourhood}, {program.plot.city}"),
        ("Plot area", _m2(program.plot.area_m2)),
        ("Plot size", f"{site.street_frontage_m:g} m on the street × {site.front_to_back_m:g} m deep"),
        ("Zoning", f"COS {program.zoning.cos_calc:g} · CES {program.zoning.ces_calc:g} · "
                   f"max height {program.zoning.max_height_m:g} m"),
        ("Buildable footprint", _m2(env.footprint_area_m2)),
        ("Maximum floor area", _m2(env.max_gfa_m2)),
        ("Building", f"{r_plus_label(b.above_ground_levels)} ({b.above_ground_levels} levels above "
                     f"ground), {b.realized_height_m:g} m high"),
        ("Homes", f"{program.total_units} ({units})" if units else f"{program.total_units}"),
    ]
    commercial = sum(l.commercial_gross_area_m2 or 0.0 for l in program.levels)
    if commercial:
        facts.append(("Commercial (gross)", f"{_m2(commercial)} — the whole ground floor"))
    parking = sum(l.gross_floor_area_m2 for l in program.levels if l.level_role == "underground")
    if parking:
        facts.append(("Parking", f"{_m2(parking)} underground"))
    facts.append(("Legal envelope",
                  _ENVELOPE_STATUS.get(program.provenance.phase_a_validation,
                                       program.provenance.phase_a_validation)))
    return facts


def status_lines(program: DevelopmentProgram, layout: FloorLayout, qc: QCReport,
                 levels: LevelsDetails, model: BuildingModel | None = None) -> list[str]:
    """The Status panel: what was checked, what is uncertain, what is missing."""
    lines = [
        f"Floor-plan checks: {'PASSED' if qc.passed else 'FAILED'} "
        f"({qc.fail_count} fail, {qc.warning_count} warning).",
        "PRELIMINARY. Generated automatically from zoning data and design rules. Unit sizes, "
        "unit mix and several design rules are estimates. For architect verification — not "
        "for permit.",
    ]
    if not layout.placed:
        lines.append("The floor plan could NOT be generated for this plot: "
                     + " ".join(layout.unplaced_reasons))
    else:
        unassigned = layout.area_schedule.get("unassigned_common_area_m2", 0.0)
        plate = layout.area_schedule.get("floor_plate_m2", 0.0)
        if unassigned and plate:
            lines.append(
                f"{unassigned:.2f} m² of the {plate:.2f} m² floor ({100 * unassigned / plate:.0f}%) "
                f"is used by no home, stair or landing; its use is for the architect to decide."
            )
        if any(ur.rooms for ur in layout.rooms.values()):
            shafts = sum(1 for ur in layout.rooms.values() for r in ur.rooms
                         if r.room_type == "shaft")
            lines.append(
                "Light and air: every kitchen, living room and bedroom has a facade window; "
                "every bathroom and WC has a window or a ventilation shaft"
                + (f" ({shafts} shaft(s) of at least 0.80 x 1.00 m, stacked floor to floor)"
                   if shafts else "")
                + " — Casablanca Arrêté Municipal Permanent arts. 32 and 63.")
        deep = [f for f in qc.findings if f.check == "room.depth_to_window"]
        if deep:
            lines.append(
                f"{len(deep)} living room(s), bedroom(s) or main room(s) are deeper than twice "
                f"the height to the top of their window (art. 63); the layouts are not yet "
                f"designed for this rule — taller windows or shallower rooms are needed.")
        not_drawn = [w for w in layout.warnings if "rooms not drawn" in w]
        if not_drawn:
            lines.append(f"Rooms could not be drawn for {len(not_drawn)} home(s); they are shown "
                         f"as blocks.")
    lines.extend(levels.notes)
    if any("Proposed floor plate" in w for w in layout.warnings):
        lines.append("The building's shape is proposed: zoning fixes the footprint area (CES), "
                     "not its shape; the plan keeps the full street frontage and reduces the depth.")
    if layout.placed and layout.circulation_kind != "point_access":
        lines.append("The flats open onto an internal corridor with no window: it needs "
                     "artificial light and ventilation.")
    uses = [label for _, label, _ in layout.leftover_uses] if layout.placed else []
    if uses:
        counts = {u: uses.count(u) for u in dict.fromkeys(uses)}
        lines.append("Leftover spaces: " + ", ".join(f"{n} {u.lower()}" for u, n in counts.items())
                     + " (storage and technical rooms open off the circulation; shafts and "
                       "enclosed pieces are not reachable).")
    for o in (layout.options if layout.placed else []):
        total = o.floors
        lines.append(
            f"OPTION: one more {o.label} ({o.area_m2:.2f} m²) fits in the unassigned area of "
            f"each floor with this plan -- {total} more flat{'s' if total != 1 else ''} in the "
            f"building. Not included in the unit counts or the Levels Details table; for the "
            f"architect to confirm."
        )
    if layout.placed and layout.light_wells:
        lines.append(f"{len(layout.light_wells)} light well(s) open to the sky "
                     f"({sum(w.area for w in layout.light_wells):.2f} m²) give windows to the "
                     f"kitchens and bathrooms facing them; their minimum width is an estimate "
                     f"and local rules on light wells must be checked.")
    if layout.extra_cores:
        lines.append("Two stairs are drawn, one more than required, to keep every door within "
                     "the 15 m travel distance.")
    if model is not None and model.built:
        lines.append("The isometric view and the elevations are a massing model: volumes and "
                     "window positions only, no facade design; floors without a layout are plain.")
    missing = (() if model is not None and model.built
               else ("isometric view", "elevations")) + MISSING_PANELS
    lines.append("Not yet included on this sheet: " + ", ".join(missing) + ".")
    return lines


def room_schedule(layout: FloorLayout) -> list[tuple[str, list[tuple[str, str]]]]:
    """One entry per unit type AND size on the floor: (caption, [(room, area text)])."""
    if not layout.placed:
        return []

    def type_and_size(unit):
        return unit.typology_id, round(unit.rect.area, 2)

    seen: set = set()
    schedule = []
    for u in layout.units:
        if type_and_size(u) in seen:
            continue
        seen.add(type_and_size(u))
        count = sum(1 for other in layout.units if type_and_size(other) == type_and_size(u))
        caption = f"{u.label} — {u.rect.area:.2f} m²" + (f"  (× {count})" if count > 1 else "")
        rows: list[tuple[str, str]] = []
        unit_rooms = layout.rooms.get(u.unit_id)
        if unit_rooms is None or not unit_rooms.rooms:
            rows.append(("rooms not drawn", ""))
        else:
            grouped: dict[tuple[str, str], int] = {}
            for room in unit_rooms.rooms:
                key = (room.label, f"{room.rect.area:.2f}")
                grouped[key] = grouped.get(key, 0) + 1
            for (label, area), n in grouped.items():
                rows.append((label if n == 1 else f"{label} × {n}", area))
            rows.append(("Internal walls", f"{unit_rooms.partitions_area_m2:.2f}"))
        schedule.append((caption, rows))
    return schedule


# --- drawing helpers ---------------------------------------------------------------


def _text(x, y, s, size=11, fill=INK, anchor="start", weight=None, rotate=None) -> str:
    extra = f' font-weight="{weight}"' if weight else ""
    if rotate is not None:
        extra += f' transform="rotate({rotate} {x:.1f} {y:.1f})"'
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size:g}" fill="{fill}" '
            f'text-anchor="{anchor}"{extra}>{escape(str(s))}</text>')


def _panel(x, y, w, h, caption: str) -> list[str]:
    """Panel background with the reference page's caption strip along the bottom."""
    strip = 24
    return [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{PANEL_BG}"/>',
        f'<rect x="{x}" y="{y + h - strip}" width="{w}" height="{strip}" fill="{SAGE}"/>',
        _text(x + w / 2, y + h - 7, caption, 14, GREEN, "middle", "bold"),
    ]


def _site_plan(brief: DesignBrief, x, y, w, h) -> list[str]:
    site = brief.site
    out = _panel(x, y, w, h, "Site Plan")
    pad_x, pad_top, pad_bottom = 34, 34, 62
    scale = min((w - 2 * pad_x) / site.street_frontage_m, (h - pad_top - pad_bottom) / site.front_to_back_m)
    pw, ph = site.street_frontage_m * scale, site.front_to_back_m * scale
    px, py = x + (w - pw) / 2, y + pad_top + (h - pad_top - pad_bottom - ph) / 2
    street_y = py + ph                              # street at the bottom
    out.append(f'<rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="{ph:.1f}" fill="#ffffff" '
               f'stroke="{GREEN}" stroke-width="1.2"/>')
    bw, bh = site.buildable_street_frontage_m * scale, site.buildable_front_to_back_m * scale
    bx = px + site.side_setback_m * scale
    by = street_y - site.front_setback_m * scale - bh
    if site.plate_source == "ces_full_frontage_reduced_depth":
        # the setback limit dashed, the proposed plate solid against the street
        out.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="none" '
                   f'stroke="{GREEN}" stroke-width="0.8" stroke-dasharray="5 4"/>')
        ph_ = site.plate_front_to_back_m * scale
        py_ = street_y - site.front_setback_m * scale - ph_
        out.append(f'<rect x="{bx:.1f}" y="{py_:.1f}" width="{bw:.1f}" height="{ph_:.1f}" '
                   f'fill="{SAGE}" stroke="{GREEN}" stroke-width="0.8"/>')
        out.append(_text(bx + bw / 2, py_ + ph_ / 2 - 9, "Proposed plate", 10.5, GREEN, "middle", "bold"))
        out.append(_text(bx + bw / 2, py_ + ph_ / 2 + 4,
                         f"{site.plate_street_frontage_m:g} × {site.plate_front_to_back_m:g} m"
                         f" = {_m2(site.footprint_area_m2)}", 10, GREEN, "middle"))
        out.append(_text(bx + bw / 2, py_ + ph_ / 2 + 16, "(CES area; shape assumed)", 8.5,
                         GREEN, "middle"))
    elif site.footprint_source == "setback":
        out.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" '
                   f'fill="{SAGE}" stroke="{GREEN}" stroke-width="0.8"/>')
        out.append(_text(bx + bw / 2, by + bh / 2 - 3, "Buildable footprint", 10.5, GREEN, "middle", "bold"))
        out.append(_text(bx + bw / 2, by + bh / 2 + 11,
                         f"{site.buildable_street_frontage_m:g} × {site.buildable_front_to_back_m:g} m"
                         f" = {_m2(site.footprint_area_m2)}", 10, GREEN, "middle"))
    else:
        out.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="none" '
                   f'stroke="{GREEN}" stroke-width="0.8" stroke-dasharray="5 4"/>')
        out.append(_text(bx + bw / 2, by + bh / 2 - 3, f"Footprint {_m2(site.footprint_area_m2)}",
                         10.5, GREEN, "middle", "bold"))
        out.append(_text(bx + bw / 2, by + bh / 2 + 11, "shape not defined (within the dashed limit)",
                         9.5, GREEN, "middle"))
    if site.rear_setback_m > 0:
        out.append(_text(px + pw / 2, py + site.rear_setback_m * scale / 2 + 4,
                         f"rear setback {site.rear_setback_m:g} m", 9.5, MUTED, "middle"))
    out.append(_text(px + pw / 2, street_y + 14, f"{site.street_frontage_m:g} m", 10, MUTED, "middle"))
    out.append(_text(px - 8, py + ph / 2, f"{site.front_to_back_m:g} m", 10, MUTED, "middle", rotate=-90))
    out.append(_text(px + pw / 2, street_y + 30, "STREET", 11, GREEN, "middle", "bold"))
    out.append(_text(x + w / 2, y + 14, f"plot {_m2(site.area_m2)}", 9.5, MUTED, "middle"))
    out.append(_text(x + w / 2, y + 26, f"setbacks: front {site.front_setback_m:g} m · side "
                                        f"{site.side_setback_m:g} m", 9.5, MUTED, "middle"))
    return out


def _key_figures(program: DevelopmentProgram, brief: DesignBrief, x, y, w, h,
                 layout: FloorLayout | None = None) -> list[str]:
    out = _panel(x, y, w, h, "Key Figures")
    cy = y + 20
    facts = (sheet_facts(program, brief) + added_facts(program)
             + (option_facts(layout) if layout is not None else []))
    for label, value in facts:
        out.append(_text(x + 8, cy, label, 9.5, MUTED))
        parts = textwrap.wrap(value, 34) or [""]
        for i, part in enumerate(parts):
            out.append(_text(x + 112, cy + i * 11.5, part, 10, INK, weight="bold"))
        cy += 11.5 * len(parts) + 3.5
    return out


def _section(program: DevelopmentProgram, brief: DesignBrief, x, y, w, h) -> list[str]:
    out = _panel(x, y, w, h, "Section (schematic)")
    b = program.building
    storey = b.floor_to_floor_m
    above = [l for l in program.levels if l.level_role != "underground"]
    below = [l for l in program.levels if l.level_role == "underground"]
    depth_m = brief.site.plate_front_to_back_m or brief.site.buildable_front_to_back_m
    storeys = len(above) + len(below)
    top_pad, bottom_pad = 20, 58
    # Heights are to scale; the width is a fixed, schematic 135 px (a deep
    # building would otherwise be a thin strip). The real depth is written below.
    scale = min((h - top_pad - bottom_pad) / (storeys * storey), 16.0)
    bw = 84.0
    bx = x + 56
    ground_y = y + top_pad + len(above) * storey * scale
    out.append(f'<line x1="{x + 14}" y1="{ground_y:.1f}" x2="{x + w - 14}" y2="{ground_y:.1f}" '
               f'stroke="{MUTED}" stroke-width="1"/>')

    def describe(level) -> str:
        n = sum(u.count for u in level.units)
        if level.level_role == "underground":
            return f"Level {level.level} · {level.use}"
        if level.commercial_gross_area_m2 is not None:
            return f"Level {level.level} · commercial"
        return f"Level {level.level} · {n} home{'s' if n != 1 else ''}"

    for i, level in enumerate(sorted(above, key=lambda l: l.level)):
        ly = ground_y - (i + 1) * storey * scale
        fill = SAGE if level.commercial_gross_area_m2 is not None else "#ffffff"
        out.append(f'<rect x="{bx:.1f}" y="{ly:.1f}" width="{bw:.1f}" height="{storey * scale:.1f}" '
                   f'fill="{fill}" stroke="{GREEN}" stroke-width="1"/>')
        mid = ly + storey * scale / 2 + 4
        out.append(_text(bx + bw + 8, mid, describe(level), 9.5, INK))
        out.append(_text(bx - 6, mid, f"{storey:g}", 9.5, MUTED, "end"))
    for i, level in enumerate(sorted(below, key=lambda l: -l.level)):
        ly = ground_y + i * storey * scale
        out.append(f'<rect x="{bx:.1f}" y="{ly:.1f}" width="{bw:.1f}" height="{storey * scale:.1f}" '
                   f'fill="none" stroke="{GREEN}" stroke-width="0.8" stroke-dasharray="5 4"/>')
        out.append(_text(bx + bw + 8, ly + storey * scale / 2 - 1, describe(level), 9.5, MUTED))
        out.append(_text(bx + bw + 8, ly + storey * scale / 2 + 10, "(depth not defined)", 8.5, MUTED))

    top_y = ground_y - len(above) * storey * scale
    tx = x + 20
    out.append(f'<line x1="{tx}" y1="{top_y:.1f}" x2="{tx}" y2="{ground_y:.1f}" stroke="{MUTED}" '
               f'stroke-width="0.8"/>')
    for yy in (top_y, ground_y):
        out.append(f'<line x1="{tx - 4}" y1="{yy:.1f}" x2="{tx + 4}" y2="{yy:.1f}" stroke="{MUTED}" '
                   f'stroke-width="0.8"/>')
    out.append(_text(tx - 5, (top_y + ground_y) / 2, f"{b.realized_height_m:g} m", 10, MUTED, "middle",
                     rotate=-90))
    out.append(_text(bx + bw / 2, y + h - 30,
                     f"{depth_m:g} m front to back · zone height limit {program.zoning.max_height_m:g} m",
                     9.5, MUTED, "middle"))
    return out


def _levels_table(levels: LevelsDetails, x, y, w) -> tuple[list[str], float]:
    """The LEVELS DETAILS table. Returns (elements, bottom y)."""
    widths = [0.17, 0.24, 0.10, 0.16, 0.14, 0.19]
    xs = [x]
    for share in widths:
        xs.append(xs[-1] + share * w)
    centres = [(xs[i] + xs[i + 1]) / 2 for i in range(6)]
    out = [
        f'<rect x="{x}" y="{y}" width="{w}" height="24" fill="{GREEN}"/>',
        _text(x + w / 2, y + 17, "LEVELS DETAILS", 13, "#ffffff", "middle"),
        f'<rect x="{x}" y="{y + 24}" width="{w}" height="34" fill="{SAGE}"/>',
    ]
    for i, header in enumerate(COLUMN_HEADERS):
        if i:
            out.append(f'<line x1="{xs[i]:.1f}" y1="{y + 24}" x2="{xs[i]:.1f}" y2="{y + 58}" '
                       f'stroke="#ffffff" stroke-width="2"/>')
        parts = textwrap.wrap(header, 15)
        for j, part in enumerate(parts):
            out.append(_text(centres[i], y + 24 + 20 + (j - (len(parts) - 1) / 2) * 11, part, 9.5,
                             INK, "middle"))
    cy = y + 58
    line_h = 17
    for n, row in enumerate(levels.rows):
        if n:
            out.append(f'<rect x="{x}" y="{cy:.1f}" width="{w}" height="6" fill="#eef2ef"/>')
            cy += 6
        block = line_h * len(row.lines) + 8
        mid = cy + block / 2 + 4
        out.append(_text(centres[0], mid, row.level_label, 10 if row.repeat > 1 else 10.5, INK, "middle"))
        out.append(_text(centres[5], mid, row.gross_floor_area_text, 11.5, INK, "middle"))
        for i, line in enumerate(row.lines):
            ly = cy + 4 + line_h * i + 12
            out.append(_text(xs[1] + 10, ly, line.space_typology, 10.5, INK))
            out.append(_text(centres[2], ly, line.units_text, 10.5, INK, "middle"))
            if line.average_area_m2 is not None:
                out.append(_text(centres[3], ly, f"{line.average_area_m2:.2f}", 10.5, INK, "middle"))
            if line.total_area_m2 is not None:
                out.append(_text(centres[4], ly, f"{line.total_area_m2:.2f}", 10.5, INK, "middle"))
        cy += block
    return out, cy


def _room_schedule(layout: FloorLayout, x, y, w) -> tuple[list[str], float]:
    schedule = room_schedule(layout)
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="22" fill="{SAGE}"/>',
           _text(x + w / 2, y + 15, "Room Schedule — typical floor (m²)", 12, GREEN, "middle", "bold")]
    if not schedule:
        out.append(_text(x + 8, y + 40, "No floor plan was generated.", 10.5, MUTED))
        return out, y + 50
    col_w = w / len(schedule)
    bottom = y + 22
    for i, (caption, rows) in enumerate(schedule):
        cx = x + i * col_w
        cy = y + 22 + 16
        for part in textwrap.wrap(caption, int(col_w / 5.6)):
            out.append(_text(cx + 6, cy, part, 10, GREEN, weight="bold"))
            cy += 12
        cy += 2
        for label, area in rows:
            out.append(_text(cx + 6, cy, label, 9.5, MUTED if label == "Internal walls" else INK))
            out.append(_text(cx + col_w - 8, cy, area, 9.5, INK, "end"))
            cy += 12.5
        bottom = max(bottom, cy)
    return out, bottom


def _area_schedule(layout: FloorLayout, x, y, w) -> tuple[list[str], float]:
    rows = schedule_rows(layout)
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="22" fill="{SAGE}"/>',
           _text(x + w / 2, y + 15, "Floor Area Schedule — typical floor (m²)", 12, GREEN, "middle", "bold")]
    cy = y + 22 + 15
    half = (len(rows) + 1) // 2
    for i, (label, value) in enumerate(rows):
        col = 0 if i < half else 1
        ry = cy + (i if col == 0 else i - half) * 14
        cx = x + col * (w / 2)
        out.append(_text(cx + 6, ry, label, 10, INK))
        out.append(_text(cx + w / 2 - 10, ry, value, 10, INK, "end"))
    return out, cy + half * 14


def _status(lines: list[str], qc: QCReport, x, y, w, bottom) -> list[str]:
    colour = GREEN if qc.passed else "#c0392b"
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="22" fill="{colour}"/>',
           _text(x + w / 2, y + 15, "Status — read before using this sheet", 12, "#ffffff", "middle", "bold")]
    cy = y + 22 + 15
    wrap_at = int(w / 4.75)
    line_h, gap = 11.5, 2.5

    def draw(n: int, parts: list[str]) -> None:
        nonlocal cy
        for i, part in enumerate(parts):
            out.append(_text(x + 6, cy, ("• " if i == 0 else "   ") + part, 9,
                             colour if n == 0 else INK, weight="bold" if n < 2 else None))
            cy += line_h
        cy += gap

    # The last line (what is missing from the sheet) is always shown: space is
    # reserved for it, and earlier notes are cut first if the panel is full.
    wrapped = [textwrap.wrap(line, wrap_at) for line in lines]
    reserve = line_h * len(wrapped[-1]) + gap if wrapped else 0
    for n, parts in enumerate(wrapped[:-1]):
        if cy + line_h * len(parts) + gap + reserve > bottom + 6:
            out.append(_text(x + 6, cy, "… more notes in the check report.", 9, MUTED))
            cy += line_h + gap
            break
        draw(n, parts)
    if wrapped:
        draw(len(wrapped) - 1, wrapped[-1])
    return out


def render_proposal_sheet_svg(
    program: DevelopmentProgram,
    brief: DesignBrief,
    levels: LevelsDetails,
    layout: FloorLayout,
    qc: QCReport,
    title: str | None = None,
    model: BuildingModel | None = None,
) -> str:
    """The Architectural Proposal sheet for one plot, as a standalone SVG.
    `model` (dar_ai/building_model.py) adds the Isometric View panel."""
    title = title or f"{program.plot.plot_id} — Residential Building"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{SHEET_W}" height="{SHEET_H}" '
        f'viewBox="0 0 {SHEET_W} {SHEET_H}" font-family="Arial, Helvetica, sans-serif">',
        f'<rect width="{SHEET_W}" height="{SHEET_H}" fill="#ffffff"/>',
        # header band
        f'<rect width="{SHEET_W}" height="72" fill="{GREEN}"/>',
        _text(26, 47, title, 27, "#ffffff", weight="bold"),
        _text(SHEET_W - 26, 47, "Architectural Proposal", 27, "#ffffff", "end"),
        # footer band
        f'<rect y="{SHEET_H - 70}" width="{SHEET_W}" height="70" fill="{GREEN}"/>',
        _text(30, SHEET_H - 26, COMPANY, 32, "#ffffff", weight="bold"),
    ]
    for i in range(2):
        fy = SHEET_H - 43 + i * 24
        out.append(_text(SHEET_W - 430, fy, CONTACT_LEFT[i], 17, "#ffffff"))
        out.append(_text(SHEET_W - 220, fy, CONTACT_RIGHT[i], 17, "#ffffff"))

    left_x, left_w = 20, 1050
    right_x, right_w = 1085, SHEET_W - 1085 - 20
    top, bottom = 86, SHEET_H - 84

    # top row: site plan, key figures, section
    row_h = 272
    out += _site_plan(brief, left_x, top, 232, row_h)
    out += _key_figures(program, brief, left_x + 242, top, 306, row_h, layout)
    out += _section(program, brief, left_x + 558, top, 262, row_h)
    # elevations: street above rear, in one panel
    ex, ew = left_x + 830, left_w - 830
    out += _panel(ex, top, ew, row_h, "Elevations")
    if model is None:
        out.append(_text(ex + ew / 2, top + row_h / 2, "not drawn", 10, MUTED, "middle"))
    else:
        half = (row_h - 24 - 10) / 2
        out += elevation_svg_elements(model, "street", ex, top + 2, ew, half, compact=True)
        out += elevation_svg_elements(model, "rear", ex, top + 2 + half, ew, half, compact=True)

    # floor plan
    plan_y = top + row_h + 14
    plan_h = bottom - plan_y
    caption = f"Floor Plan ( Level {layout.level})"
    out += _panel(left_x, plan_y, left_w, plan_h, caption)
    margin = plan_margins_m()
    area_h = plan_h - 24
    scale = min(left_w / (layout.plate.width + 2 * margin), area_h / (layout.plate.depth + 2 * margin))
    origin_x = left_x + (left_w - layout.plate.width * scale) / 2
    origin_y = plan_y + (area_h - layout.plate.depth * scale) / 2
    X = lambda x: origin_x + x * scale                                   # noqa: E731
    Y = lambda y: origin_y + (layout.plate.depth - y) * scale            # noqa: E731
    if layout.placed:
        out += plan_svg_elements(layout, X, Y, scale)
    else:
        cx, cy = left_x + left_w / 2, plan_y + area_h / 2 - 60
        out.append(_text(cx, cy, "Floor plan not generated for this plot", 22, "#c0392b", "middle", "bold"))
        cy += 34
        out.append(_text(cx, cy, "The generator could not lay this floor out, so nothing is drawn:",
                         13, INK, "middle"))
        for reason in layout.unplaced_reasons:
            for part in textwrap.wrap(reason, 110):
                cy += 20
                out.append(_text(cx, cy, part, 12, MUTED, "middle"))
            cy += 6

    # right column: table, isometric view, room schedule, floor areas, status
    elements, y = _levels_table(levels, right_x, top, right_w)
    out += elements
    if model is not None:
        iso_h = 262
        out += _panel(right_x, y + 12, right_w, iso_h, "Isometric View (massing model)")
        out += isometric_svg_elements(model, brief, right_x, y + 12, right_w, iso_h - 24)
        y += 12 + iso_h
    elements, y = _room_schedule(layout, right_x, y + 14, right_w)
    out += elements
    if layout.placed:
        elements, y = _area_schedule(layout, right_x, y + 12, right_w)
        out += elements
    out += _status(status_lines(program, layout, qc, levels, model), qc, right_x, y + 10,
                   right_w, bottom)

    out.append("</svg>")
    return "\n".join(out) + "\n"
