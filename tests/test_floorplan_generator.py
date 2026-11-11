"""
Dar.AI — Architectural Proposal Agent
Tests for the block floor-plan generator (dar_ai/floorplan_generator.py)
and its drawing (dar_ai/floorplan_drawing.py).

The geometry is re-checked here INDEPENDENTLY of the generator's own
bookkeeping (rectangle intersection, containment, wall gaps), and every
generated result is also run through the structural loader and QC Layer 2.
The Rhino drawing is not tested here (it needs Rhino and opens a window);
only the job handed to Rhino is.
"""

import dataclasses
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import (
    build_design_brief,
    build_rhino_job,
    generate_geometry_result,
    load_arch_rules,
    parse_geometry_result,
    render_floor_plan_svg,
    run_floorplan_qc,
)
from dar_ai.floorplan_generator import DOOR_CONTACT_MIN_M

ARCH_RULES_PATH = ROOT / "data" / "arch_rules" / "affordable_midrise.json"
TOL = 1e-6

_spec = importlib.util.spec_from_file_location(
    "generate_plot_report", ROOT / "scripts" / "generate_plot_report.py"
)
_report_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_report_mod)

# -- Colored output helpers (same style as the other test files) -------------
_USE_COLOR = sys.stdout.isatty()
_GREEN = "\033[92m" if _USE_COLOR else ""
_RED = "\033[91m" if _USE_COLOR else ""
_BOLD = "\033[1m" if _USE_COLOR else ""
_RESET = "\033[0m" if _USE_COLOR else ""


def _pass(name: str, detail=None) -> None:
    line = f"{_GREEN}{_BOLD}PASS{_RESET}  {name}"
    if detail is not None:
        line += f"\n      -> {detail}"
    print(line)


def _fail(name: str, error: Exception) -> None:
    print(f"{_RED}{_BOLD}FAIL{_RESET}  {name}\n      -> {error}")


def _brief(plot_id: str, rule_values: dict | None = None):
    _, program = _report_mod.build_report(plot_id)
    path = ARCH_RULES_PATH
    if rule_values:
        raw = json.loads(ARCH_RULES_PATH.read_text(encoding="utf-8"))
        for dotted, value in rule_values.items():
            family, name = dotted.split(".")
            raw["rules"][family][name]["value"] = value
        tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(raw, tmp)
        tmp.close()
        path = Path(tmp.name)
    try:
        return build_design_brief(program, load_arch_rules(path))
    finally:
        if rule_values:
            path.unlink()


def _generate(plot_id: str, rule_values: dict | None = None):
    brief = _brief(plot_id, rule_values)
    result, layouts = generate_geometry_result(brief, generated_at="2026-11-11T00:00:00+00:00")
    loaded = parse_geometry_result(result, brief)       # structural loader must accept it
    return brief, result, layouts[0], run_floorplan_qc(loaded, brief)


def _rule(brief, family, name):
    return brief.rules[family][name].value


def _overlap(a, b) -> float:
    w = min(a.x1, b.x1) - max(a.x0, b.x0)
    h = min(a.y1, b.y1) - max(a.y0, b.y0)
    return w * h if w > TOL and h > TOL else 0.0


def _gap(a, b) -> float:
    """Clear distance between two rectangles that face each other across a wall."""
    dx = max(a.x0 - b.x1, b.x0 - a.x1)
    dy = max(a.y0 - b.y1, b.y0 - a.y1)
    return max(dx, dy)


def test_casa_maa_002_places_the_exact_program_and_passes_qc():
    brief, result, layout, qc = _generate("CASA-MAA-002")
    assert layout.placed, layout.unplaced_reasons
    level = next(l for l in brief.levels if l.level == layout.level)

    wanted = sorted((u.typology_id, float(u.target_net_area_m2))
                    for u in level.units for _ in range(u.count))
    drawn = sorted((u.typology_id, round(u.rect.area, 2)) for u in layout.units)
    assert drawn == wanted, (drawn, wanted)

    assert qc.passed and qc.fail_count == 0 and qc.warning_count == 0, [
        (f.check, f.message) for f in qc.findings
    ]
    assert not qc.is_illustrative_sample
    assert result["levels"][0]["unplaced_units"] == [] and result["levels"][0]["overlaps"] == []
    # larger units on the street, in the brief's frontage_preference order
    assert [u.typology_id for u in layout.units if u.row == "front"] == [
        "apartment_2BR", "apartment_1BR"
    ], [(u.typology_id, u.row) for u in layout.units]
    _pass("test_casa_maa_002_places_the_exact_program_and_passes_qc",
          f"{len(layout.units)} units, QC 0 fail / 0 warning")


def test_geometry_is_sound_when_rechecked_independently():
    for plot_id in ("CASA-MAA-002", "CASA-MAA-001"):
        brief, _, layout, _ = _generate(plot_id)
        assert layout.placed, (plot_id, layout.unplaced_reasons)
        te = _rule(brief, "walls", "exterior_wall_thickness_m")
        ts = _rule(brief, "walls", "unit_separating_wall_thickness_m")
        plate = layout.plate
        assert (plate.width, plate.depth) == (
            brief.site.buildable_street_frontage_m, brief.site.buildable_front_to_back_m
        ), plot_id

        named = [(u.unit_id, u.rect) for u in layout.units]
        named += [("core", layout.core), ("landing", layout.landing)]
        named += [(f"unassigned{i}", r) for i, r in enumerate(layout.unassigned)]

        for name, r in named:    # inside the outer walls
            assert r.x0 >= te - TOL and r.y0 >= te - TOL, (plot_id, name, r)
            assert r.x1 <= plate.width - te + TOL and r.y1 <= plate.depth - te + TOL, (plot_id, name, r)
            assert r.width > 0 and r.depth > 0, (plot_id, name, r)
        for i, (a_name, a) in enumerate(named):   # nothing overlaps
            for b_name, b in named[i + 1:]:
                assert _overlap(a, b) == 0.0, (plot_id, a_name, b_name)

        # a separating wall between every unit and each other unit / landing / core
        for u in layout.units:
            others = [(n, r) for n, r in named if n != u.unit_id and not n.startswith("unassigned")]
            for name, r in others:
                assert _gap(u.rect, r) >= ts - TOL, (plot_id, u.unit_id, name, _gap(u.rect, r))

        # every unit reaches the street or the rear facade (side walls are blind)
        for u in layout.units:
            on_street = abs(u.rect.y0 - te) < TOL
            on_rear = abs(u.rect.y1 - (plate.depth - te)) < TOL
            assert on_street or on_rear, (plot_id, u.unit_id)
            assert set(u.facades) <= {"street", "rear"} and u.facades, (plot_id, u.facades)
            if "rear" in u.facades:
                assert brief.site.rear_setback_m > 0, plot_id
    _pass("test_geometry_is_sound_when_rechecked_independently")


def test_rules_of_the_brief_are_respected():
    brief, _, layout, _ = _generate("CASA-MAA-002")
    dmin = _rule(brief, "unit_placement", "unit_min_depth_m")
    dmax = _rule(brief, "unit_placement", "unit_max_depth_m")
    max_travel = _rule(brief, "circulation", "max_travel_distance_m")
    min_width = _rule(brief, "circulation", "corridor_min_clear_width_m")
    for u in layout.units:
        assert dmin - TOL <= u.depth_from_facade_m <= dmax + TOL, (u.unit_id, u.depth_from_facade_m)
        assert u.landing_contact_m >= DOOR_CONTACT_MIN_M - TOL, (u.unit_id, u.landing_contact_m)
        assert u.travel_distance_to_stair_m <= max_travel + TOL, (u.unit_id,)
        # the assumed door lies on the landing's edge
        lx0, lx1, ly0, ly1 = layout.landing.x0, layout.landing.x1, layout.landing.y0, layout.landing.y1
        x, y = u.door
        assert lx0 - TOL <= x <= lx1 + TOL and ly0 - TOL <= y <= ly1 + TOL, (u.unit_id, u.door)
    assert min(layout.landing.width, layout.landing.depth) >= min_width - TOL
    sizes = sorted((layout.core.width, layout.core.depth))
    wanted = sorted((_rule(brief, "core", "core_width_m"), _rule(brief, "core", "core_depth_m")))
    assert all(abs(a - b) < TOL for a, b in zip(sizes, wanted)), (sizes, wanted)
    # the core opens onto the landing
    assert abs(layout.core.y0 - layout.landing.y1) < TOL
    _pass("test_rules_of_the_brief_are_respected")


def test_area_schedule_accounts_for_the_whole_floor():
    """Nothing is hidden: units + core + landing + unassigned + walls = plate."""
    for plot_id in ("CASA-MAA-002", "CASA-MAA-001"):
        _, result, layout, qc = _generate(plot_id)
        s = layout.area_schedule
        total = (s["units_net_m2"] + s["stair_core_m2"] + s["landing_m2"]
                 + s["unassigned_common_area_m2"] + s["walls_m2"])
        assert abs(total - s["floor_plate_m2"]) < 0.02, (plot_id, s)
        assert s["walls_m2"] > 0 and s["unassigned_common_area_m2"] >= 0, (plot_id, s)
        assert abs(s["unassigned_common_area_m2"] - sum(r.area for r in layout.unassigned)) < 0.01
        # the unassigned area is stated to the reviewer, and routes the plan to review
        assert any("Unassigned common area" in w for w in result["levels"][0]["warnings"]), plot_id
        assert qc.requires_architect_review and qc.generator_warnings, plot_id
    _pass("test_area_schedule_accounts_for_the_whole_floor")


def test_small_plot_uses_street_to_rear_units():
    """CASA-MAA-001 (16 x 8 m, two studios): too shallow for two rows, so the
    two units run from the street to the rear on either side of the core."""
    _, _, layout, qc = _generate("CASA-MAA-001")
    assert layout.placed and layout.front_units == 0, layout.unplaced_reasons
    assert [u.row for u in layout.units] == ["through", "through"], [u.row for u in layout.units]
    assert all(set(u.facades) == {"street", "rear"} for u in layout.units)
    assert qc.passed, [(f.check, f.message) for f in qc.findings]
    _pass("test_small_plot_uses_street_to_rear_units")


def test_unplaceable_program_is_reported_not_drawn():
    """CASA-MAA-003: CES-governed footprint (no shape) and 12 units on a floor.
    The generator must say so; QC must fail it; nothing may be drawn."""
    _, result, layout, qc = _generate("CASA-MAA-003")
    assert not layout.placed and layout.units == [] and layout.core is None
    reasons = " ".join(layout.unplaced_reasons)
    assert "not its shape" in reasons and "at most 4" in reasons, reasons
    level = result["levels"][0]
    assert level["units"] == [] and sum(u["count"] for u in level["unplaced_units"]) == 12, level
    assert not qc.passed, "QC must fail a level whose units were not placed"
    assert any(f.check == "program.unplaced_units" and f.severity == "fail" for f in qc.findings)
    svg = render_floor_plan_svg(layout, "t")
    assert "NOT PLACED" in svg, "the drawing must say nothing was placed"
    _pass("test_unplaceable_program_is_reported_not_drawn")


def test_generator_never_changes_the_program_to_make_it_fit():
    """Doubling every unit's target area makes the floor impossible. The
    generator must report the units as unplaced -- not shrink them."""
    brief = _brief("CASA-MAA-002")
    levels = []
    for l in brief.levels:
        units = [dataclasses.replace(u, target_net_area_m2=u.target_net_area_m2 * 2) for u in l.units]
        levels.append(dataclasses.replace(l, units=units))
    big = dataclasses.replace(brief, levels=levels)
    result, layouts = generate_geometry_result(big)
    assert not layouts[0].placed, "an oversized program was drawn"
    assert result["levels"][0]["units"] == []
    assert sum(u["count"] for u in result["levels"][0]["unplaced_units"]) == 4
    _pass("test_generator_never_changes_the_program_to_make_it_fit")


def test_layout_follows_the_wall_rules():
    """Thicker walls in the rule library move the blocks; areas stay exact."""
    _, _, thin, _ = _generate("CASA-MAA-002")
    brief, _, thick, qc = _generate("CASA-MAA-002", {
        "walls.unit_separating_wall_thickness_m": 0.3, "walls.exterior_wall_thickness_m": 0.4,
    })
    assert thick.placed, thick.unplaced_reasons
    assert abs(thick.units[0].rect.x0 - 0.4) < TOL and abs(thin.units[0].rect.x0 - 0.25) < TOL
    front = [u for u in thick.units if u.row == "front"]
    assert abs(_gap(front[0].rect, front[1].rect) - 0.3) < TOL, _gap(front[0].rect, front[1].rect)
    assert [round(u.rect.area, 2) for u in thick.units] == [round(u.rect.area, 2) for u in thin.units]
    assert thick.area_schedule["walls_m2"] > thin.area_schedule["walls_m2"]
    assert qc.passed
    _pass("test_layout_follows_the_wall_rules")


def test_same_brief_gives_the_same_plan():
    _, a, _, _ = _generate("CASA-MAA-002")
    _, b, _, _ = _generate("CASA-MAA-002")
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    _pass("test_same_brief_gives_the_same_plan")


def test_svg_and_rhino_job_show_the_same_plan():
    _, _, layout, _ = _generate("CASA-MAA-002")
    svg = render_floor_plan_svg(layout, "CASA-MAA-002 test", ["status line"])
    job = build_rhino_job(layout, "CASA-MAA-002 test", ["status line"])
    assert svg.startswith("<svg") and "CASA-MAA-002 test" in svg and "status line" in svg
    for u in layout.units:
        assert u.unit_id in svg and f"{u.rect.area:.2f} m²" in svg, u.unit_id
    assert "Unassigned" in svg and "STREET" in svg and "Area schedule" in svg
    kinds = [s["layer"] for s in job["shapes"]]
    assert kinds.count("unit_frame") == 4 and kinds.count("unit") == 0, kinds
    assert kinds.count("core") == 1 and kinds.count("landing") == 1, kinds
    n_rooms = sum(len(r.rooms) for r in layout.rooms.values())
    n_windows = sum(1 for r in layout.rooms.values() for room in r.rooms if room.window)
    assert kinds.count("room") == n_rooms == 19, (kinds.count("room"), n_rooms)
    assert len(job["windows"]) == n_windows == 7, (len(job["windows"]), n_windows)
    assert kinds.count("unassigned") == len(layout.unassigned), kinds
    assert len(job["doors"]) == 1, job["doors"]          # the stair door marker only
    n_doors = sum(len(r.doors) for r in layout.rooms.values())
    n_leaves = sum(1 for r in layout.rooms.values() for d in r.doors if d.leaf is not None)
    assert len(job["door_openings"]) == n_doors == 17, (len(job["door_openings"]), n_doors)
    assert len(job["door_lines"]) == 2 * n_leaves == 30, len(job["door_lines"])  # leaf + swing
    assert job["dimension_lines"] and job["dimension_labels"]
    assert svg.count("<polyline") == n_leaves, svg.count("<polyline")
    for shape in job["shapes"]:
        for line in shape["label_lines"]:
            assert line in svg, line                      # same labels in both drawings
    json.dumps(job)                                       # the job must be plain JSON
    _pass("test_svg_and_rhino_job_show_the_same_plan")


# --- rooms inside the units (dar_ai/room_layout.py) ------------------------------


def _rooms_by_type(unit_rooms) -> dict:
    counts: dict[str, int] = {}
    for room in unit_rooms.rooms:
        counts[room.room_type] = counts.get(room.room_type, 0) + 1
    return counts


def test_rooms_fill_each_unit_exactly_without_overlap():
    for plot_id in ("CASA-MAA-002", "CASA-MAA-001"):
        brief, _, layout, _ = _generate(plot_id)
        tp = _rule(brief, "walls", "interior_wall_thickness_m")
        for u in layout.units:
            unit_rooms = layout.rooms[u.unit_id]
            assert unit_rooms.template is not None, (plot_id, u.unit_id, unit_rooms.warnings)
            rooms = unit_rooms.rooms
            for room in rooms:                       # inside the unit block
                r = room.rect
                assert r.x0 >= u.rect.x0 - TOL and r.x1 <= u.rect.x1 + TOL, (plot_id, u.unit_id, room.label)
                assert r.y0 >= u.rect.y0 - TOL and r.y1 <= u.rect.y1 + TOL, (plot_id, u.unit_id, room.label)
            for i, a in enumerate(rooms):
                for b in rooms[i + 1:]:
                    assert _overlap(a.rect, b.rect) == 0.0, (plot_id, u.unit_id, a.label, b.label)
                    # a partition between two rooms, except the open kitchen zone,
                    # which is part of the main room
                    is_open_pair = {a.room_type, b.room_type} == {"main_room", "kitchen_open"}
                    if not is_open_pair:
                        assert _gap(a.rect, b.rect) >= tp - TOL, (
                            plot_id, u.unit_id, a.label, b.label, _gap(a.rect, b.rect)
                        )
            # rooms + partitions = the unit block: the program's net area is untouched
            total = sum(room.rect.area for room in rooms) + unit_rooms.partitions_area_m2
            assert abs(total - u.rect.area) < 1e-6, (plot_id, u.unit_id, total, u.rect.area)
            assert 0 < unit_rooms.partitions_area_m2 < 0.08 * u.rect.area, (
                plot_id, u.unit_id, unit_rooms.partitions_area_m2
            )
    _pass("test_rooms_fill_each_unit_exactly_without_overlap")


def test_each_unit_has_the_rooms_of_its_room_list():
    brief, result, layout, qc = _generate("CASA-MAA-002")
    by_type = {u.typology_id: _rooms_by_type(layout.rooms[u.unit_id]) for u in layout.units}
    assert by_type["apartment_2BR"] == {
        "living": 1, "bedroom": 2, "hall": 1, "kitchen": 1, "bathroom": 1, "toilet": 1,
    }, by_type["apartment_2BR"]
    assert by_type["apartment_1BR"] == {
        "living": 1, "bedroom": 1, "hall": 1, "kitchen": 1, "bathroom": 1, "toilet": 1,
    }, by_type["apartment_1BR"]
    assert by_type["studio"] == {"main_room": 1, "kitchen_open": 1, "bathroom": 1}, by_type["studio"]
    # QC ran the room checks on every unit and found nothing
    assert qc.passed and not qc.findings, [(f.check, f.message) for f in qc.findings]
    assert not any("reported no rooms" in n for n in qc.not_checked), qc.not_checked
    assert all(u["rooms"] for u in result["levels"][0]["units"])
    _pass("test_each_unit_has_the_rooms_of_its_room_list")


def test_rooms_meet_the_minimums_of_the_brief():
    brief, _, layout, _ = _generate("CASA-MAA-002")
    rr = {name: rule.value for name, rule in brief.rules["room_rules"].items()}
    minimums = {
        "bedroom": (rr["bedroom_min_area_m2"], rr["bedroom_min_width_m"]),
        "living": (rr["living_min_area_m2"], rr["living_min_width_m"]),
        "kitchen": (rr["kitchen_min_area_m2"], rr["kitchen_min_width_m"]),
        "bathroom": (rr["bathroom_min_area_m2"], rr["bathroom_min_width_m"]),
        "toilet": (rr["toilet_min_area_m2"], rr["toilet_min_width_m"]),
        "main_room": (rr["main_room_min_area_m2"], rr["main_room_min_width_m"]),
        "hall": (0.0, rr["hall_min_width_m"]),
    }
    for unit_rooms in layout.rooms.values():
        for room in unit_rooms.rooms:
            if room.room_type not in minimums:
                continue
            area, width = minimums[room.room_type]
            assert room.rect.area >= area - 1e-6, (unit_rooms.unit_id, room.label, room.rect.area)
            assert room.min_width >= width - 1e-6, (unit_rooms.unit_id, room.label, room.min_width)
    _pass("test_rooms_meet_the_minimums_of_the_brief")


def test_daylit_rooms_have_a_window_on_their_facade():
    brief, _, layout, _ = _generate("CASA-MAA-002")
    ratio = _rule(brief, "daylight_openings", "min_window_to_floor_area_ratio")
    height = _rule(brief, "daylight_openings", "window_height_m")
    te = _rule(brief, "walls", "exterior_wall_thickness_m")
    for u in layout.units:
        facade_y = te if u.row == "front" else layout.plate.depth - te
        for room in layout.rooms[u.unit_id].rooms:
            if room.room_type in ("living", "bedroom", "main_room"):
                assert room.window is not None, (u.unit_id, room.label)
                (x0, y0), (x1, y1) = room.window
                assert abs(y0 - facade_y) < TOL and abs(y1 - facade_y) < TOL, (u.unit_id, room.label)
                assert room.rect.x0 - TOL <= x0 < x1 <= room.rect.x1 + TOL, (u.unit_id, room.label)
                assert abs(room.window_area_m2 - (x1 - x0) * height) < 1e-6
                assert room.window_area_m2 >= ratio * room.rect.area - 1e-6, (u.unit_id, room.label)
            else:
                assert room.window is None and room.window_area_m2 == 0, (u.unit_id, room.label)
    _pass("test_daylit_rooms_have_a_window_on_their_facade")


def test_entrance_opens_into_the_living_room_or_the_entry_zone():
    _, _, layout, _ = _generate("CASA-MAA-002")
    for u in layout.units:
        x = min(max(u.door[0], u.rect.x0), u.rect.x1)
        y = min(max(u.door[1], u.rect.y0), u.rect.y1)
        entered = [
            room.room_type for room in layout.rooms[u.unit_id].rooms
            if room.rect.x0 - TOL <= x <= room.rect.x1 + TOL
            and room.rect.y0 - TOL <= y <= room.rect.y1 + TOL
        ]
        expected = "kitchen_open" if u.typology_id == "studio" else "living"
        assert entered == [expected], (u.unit_id, entered)
    _pass("test_entrance_opens_into_the_living_room_or_the_entry_zone")


def test_every_room_has_a_door_and_can_be_reached():
    from dar_ai.room_layout import unreachable_rooms
    for plot_id in ("CASA-MAA-002", "CASA-MAA-001"):
        brief, result, layout, _ = _generate(plot_id)
        door_w = _rule(brief, "room_rules", "internal_door_width_m")
        for u in layout.units:
            unit_rooms = layout.rooms[u.unit_id]
            assert unreachable_rooms(unit_rooms) == [], (plot_id, u.unit_id)
            entrances = [d for d in unit_rooms.doors if d.kind == "entrance"]
            assert len(entrances) == 1 and entrances[0].connects[0] == "landing", (plot_id, u.unit_id)
            keys = {room.key for room in unit_rooms.rooms}
            linked = {k for d in unit_rooms.doors for k in d.connects}
            linked |= {k for pair in unit_rooms.open_connections for k in pair}
            assert keys <= linked, (plot_id, u.unit_id, keys - linked)
            for d in unit_rooms.doors:
                assert set(d.connects) <= keys | {"landing"}, (plot_id, u.unit_id, d.connects)
                assert d.width <= door_w + TOL and d.width >= 0.7, (plot_id, u.unit_id, d.connects, d.width)
                # the opening lies in a wall: it overlaps no room, the landing or the core
                solids = [room.rect for room in unit_rooms.rooms] + [layout.landing, layout.core]
                assert all(_overlap(d.gap, r) == 0.0 for r in solids), (plot_id, u.unit_id, d.connects)
                if d.leaf is not None:      # the leaf is as long as the door is wide
                    (hx, hy), (tx, ty) = d.leaf
                    assert abs(((tx - hx) ** 2 + (ty - hy) ** 2) ** 0.5 - d.width) < 1e-6
                    # and swings inside the room it opens into
                    room = next(r for r in unit_rooms.rooms if r.key == d.connects[1])
                    assert room.rect.x0 - TOL <= tx <= room.rect.x1 + TOL, (plot_id, u.unit_id, d.connects)
                    assert room.rect.y0 - TOL <= ty <= room.rect.y1 + TOL, (plot_id, u.unit_id, d.connects)
            # the entrance is where the block layout assumed it
            gap = entrances[0].gap
            assert gap.x0 - 0.2 - TOL <= u.door[0] <= gap.x1 + 0.2 + TOL, (plot_id, u.unit_id)
            assert gap.y0 - 0.2 - TOL <= u.door[1] <= gap.y1 + 0.2 + TOL, (plot_id, u.unit_id)
        extra = result["levels"][0]["_layout"]["units"]
        assert all(extra[u.unit_id]["doors"] for u in layout.units), plot_id

    # removing the bathroom door cuts the bathroom off -- the check must see it
    _, _, layout, _ = _generate("CASA-MAA-002")
    studio = layout.rooms[next(u.unit_id for u in layout.units if u.typology_id == "studio")]
    cut = dataclasses.replace(studio, doors=[d for d in studio.doors if "bathroom#1" not in d.connects])
    assert unreachable_rooms(cut) == ["bathroom#1"], unreachable_rooms(cut)
    _pass("test_every_room_has_a_door_and_can_be_reached")


def test_dimension_chains_add_up_to_the_plate():
    from dar_ai.floorplan_drawing import plan_dimensions
    _, _, layout, _ = _generate("CASA-MAA-002")
    lines, labels = plan_dimensions(layout)
    plate = layout.plate
    texts = [t for t, *_ in labels]
    assert f"{plate.width:.2f}" in texts and f"{plate.depth:.2f}" in texts, texts
    # each chain's main line spans the whole plate, outside it
    spans = [l for l in lines if abs(l[2] - l[0]) > 1 or abs(l[3] - l[1]) > 1]
    assert len(spans) == 6, len(spans)
    for x0, y0, x1, y1 in spans:
        if abs(y1 - y0) < TOL:      # horizontal chain
            assert (x0, x1) == (plate.x0, plate.x1) and (y0 < plate.y0 or y0 > plate.y1), (x0, y0, x1, y1)
        else:
            assert (y0, y1) == (plate.y0, plate.y1) and (x0 < plate.x0 or x0 > plate.x1), (x0, y0, x1, y1)
    # the street chain shows the widths of the rooms on the street wall
    street = sorted(float(t) for t, x, y, vertical in labels
                    if not vertical and abs(y - (plate.y0 - 0.55)) < TOL)
    rooms_on_street = sorted(
        round(room.rect.width, 2) for u in layout.units if u.row == "front"
        for room in layout.rooms[u.unit_id].rooms if abs(room.rect.y0 - u.rect.y0) < TOL
    )
    assert street == rooms_on_street, (street, rooms_on_street)
    _pass("test_dimension_chains_add_up_to_the_plate")


def test_unit_that_fits_no_room_template_gets_no_rooms_and_a_warning():
    """A 4 m hall cannot fit: the apartments must come back WITHOUT rooms and
    with a warning -- never with rooms below their minimums."""
    _, result, layout, qc = _generate("CASA-MAA-002", {"room_rules.hall_min_width_m": 4.0})
    assert layout.placed
    for u in layout.units:
        unit_rooms = layout.rooms[u.unit_id]
        if u.typology_id == "studio":
            assert unit_rooms.template == "studio", unit_rooms.warnings
        else:
            assert unit_rooms.template is None and unit_rooms.rooms == [], u.unit_id
            assert any("rooms not drawn" in w for w in unit_rooms.warnings), unit_rooms.warnings
    assert sum("rooms not drawn" in w for w in result["levels"][0]["warnings"]) == 2
    assert any("reported no rooms" in n for n in qc.not_checked), qc.not_checked
    assert qc.requires_architect_review
    _pass("test_unit_that_fits_no_room_template_gets_no_rooms_and_a_warning")


if __name__ == "__main__":
    tests = [
        test_casa_maa_002_places_the_exact_program_and_passes_qc,
        test_geometry_is_sound_when_rechecked_independently,
        test_rules_of_the_brief_are_respected,
        test_area_schedule_accounts_for_the_whole_floor,
        test_small_plot_uses_street_to_rear_units,
        test_unplaceable_program_is_reported_not_drawn,
        test_generator_never_changes_the_program_to_make_it_fit,
        test_layout_follows_the_wall_rules,
        test_same_brief_gives_the_same_plan,
        test_svg_and_rhino_job_show_the_same_plan,
        test_rooms_fill_each_unit_exactly_without_overlap,
        test_each_unit_has_the_rooms_of_its_room_list,
        test_rooms_meet_the_minimums_of_the_brief,
        test_daylit_rooms_have_a_window_on_their_facade,
        test_entrance_opens_into_the_living_room_or_the_entry_zone,
        test_every_room_has_a_door_and_can_be_reached,
        test_dimension_chains_add_up_to_the_plate,
        test_unit_that_fits_no_room_template_gets_no_rooms_and_a_warning,
    ]

    failures = []
    for test_fn in tests:
        try:
            test_fn()
        except AssertionError as e:
            _fail(test_fn.__name__, e)
            failures.append(test_fn.__name__)
        except Exception as e:  # noqa: BLE001 -- surface any unexpected error too
            _fail(test_fn.__name__, e)
            failures.append(test_fn.__name__)

    print()
    if failures:
        print(f"{_RED}{_BOLD}{len(failures)} of {len(tests)} tests FAILED{_RESET}: "
              f"{', '.join(failures)}")
        sys.exit(1)
    print(f"{_GREEN}{_BOLD}All {len(tests)} tests passed{_RESET} -- block floor-plan generator.")
