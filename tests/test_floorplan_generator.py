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


def _not_depth(qc):
    """Every finding, as (check, severity, message). The name dates from
    Bucket 16, when the room-depth check (art. 63) was known to fail; since
    Bucket 17 the layouts meet it, so it is no longer excluded."""
    return [(f.check, f.severity, f.message) for f in qc.findings]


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

    assert qc.passed and qc.fail_count == 0 and qc.warning_count == 0, _not_depth(qc)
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
    assert _not_depth(qc) == [], _not_depth(qc)
    _pass("test_small_plot_uses_street_to_rear_units")


def test_unplaceable_program_is_reported_not_drawn():
    """CASA-MAA-007 (20 x 10 m, 3 units): no landing or corridor arrangement
    respects the rules (it misses by centimetres). The generator must say so;
    QC must fail it; nothing may be drawn."""
    _, result, layout, qc = _generate("CASA-MAA-007")
    assert not layout.placed and layout.units == [] and layout.core is None
    reasons = " ".join(layout.unplaced_reasons)
    assert reasons.startswith("no arrangement fits:") and "corridor" in reasons, reasons
    level = result["levels"][0]
    assert level["units"] == [] and sum(u["count"] for u in level["unplaced_units"]) == 3, level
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
    assert _not_depth(qc) == [], _not_depth(qc)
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
    n_shafts = sum(1 for r in layout.rooms.values() for room in r.rooms if room.room_type == "shaft")
    n_rooms = sum(len(r.rooms) for r in layout.rooms.values()) - n_shafts
    n_windows = sum(1 for r in layout.rooms.values() for room in r.rooms if room.window)
    assert kinds.count("room") == n_rooms == 27, (kinds.count("room"), n_rooms)
    assert kinds.count("shaft") == n_shafts == 4, kinds.count("shaft")
    option_windows = sum(1 for o in layout.options for room in o.rooms.rooms if room.window)
    assert (n_windows, option_windows) == (11, 2), (n_windows, option_windows)
    assert len(job["windows"]) == n_windows + option_windows, len(job["windows"])
    assert kinds.count("unassigned") == len(layout.unassigned), kinds
    assert len(job["doors"]) == 0, job["doors"]          # stair doors are real doors now
    from dar_ai.floorplan_drawing import plan_door_symbols
    all_doors = plan_door_symbols(layout)
    n_leaves = sum(1 for d in all_doors if d.leaf is not None)
    # 23 doors inside the flats + the stair door + the option studio's 3 doors
    # (its entrance replaces the common door into the area it would occupy)
    flat_doors = sum(len(r.doors) for r in layout.rooms.values())
    option_doors = sum(len(o.rooms.doors) for o in layout.options)
    assert (flat_doors, option_doors) == (23, 3), (flat_doors, option_doors)
    assert len(job["door_openings"]) == len(all_doors) == 27, (len(job["door_openings"]), len(all_doors))
    assert {d.kind for d in layout.common_doors} == {"stair", "common"}, layout.common_doors
    assert len(job["door_lines"]) == 2 * n_leaves, len(job["door_lines"])  # leaf + swing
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
    """The rooms of each room list, plus what the layout adds: a hall (an
    entry in a studio), a ventilation shaft for the wet rooms and a storage
    cupboard with the spare length of the back band."""
    brief, result, layout, qc = _generate("CASA-MAA-002")
    by_type = {u.typology_id: _rooms_by_type(layout.rooms[u.unit_id]) for u in layout.units}
    # two halls in each apartment since Bucket 17: the night hall and the
    # entrance hall behind the (depth-capped) living room
    assert by_type["apartment_2BR"] == {
        "living": 1, "bedroom": 2, "hall": 2, "kitchen": 1, "bathroom": 1, "toilet": 1,
        "shaft": 1, "storage": 1,
    }, by_type["apartment_2BR"]
    assert by_type["apartment_1BR"] == {
        "living": 1, "bedroom": 1, "hall": 2, "kitchen": 1, "bathroom": 1, "toilet": 1,
        "shaft": 1, "storage": 1,
    }, by_type["apartment_1BR"]
    assert by_type["studio"] == {"main_room": 1, "kitchen_open": 1, "hall": 1, "bathroom": 1,
                                 "shaft": 1, "storage": 1}, by_type["studio"]
    # QC ran the room checks on every unit: only the known room-depth findings
    assert _not_depth(qc) == [], _not_depth(qc)
    assert not any("reported no rooms" in n for n in qc.not_checked), qc.not_checked
    assert all(u["rooms"] for u in result["levels"][0]["units"])
    # the shaft is not a room in the Geometry Result; it is reported per unit
    for u in result["levels"][0]["units"]:
        assert all(r["room_type"] != "shaft" for r in u["rooms"])
        (shaft,) = u["ventilation_shafts"]       # one per flat, at least 0.80 x 1.00 m
        assert shaft["width_m"] == 0.8 and shaft["depth_m"] >= 1.0, u["ventilation_shafts"]
        assert u["has_entrance_door"] is True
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
    """Bucket 16 (Arrete Municipal Permanent arts. 32, 63): every living room,
    bedroom, main room and KITCHEN has a window on its facade; every bathroom
    and WC has a window or shares a wall with a shaft of the minimum section;
    halls, storage and shafts have none."""
    for plot_id in ("CASA-MAA-002", "CASA-MAA-001", "CASA-MAA-008", "SALE-TAB-001"):
        brief, result, layout, _ = _generate(plot_id)
        ratio = _rule(brief, "daylight_openings", "min_window_to_floor_area_ratio")
        height = _rule(brief, "daylight_openings", "window_height_m")
        kit_win = _rule(brief, "daylight_openings", "kitchen_min_window_area_m2")
        sw = _rule(brief, "daylight_openings", "ventilation_shaft_min_width_m")
        sd = _rule(brief, "daylight_openings", "ventilation_shaft_min_depth_m")
        te = _rule(brief, "walls", "exterior_wall_thickness_m")
        for u in layout.units:
            rooms = layout.rooms[u.unit_id].rooms
            assert rooms, (plot_id, u.unit_id)
            shafts = [r for r in rooms if r.room_type == "shaft"]
            for sh in shafts:
                assert min(sh.rect.width, sh.rect.depth) >= sw - TOL
                assert max(sh.rect.width, sh.rect.depth) >= sd - TOL
            for room in rooms:
                if room.room_type in ("living", "bedroom", "main_room", "kitchen", "kitchen_open"):
                    assert room.vent == "facade" and room.window is not None, (plot_id, u.unit_id, room.label)
                    (x0, y0), (x1, y1) = room.window
                    assert abs(y0 - te) < TOL or abs(y0 - (layout.plate.depth - te)) < TOL, (plot_id, room.label)
                    assert room.rect.x0 - TOL <= x0 < x1 <= room.rect.x1 + TOL, (plot_id, u.unit_id, room.label)
                    assert abs(room.window_area_m2 - (x1 - x0) * height) < 1e-6
                    need = ratio * room.rect.area
                    if room.room_type.startswith("kitchen"):
                        need = max(need, kit_win)
                    assert room.window_area_m2 >= need - 1e-6, (plot_id, u.unit_id, room.label)
                elif room.room_type in ("bathroom", "toilet"):
                    assert room.vent in ("facade", "light_well", "shaft"), (plot_id, u.unit_id, room.label)
                    if room.vent == "shaft":
                        assert any(abs(_gap(room.rect, sh.rect) - _rule(brief, "walls", "interior_wall_thickness_m")) < 1e-6
                                   for sh in shafts), (plot_id, u.unit_id, room.label)
                else:
                    assert room.window is None and room.window_area_m2 == 0, (plot_id, u.unit_id, room.label)
        # the Geometry Result says the same
        for ru in result["levels"][0]["units"]:
            for r in ru["rooms"]:
                if r["room_type"] in ("bathroom", "toilet"):
                    assert r["opens_onto"] in ("facade", "light_well", "shaft"), (plot_id, r)
                if r["room_type"].startswith("kitchen"):
                    assert r["has_facade_opening"] and r["opens_onto"] == "facade", (plot_id, r)
    _pass("test_daylit_rooms_have_a_window_on_their_facade")


def test_entrance_opens_into_the_living_room_or_the_entry_zone():
    """The entrance opens into the living room ("apartment" template on a
    floor shallow enough for a full-depth living room) or into a hall / entry
    (an entrance hall behind a depth-capped living room, "apartment_deep",
    "apartment_through", "studio")."""
    for plot_id in ("CASA-MAA-002", "CASA-MAA-008"):
        _, _, layout, _ = _generate(plot_id)
        for u in layout.units:
            unit_rooms = layout.rooms[u.unit_id]
            entrance = next(d for d in unit_rooms.doors if d.kind == "entrance")
            entered = next(r for r in unit_rooms.rooms if r.key == entrance.connects[1])
            has_entry_hall = sum(1 for r in unit_rooms.rooms if r.room_type == "hall") > 1
            expected = ("living" if unit_rooms.template == "apartment" and not has_entry_hall
                        else "hall")
            assert entered.room_type == expected, (plot_id, u.unit_id, unit_rooms.template, entered.key)
            # the unit's door point is on that entrance
            g = entrance.gap
            assert g.x0 - 0.25 <= u.door[0] <= g.x1 + 0.25 and g.y0 - 0.25 <= u.door[1] <= g.y1 + 0.25, \
                (plot_id, u.unit_id, u.door, g)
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
            keys = {room.key for room in unit_rooms.rooms if room.room_type != "shaft"}
            linked = {k for d in unit_rooms.doors for k in d.connects}
            linked |= {k for pair in unit_rooms.open_connections for k in pair}
            assert keys <= linked, (plot_id, u.unit_id, keys - linked)
            for d in unit_rooms.doors:
                assert set(d.connects) <= keys | {"landing"}, (plot_id, u.unit_id, d.connects)
                assert d.width <= door_w + TOL and d.width >= 0.7, (plot_id, u.unit_id, d.connects, d.width)
                # no door into a shaft; no WC door into a kitchen or a habitable room (art. 73)
                types = {room.key: room.room_type for room in unit_rooms.rooms}
                assert "shaft" not in {types.get(k) for k in d.connects}, (plot_id, u.unit_id, d.connects)
                if "toilet" in {types.get(k) for k in d.connects}:
                    other = [types.get(k) for k in d.connects if types.get(k) != "toilet"]
                    assert other == ["hall"], (plot_id, u.unit_id, d.connects)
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
    """A 30 m2 minimum kitchen fits no apartment layout. Since Bucket 16 a flat
    without rooms (hence without an entrance door, light or air) is NEVER
    drawn: the floor is refused, with the room reasons, and QC fails it."""
    from dar_ai.room_layout import layout_unit_rooms
    brief, result, layout, qc = _generate("CASA-MAA-002", {"room_rules.kitchen_min_area_m2": 30.0})
    assert not layout.placed and layout.units == []
    reasons = " ".join(layout.unplaced_reasons)
    assert "rooms not drawn" in reasons and "Apartment" in reasons, reasons
    assert not qc.passed and any(f.check == "program.unplaced_units" for f in qc.findings)
    # the room layout itself returns no rooms and says why -- never rooms below a minimum
    _, _, ok, _ = _generate("CASA-MAA-002")
    flat = next(u for u in ok.units if u.typology_id == "apartment_2BR")
    rooms = layout_unit_rooms(brief, flat, ok.landing)
    assert rooms.template is None and rooms.rooms == [] and rooms.doors == []
    assert any("rooms not drawn" in w for w in rooms.warnings), rooms.warnings
    _pass("test_unit_that_fits_no_room_template_gets_no_rooms_and_a_warning")


def _check_floor_geometry(brief, layout, label):
    """Independent geometry check: everything inside the walls, nothing overlaps,
    a separating wall between units and everything else."""
    te = _rule(brief, "walls", "exterior_wall_thickness_m")
    ts = _rule(brief, "walls", "unit_separating_wall_thickness_m")
    plate = layout.plate
    named = [(u.unit_id, u.rect) for u in layout.units]
    named += [("core", layout.core), ("corridor", layout.landing)]
    named += [(f"core{i}", r) for i, r in enumerate(layout.extra_cores)]
    named += [(f"circ{i}", r) for i, r in enumerate(layout.circulation_extra)]
    named += [(f"unassigned{i}", r) for i, r in enumerate(layout.unassigned)]
    named += [(f"well{i}", r) for i, r in enumerate(layout.light_wells)]
    for name, r in named:
        assert r.x0 >= te - TOL and r.y0 >= te - TOL, (label, name, r)
        assert r.x1 <= plate.width - te + TOL and r.y1 <= plate.depth - te + TOL, (label, name, r)
    for i, (a_name, a) in enumerate(named):
        for b_name, b in named[i + 1:]:
            assert _overlap(a, b) == 0.0, (label, a_name, b_name)
    for u in layout.units:
        for name, r in named:
            if name != u.unit_id and not name.startswith(("unassigned", "well")):
                assert _gap(u.rect, r) >= ts - TOL, (label, u.unit_id, name, _gap(u.rect, r))
        # rooms inside the unit, none overlapping
        rooms = layout.rooms[u.unit_id].rooms
        for room in rooms:
            assert u.rect.x0 - TOL <= room.rect.x0 and room.rect.x1 <= u.rect.x1 + TOL, (label, u.unit_id)
            assert u.rect.y0 - TOL <= room.rect.y0 and room.rect.y1 <= u.rect.y1 + TOL, (label, u.unit_id)
        for i, a in enumerate(rooms):
            for b in rooms[i + 1:]:
                assert _overlap(a.rect, b.rect) == 0.0, (label, u.unit_id, a.label, b.label)


def test_ces_footprint_gets_a_proposed_plate():
    """CASA-MAA-003: CES fixes 960 m2 inside a 40 x 26 m setback rectangle.
    The brief proposes full frontage, reduced depth: 40 x 24 m (its 12 flats
    no longer fit since Bucket 16 -- see test_casa_maa_003_needs_more_facade)."""
    brief, result, layout, qc = _generate("CASA-MAA-003")
    site = brief.site
    assert site.footprint_source == "ces" and site.plate_source == "ces_full_frontage_reduced_depth"
    assert (site.plate_street_frontage_m, site.plate_front_to_back_m) == (40.0, 24.0)
    assert abs(site.plate_street_frontage_m * site.plate_front_to_back_m - site.footprint_area_m2) < 1e-6
    assert (layout.plate.width, layout.plate.depth) == (40.0, 24.0)
    assert layout.rear_facade, "the reduced depth leaves open ground behind the plate"
    assert brief.rules["unit_placement"]["ces_footprint_shape"].status == "estimated"
    # a setback-governed plot keeps its rectangle
    brief2, _, layout2, _ = _generate("CASA-MAA-002")
    assert brief2.site.plate_source == "setback_rectangle"
    assert (layout2.plate.width, layout2.plate.depth) == (24.0, 14.0)
    _pass("test_ces_footprint_gets_a_proposed_plate", "CASA-MAA-003 plate 40 x 24 m")


def test_double_loaded_corridor_lays_out_casa_maa_008():
    """CASA-MAA-008: 8 flats, more than max_units_per_landing -> a double-
    loaded corridor, street and rear rows, every flat with its rooms."""
    brief, result, layout, qc = _generate("CASA-MAA-008")
    assert brief.rules["circulation"]["corridor_typology"].value == "double_loaded"
    assert brief.rules["entrances"]["unit_access"].value == "from_corridor"
    assert layout.placed and layout.circulation_kind == "double_loaded", layout.unplaced_reasons
    level = next(l for l in brief.levels if l.level == layout.level)
    wanted = sorted((u.typology_id, float(u.target_net_area_m2)) for u in level.units for _ in range(u.count))
    assert sorted((u.typology_id, round(u.rect.area, 2)) for u in layout.units) == wanted
    dmin = _rule(brief, "unit_placement", "unit_min_depth_m")
    dmax = _rule(brief, "unit_placement", "unit_max_depth_m")
    max_travel = _rule(brief, "circulation", "max_travel_distance_m")
    assert {u.row for u in layout.units} == {"front", "rear"}
    for u in layout.units:
        assert dmin - TOL <= u.rect.depth <= dmax + TOL, (u.unit_id, u.rect.depth)
        assert u.travel_distance_to_stair_m <= max_travel + TOL, u.unit_id
        assert u.landing_contact_m >= DOOR_CONTACT_MIN_M - TOL, u.unit_id
        assert u.facades == (("street",) if u.row == "front" else ("rear",)), u.facades
        assert layout.rooms[u.unit_id].template, u.unit_id
    _check_floor_geometry(brief, layout, "CASA-MAA-008")
    assert _not_depth(qc) == [], _not_depth(qc)
    assert any("no window" in w and "Corridor layout" in w for w in layout.warnings)
    _pass("test_double_loaded_corridor_lays_out_casa_maa_008", f"{len(layout.units)} units")


def test_casa_maa_003_needs_more_facade():
    """CASA-MAA-003 (40 x 24 m plate, 12 flats): with every kitchen on a facade
    (Bucket 16) the flats need more facade than the street and rear walls
    offer in any arrangement. The floor is refused, with reasons -- never
    drawn with a flat that has no rooms, door or light."""
    brief, result, layout, qc = _generate("CASA-MAA-003")
    assert brief.rules["circulation"]["corridor_typology"].value == "double_loaded"
    assert not layout.placed, "drawn"
    reasons = " ".join(layout.unplaced_reasons)
    assert "corridor" in reasons or "rooms" in reasons, reasons
    assert not qc.passed
    _pass("test_casa_maa_003_needs_more_facade")


def test_single_loaded_corridor_on_a_shallow_plot():
    """SALE-TAB-001 (3 studios): the landing layout does not fit; a single-
    loaded corridor is a permitted alternative to the brief's preferred
    landing access: QC reports it as a warning, not a fail. (CASA-MAA-005,
    the earlier example, no longer fits since kitchens need the facade.)"""
    brief, result, layout, qc = _generate("SALE-TAB-001")
    assert brief.rules["circulation"]["corridor_typology"].value == "point_access"
    assert layout.placed and layout.circulation_kind == "single_loaded", layout.unplaced_reasons
    assert all(u.row == "front" and u.facades == ("street",) for u in layout.units)
    _check_floor_geometry(brief, layout, "SALE-TAB-001")
    assert [f for f in _not_depth(qc) if f[1] == "fail"] == []
    typ = [f for f in qc.findings if f.check == "circulation.typology"]
    assert typ and all(f.severity == "warning" for f in typ), typ
    assert all(r.template for r in layout.rooms.values()), "every unit gets its rooms"
    _, _, layout5, _ = _generate("CASA-MAA-005")
    assert not layout5.placed and "rooms need" in " ".join(layout5.unplaced_reasons), \
        layout5.unplaced_reasons
    _pass("test_single_loaded_corridor_on_a_shallow_plot")


def test_every_placed_plot_has_sound_geometry():
    import csv
    import glob
    placed = 0
    for path in sorted(glob.glob(str(ROOT / "data" / "plots" / "morocco" / "*" / "*.csv"))):
        for row in csv.DictReader(open(path, encoding="utf-8")):
            try:
                brief, _, layout, qc = _generate(row["plot_id"])
            except Exception:  # noqa: BLE001 -- a plot whose calculation itself is infeasible
                continue
            if not layout.placed:
                continue
            placed += 1
            _check_floor_geometry(brief, layout, row["plot_id"])
            assert [f for f in _not_depth(qc) if f[1] == "fail"] == [], (row["plot_id"], _not_depth(qc))
            # no flat without rooms, an entrance door, light or air
            for u in layout.units:
                ur = layout.rooms[u.unit_id]
                assert ur.template and any(d.kind == "entrance" for d in ur.doors), (row["plot_id"], u.unit_id)
    assert placed >= 13, placed
    _pass("test_every_placed_plot_has_sound_geometry", f"{placed} plots placed")


def test_wide_corridor_becomes_light_wells_with_windows():
    """CASA-MAA-008 (double-loaded): the corridor is narrowed to the 1.4 m
    minimum and the spare strip becomes light wells. Since Bucket 16 only
    bathrooms and WCs take a window onto a well: a well narrower than
    court_min_width_m (4 m, art. 31) may not light a kitchen."""
    brief, result, layout, qc = _generate("CASA-MAA-008")
    cw = _rule(brief, "circulation", "corridor_min_clear_width_m")
    lw = _rule(brief, "daylight_openings", "light_well_min_width_m")
    court = _rule(brief, "daylight_openings", "court_min_width_m")
    ts = _rule(brief, "walls", "unit_separating_wall_thickness_m")
    assert abs(layout.landing.depth - cw) < TOL, layout.landing.depth
    assert layout.light_wells, "no light wells"
    for w in layout.light_wells:
        assert w.width >= lw - TOL and w.depth >= lw - TOL, w
        assert min(w.width, w.depth) < court, "a well this wide would be a court"
    assert abs(sum(w.area for w in layout.light_wells) - layout.area_schedule["light_wells_m2"]) < 0.01
    _check_floor_geometry(brief, layout, "CASA-MAA-008")
    for u in layout.units:
        assert u.access is not None and u.landing_contact_m >= DOOR_CONTACT_MIN_M - TOL, u.unit_id
    well_windows = [(u, room) for u in layout.units for room in layout.rooms[u.unit_id].rooms
                    if room.window_through]
    assert well_windows, "no window onto a well"
    for u, room in well_windows:
        assert room.room_type in ("bathroom", "toilet") and room.vent == "light_well", room.label
        (x0, y), (x1, _) = room.window
        y0, y1 = room.window_through
        assert abs((y1 - y0) - ts) < 1e-6
        assert any(w.x0 - TOL <= x0 < x1 <= w.x1 + TOL and (abs(w.y0 - y1) < 1e-6 or abs(w.y1 - y0) < 1e-6)
                   for w in layout.light_wells), (u.unit_id, room.label)
    # the 3D model shows the wells as openings, not as facade windows
    from dar_ai.building_model import build_building_model
    model = build_building_model(brief, layout)
    assert len(model.light_wells) == len(layout.light_wells)
    assert all(w.facade in ("street", "rear") for l in model.levels for w in l.windows)
    _pass("test_wide_corridor_becomes_light_wells_with_windows",
          f"{len(layout.light_wells)} wells, {len(well_windows)} windows onto them")


def test_common_parts_have_doors():
    """Every stair core has a door from the circulation; every unassigned area
    that touches the circulation has one; an enclosed area is reported."""
    brief, _, layout, _ = _generate("CASA-MAA-002")
    kinds = sorted(d.kind for d in layout.common_doors)
    assert kinds == ["common", "stair"], kinds
    stair = next(d for d in layout.common_doors if d.kind == "stair")
    (tx, ty) = stair.leaf[1]
    assert layout.core.x0 - TOL <= tx <= layout.core.x1 + TOL and layout.core.y0 - TOL <= ty <= layout.core.y1 + TOL,         "the stair door swings into the stair (escape direction)"
    # the 2.20 m2 strip behind the stair touches no circulation: labelled, never given a door
    assert any(label == "Shaft" and abs(layout.unassigned[i].area - 2.2) < 0.01
               for i, label, _ in layout.leftover_uses), layout.leftover_uses
    _, _, layout8, _ = _generate("CASA-MAA-008")
    assert sum(1 for d in layout8.common_doors if d.kind == "stair") == 1 + len(layout8.extra_cores)
    # inside the flats, the hall and the living room are separated by a door
    for u in layout.units:
        rooms = layout.rooms[u.unit_id]
        if rooms.template == "apartment":
            assert any(set(d.connects) == {"hall#1", "living#1"} and d.kind == "internal"
                       for d in rooms.doors), u.unit_id
    _pass("test_common_parts_have_doors")


def test_leftover_area_offers_one_more_flat_as_an_option():
    """User decision 2026-11-23: after the plan is drawn, check whether a
    leftover area can hold one more flat of the mix and REPORT it as an
    option. The calculated program, the units and QC stay exactly as they are."""
    brief, result, layout, qc = _generate("CASA-MAA-002")
    assert len(layout.options) == 1, layout.options
    o = layout.options[0]
    module = next(m for m in brief.unit_modules if m.typology_id == o.typology_id)
    rng = module.net_area_range_m2
    assert o.typology_id == "studio" and rng.min <= o.area_m2 <= rng.max, (o.typology_id, o.area_m2)
    assert o.floors == 2, o.floors                        # levels 1 and 2 share this plan
    host = layout.unassigned[o.host_index]
    r = o.unit.rect
    assert host.x0 - TOL <= r.x0 and r.x1 <= host.x1 + TOL and host.y0 - TOL <= r.y0 and r.y1 <= host.y1 + TOL
    ts = _rule(brief, "walls", "unit_separating_wall_thickness_m")
    others = [u.rect for u in layout.units] + [layout.core, layout.landing]
    assert all(_overlap(r, x) == 0.0 and _gap(r, x) >= ts - TOL for x in others), "walls all round"
    assert o.rooms.template is not None and o.rooms.doors, "rooms and an entrance"
    assert o.unit.travel_distance_to_stair_m <= _rule(brief, "circulation", "max_travel_distance_m")
    # the program is untouched: 4 units placed, QC sees 4, the option is outside the contract
    assert len(layout.units) == 4 and len(result["levels"][0]["units"]) == 4
    assert _not_depth(qc) == [], _not_depth(qc)
    assert result["levels"][0]["_layout"]["extra_unit_options"][0]["typology_id"] == "studio"
    assert any("Option, not in the unit program" in w for w in layout.warnings)
    # areas too small for any flat offer nothing
    _, _, layout1, _ = _generate("CASA-MAA-001")
    assert layout1.options == []
    _pass("test_leftover_area_offers_one_more_flat_as_an_option",
          f"+1 studio of {o.area_m2:.2f} m2 per floor, {o.floors} floors")


def test_habitable_rooms_meet_the_depth_rule():
    """Bucket 17 (Arrete Municipal Permanent art. 63): no living room,
    bedroom or main room is deeper from its window wall than 2 x the height
    to the top of the window (0.90 + 1.50 = 2.40 m -> 4.80 m) on any plot.
    The depth beyond that goes to an entrance hall, a deeper back band or
    storage -- never hidden."""
    import csv
    import glob
    checked = 0
    for path in sorted(glob.glob(str(ROOT / "data" / "plots" / "morocco" / "*" / "*.csv"))):
        for row in csv.DictReader(open(path, encoding="utf-8")):
            try:
                brief, _, layout, qc = _generate(row["plot_id"])
            except Exception:  # noqa: BLE001 -- a plot whose calculation itself is infeasible
                continue
            if not layout.placed:
                continue
            limit = (_rule(brief, "room_rules", "habitable_room_max_depth_ratio")
                     * (_rule(brief, "daylight_openings", "window_sill_height_m")
                        + _rule(brief, "daylight_openings", "window_height_m")))
            assert abs(limit - 4.8) < 1e-9, limit
            for ur in layout.rooms.values():
                for room in ur.rooms:
                    if room.room_type in ("living", "bedroom", "main_room"):
                        checked += 1
                        assert room.rect.depth <= limit + 1e-6, (row["plot_id"], ur.unit_id, room.label,
                                                                 room.rect.depth)
            assert not any(f.check == "room.depth_to_window" for f in qc.findings), row["plot_id"]
    # CASA-MAA-002's 6.02 m deep apartments: living room 4.80 m + entrance hall behind it
    _, _, layout, _ = _generate("CASA-MAA-002")
    flat = layout.rooms[next(u.unit_id for u in layout.units if u.typology_id == "apartment_2BR")]
    living = next(r for r in flat.rooms if r.room_type == "living")
    entry = flat.rooms[[r.key for r in flat.rooms].index("hall#2")]
    assert abs(living.rect.depth - 4.8) < 1e-6 and entry.rect.width == living.rect.width
    entrance = next(d for d in flat.doors if d.kind == "entrance")
    assert entrance.connects == ("landing", "hall#2")
    _pass("test_habitable_rooms_meet_the_depth_rule", f"{checked} rooms, all <= 4.80 m")


def test_plot_too_small_is_still_refused():
    """SALE-HSS-001: 16 x 5 m with a lift core 5.5 m or more deep. No layout
    can fit; the generator says so rather than drawing something wrong."""
    _, _, layout, qc = _generate("SALE-HSS-001")
    assert not layout.placed and not qc.passed
    assert layout.unplaced_reasons[0] == "no arrangement fits:", layout.unplaced_reasons
    _pass("test_plot_too_small_is_still_refused")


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
        test_ces_footprint_gets_a_proposed_plate,
        test_double_loaded_corridor_lays_out_casa_maa_008,
        test_casa_maa_003_needs_more_facade,
        test_single_loaded_corridor_on_a_shallow_plot,
        test_every_placed_plot_has_sound_geometry,
        test_wide_corridor_becomes_light_wells_with_windows,
        test_common_parts_have_doors,
        test_leftover_area_offers_one_more_flat_as_an_option,
        test_habitable_rooms_meet_the_depth_rule,
        test_plot_too_small_is_still_refused,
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
