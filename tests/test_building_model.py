"""
Dar.AI — Architectural Proposal Agent
Tests for the 3D massing model (dar_ai/building_model.py).

The model only stacks what exists: these tests check that every dimension is
the brief's, that windows come from the generated plan and nowhere else, and
that plots without a floor plate or without a plan are reported honestly.
The Rhino build is not tested here (it needs Rhino and opens a window); the
job handed to Rhino is.
"""

import importlib.util
import json
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import build_design_brief, load_arch_rules
from dar_ai.building_model import (
    build_building_model,
    build_rhino_model_job,
    building_model_to_dict,
    elevation_windows,
    render_elevations_svg,
    render_isometric_svg,
)
from dar_ai.floorplan_generator import generate_geometry_result

ARCH_RULES_PATH = ROOT / "data" / "arch_rules" / "affordable_midrise.json"
TOL = 1e-9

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


def _model(plot_id: str, rule_values: dict | None = None):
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
        brief = build_design_brief(program, load_arch_rules(path))
    finally:
        if rule_values:
            path.unlink()
    _, layouts = generate_geometry_result(brief)
    return build_building_model(brief, layouts[0]), brief, layouts[0], program


def _rule(brief, family, name):
    return brief.rules[family][name].value


def test_levels_and_heights_are_the_programs():
    model, brief, _, program = _model("CASA-MAA-002")
    assert model.built
    b = program.building
    assert len(model.levels) == b.above_ground_levels == 3, len(model.levels)
    assert [l.level for l in model.levels] == [0, 1, 2]
    assert (model.width_m, model.depth_m) == (
        brief.site.buildable_street_frontage_m, brief.site.buildable_front_to_back_m
    ) == (24.0, 14.0)
    for i, lvl in enumerate(model.levels):
        assert abs(lvl.z0 - i * b.floor_to_floor_m) < TOL, (lvl.level, lvl.z0)
        assert abs((lvl.z1 - lvl.z0) - b.floor_to_floor_m) < TOL, lvl.level
    assert abs(model.height_m - b.realized_height_m) < TOL, (model.height_m, b.realized_height_m)
    # the underground level is not modelled
    assert all(l.level >= 0 for l in model.levels)
    _pass("test_levels_and_heights_are_the_programs",
          f"{model.width_m:g} x {model.depth_m:g} x {model.height_m:g} m")


def test_windows_come_only_from_the_generated_plan():
    model, brief, layout, _ = _model("CASA-MAA-002")
    sill = _rule(brief, "daylight_openings", "window_sill_height_m")
    height = _rule(brief, "daylight_openings", "window_height_m")
    plan = sorted(
        ("street" if room.window[0][1] < model.depth_m / 2 else "rear",
         round(room.window[0][0], 6), round(room.window[1][0], 6))
        for rooms in layout.rooms.values() for room in rooms.rooms if room.window
    )
    assert len(plan) == 11, len(plan)          # since Bucket 16 kitchens are on the facades
    kinds = {l.level: l.kind for l in model.levels}
    assert kinds == {0: "commercial", 1: "designed", 2: "designed"}, kinds
    for lvl in model.levels:
        if lvl.kind != "designed":
            assert lvl.windows == [], (lvl.level, "no opening may be invented for an undesigned floor")
            continue
        got = sorted((w.facade, round(w.x0, 6), round(w.x1, 6)) for w in lvl.windows)
        assert got == plan, (lvl.level, got, plan)
        for w in lvl.windows:
            assert abs(w.z0 - (lvl.z0 + sill)) < TOL and abs(w.z1 - (lvl.z0 + sill + height)) < TOL
            assert lvl.z0 < w.z0 < w.z1 < lvl.z1 and 0 <= w.x0 < w.x1 <= model.width_m
    # 7 windows on the street, 4 on the rear, per designed level
    assert sum(1 for w in model.levels[1].windows if w.facade == "street") == 7
    _pass("test_windows_come_only_from_the_generated_plan")


def test_level_with_a_different_program_is_a_plain_volume():
    """Only levels whose unit program equals the generated floor's get its
    windows. Changing the top floor's program must make it plain."""
    import dataclasses
    model, brief, layout, _ = _model("CASA-MAA-002")
    levels = list(brief.levels)
    top = levels[-1]
    levels[-1] = dataclasses.replace(top, units=list(top.units[:-1]))    # drop one unit type
    changed = build_building_model(dataclasses.replace(brief, levels=levels), layout)
    kinds = {l.level: l.kind for l in changed.levels}
    assert kinds == {0: "commercial", 1: "designed", 2: "plain"}, kinds
    assert changed.levels[2].windows == []
    assert any("plain volumes" in n for n in changed.notes), changed.notes
    _pass("test_level_with_a_different_program_is_a_plain_volume")


def _no_plate(brief):
    import dataclasses
    site = dataclasses.replace(brief.site, plate_street_frontage_m=0.0, plate_front_to_back_m=0.0,
                               buildable_street_frontage_m=0.0, buildable_front_to_back_m=0.0)
    return dataclasses.replace(brief, site=site)


def test_plot_without_a_floor_plate_or_plan_is_reported():
    # no floor plate at all -> nothing to stack
    _, brief, layout, _ = _model("CASA-MAA-002")
    brief = _no_plate(brief)
    model = build_building_model(brief, layout)
    assert not model.built and model.levels == [] and model.height_m == 0
    assert "no floor plate" in model.reasons[0], model.reasons
    assert build_rhino_model_job(model, brief) == {"built": False, "reasons": model.reasons}
    svg = render_isometric_svg(model, brief, "t")
    ET.fromstring(svg)
    assert "3D model not built for this plot" in svg

    # a CES-governed footprint is stacked on its proposed plate, and says so
    ces, _, _, _ = _model("CASA-MAA-003")
    assert ces.built and (ces.width_m, ces.depth_m) == (40.0, 24.0)
    assert any("proposed shape" in n for n in ces.notes), ces.notes

    # a setback plate whose floor plan could not be generated -> plain volumes, said so
    model, _, layout, _ = _model("CASA-MAA-007")
    assert not layout.placed and model.built
    assert all(l.windows == [] and l.kind != "designed" for l in model.levels)
    assert any("No floor plan was generated" in n for n in model.notes), model.notes
    _pass("test_plot_without_a_floor_plate_or_plan_is_reported")


def test_small_plot_all_levels_designed_with_windows_on_both_facades():
    """CASA-MAA-001: residential ground floor with the typical-floor mix, so
    every level carries the plan's windows. Its street-to-rear studios have
    their main room and kitchen zone on the rear and the bathroom on the
    street; since Bucket 16 a bathroom on an outside wall gets a window (by
    the 1/6 ratio -- an estimated choice) and needs no shaft."""
    model, _, layout, program = _model("CASA-MAA-001")
    assert model.built and len(model.levels) == program.building.above_ground_levels == 4
    assert {l.kind for l in model.levels} == {"designed"}, [l.kind for l in model.levels]
    for lvl in model.levels:
        facades = sorted(w.facade for w in lvl.windows)
        assert facades == ["rear", "rear", "rear", "rear", "street", "street"], (lvl.level, facades)
    for unit_rooms in layout.rooms.values():
        by_type = {room.room_type: room for room in unit_rooms.rooms}
        assert by_type["kitchen_open"].vent == "facade", unit_rooms.unit_id
        assert by_type["main_room"].vent == "facade", unit_rooms.unit_id
        assert by_type["bathroom"].vent == "facade" and "shaft" not in by_type, unit_rooms.unit_id
    _pass("test_small_plot_all_levels_designed_with_windows_on_both_facades")


def test_kitchen_gets_a_window_only_on_an_outside_wall():
    """CASA-MAA-002 (Bucket 16): every kitchen and kitchen zone sits on a
    facade and has a window there; the bathrooms and WCs, inside the plan,
    have none -- they are ventilated by a shaft, which the warnings name."""
    _, _, layout, _ = _model("CASA-MAA-002")
    for unit_rooms in layout.rooms.values():
        for room in unit_rooms.rooms:
            if room.room_type in ("kitchen", "kitchen_open"):
                assert room.window is not None and room.vent == "facade", (unit_rooms.unit_id, room.label)
            if room.room_type in ("bathroom", "toilet"):
                assert room.window is None and room.vent == "shaft", (unit_rooms.unit_id, room.label)
    assert any("ventilated by a shaft" in w for w in layout.warnings), layout.warnings
    assert not any("no window in" in w for w in layout.warnings), layout.warnings
    _pass("test_kitchen_gets_a_window_only_on_an_outside_wall")


def test_elevations_show_the_models_windows_rear_mirrored():
    model, brief, _, _ = _model("CASA-MAA-002")
    street = elevation_windows(model, "street")
    rear = elevation_windows(model, "rear")
    assert len(street) == 14 and len(rear) == 8, (len(street), len(rear))
    by_level = {l.level: l for l in model.levels}
    for level, left, right, sill, head in street:          # the street view is not mirrored
        assert any(w.facade == "street" and abs(w.x0 - left) < TOL and abs(w.x1 - right) < TOL
                   and abs(w.z0 - sill) < TOL and abs(w.z1 - head) < TOL
                   for w in by_level[level].windows), (level, left, right)
    for level, left, right, sill, head in rear:            # seen from behind: x is mirrored
        assert any(w.facade == "rear" and abs((model.width_m - w.x1) - left) < TOL
                   and abs((model.width_m - w.x0) - right) < TOL
                   for w in by_level[level].windows), (level, left, right)
        assert 0 <= left < right <= model.width_m
    # the commercial ground floor has no openings on either elevation
    assert all(level != 0 for level, *_ in street + rear)

    svg = render_elevations_svg(model, brief, "CASA-MAA-002 test")
    ET.fromstring(svg)
    assert "Street elevation" in svg and "Rear elevation" in svg
    assert "South" not in svg and "North" not in svg, "the street's orientation is not in the data"
    assert svg.count('fill="#cfe3f5"') == len(street) + len(rear) + 1          # + the legend
    assert "seen from behind" in svg

    job = build_rhino_model_job(model, brief)
    assert [v["name"] for v in job["elevation_views"]] == ["street", "rear"], job["elevation_views"]

    # a plot without a 3D model gets elevations that say so
    _, brief2, layout2, _ = _model("CASA-MAA-002")
    none = build_building_model(_no_plate(brief2), layout2)
    assert "not drawn (no 3D model)" in render_elevations_svg(none, _no_plate(brief2), "t")
    _pass("test_elevations_show_the_models_windows_rear_mirrored")


def test_model_follows_the_sill_rule_and_refuses_an_impossible_one():
    high, _, _, _ = _model("CASA-MAA-002", {"daylight_openings.window_sill_height_m": 1.2})
    w = high.levels[1].windows[0]
    assert abs(w.z0 - (high.levels[1].z0 + 1.2)) < TOL, w
    # sill + window height above the storey height: windows are not drawn, and it says so
    bad, _, _, _ = _model("CASA-MAA-002", {"daylight_openings.window_sill_height_m": 3.0})
    assert all(l.windows == [] for l in bad.levels)
    assert any("do not fit the storey" in n for n in bad.notes), bad.notes
    _pass("test_model_follows_the_sill_rule_and_refuses_an_impossible_one")


def test_drawing_and_rhino_job_come_from_the_same_model():
    model, brief, _, _ = _model("CASA-MAA-002")
    svg = render_isometric_svg(model, brief, "CASA-MAA-002 test")
    ET.fromstring(svg)                                 # well-formed
    for lvl in model.levels:
        assert f"Level {lvl.level} ·" in svg, lvl.level
    assert "STREET" in svg and "24 m" in svg and "14 m" in svg and "10.8 m" in svg
    street_windows = sum(1 for l in model.levels for w in l.windows if w.facade == "street")
    assert svg.count('fill="#cfe3f5"') == street_windows + 1, svg.count('fill="#cfe3f5"')  # + legend

    job = build_rhino_model_job(model, brief)
    json.dumps(job)                                    # plain JSON
    assert job["built"] and len(job["levels"]) == len(model.levels)
    for box, lvl in zip(job["levels"], model.levels):
        assert box["min"] == [0.0, 0.0, round(lvl.z0, 3)], box
        assert box["max"] == [24.0, 14.0, round(lvl.z1, 3)], box
        assert box["kind"] == lvl.kind
    assert len(job["windows"]) == sum(len(l.windows) for l in model.levels) == 22
    wall = _rule(brief, "walls", "exterior_wall_thickness_m")
    for win in job["windows"]:                         # a recess one outer wall deep
        assert abs((win["max"][1] - win["min"][1]) - wall) < 1e-6, win
        assert win["min"][1] == 0.0 or abs(win["max"][1] - 14.0) < 1e-6, win
    data = building_model_to_dict(model)
    assert data["height_m"] == model.height_m and len(data["levels"]) == 3
    _pass("test_drawing_and_rhino_job_come_from_the_same_model")


if __name__ == "__main__":
    tests = [
        test_levels_and_heights_are_the_programs,
        test_windows_come_only_from_the_generated_plan,
        test_level_with_a_different_program_is_a_plain_volume,
        test_plot_without_a_floor_plate_or_plan_is_reported,
        test_small_plot_all_levels_designed_with_windows_on_both_facades,
        test_kitchen_gets_a_window_only_on_an_outside_wall,
        test_elevations_show_the_models_windows_rear_mirrored,
        test_model_follows_the_sill_rule_and_refuses_an_impossible_one,
        test_drawing_and_rhino_job_come_from_the_same_model,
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
    print(f"{_GREEN}{_BOLD}All {len(tests)} tests passed{_RESET} -- 3D massing model.")
