"""
Dar.AI — Architectural Proposal Agent
Tests for the Architectural Proposal sheet (dar_ai/proposal_sheet.py).

The sheet is presentation only: these tests check that every number on it
is the program's / the generated plan's own number, that the status panel is
always there, and that a plot whose floor plan cannot be generated gets a
sheet that says so. The PDF/PNG export (a hidden browser) is not tested here.
"""

import importlib.util
import re
import sys
import xml.etree.ElementTree as ET
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import (
    build_design_brief,
    build_levels_details,
    load_arch_rules,
    parse_geometry_result,
    run_floorplan_qc,
)
from dar_ai.building_model import build_building_model
from dar_ai.floorplan_generator import generate_geometry_result
from dar_ai.proposal_sheet import (
    MISSING_PANELS,
    SHEET_H,
    SHEET_W,
    render_proposal_sheet_svg,
    room_schedule,
    sheet_facts,
    status_lines,
)

ARCH_RULES_PATH = ROOT / "data" / "arch_rules" / "affordable_midrise.json"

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


def _sheet(plot_id: str, title: str | None = None):
    _, program = _report_mod.build_report(plot_id)
    brief = build_design_brief(program, load_arch_rules(ARCH_RULES_PATH))
    levels = build_levels_details(program)
    result, layouts = generate_geometry_result(brief)
    qc = run_floorplan_qc(parse_geometry_result(result, brief), brief)
    model = build_building_model(brief, layouts[0])
    svg = render_proposal_sheet_svg(program, brief, levels, layouts[0], qc, title, model)
    return svg, program, brief, levels, layouts[0], qc


def _texts(svg: str) -> list[str]:
    """Every text string on the sheet, as the reader sees it."""
    return [unescape(t) for t in re.findall(r"<text[^>]*>([^<]*)</text>", svg)]


def test_sheet_is_one_well_formed_landscape_page():
    svg, *_ = _sheet("CASA-MAA-002")
    root = ET.fromstring(svg)                      # raises if the SVG is malformed
    assert root.tag.endswith("svg"), root.tag
    assert (root.get("width"), root.get("height")) == (str(SHEET_W), str(SHEET_H))
    assert SHEET_W > SHEET_H, "landscape"
    texts = _texts(svg)
    assert "Architectural Proposal" in texts and "CASA-MAA-002 — Residential Building" in texts
    for caption in ("Site Plan", "Key Figures", "Section (schematic)", "Floor Plan ( Level 1)",
                    "LEVELS DETAILS", "Isometric View (massing model)", "Elevations",
                    "Street elevation", "Rear elevation"):
        assert caption in texts, caption
    assert "Daba.Dar" in texts
    svg2, *_ = _sheet("CASA-MAA-002", title="Résidence Maârif")
    assert "Résidence Maârif" in _texts(svg2)
    _pass("test_sheet_is_one_well_formed_landscape_page")


def test_key_figures_are_the_programs_own_numbers():
    _, program, brief, *_ = _sheet("CASA-MAA-002")
    facts = dict(sheet_facts(program, brief))
    env = program.envelope
    assert facts["Plot area"] == "423.00 m²", facts["Plot area"]
    assert facts["Buildable footprint"] == f"{env.footprint_area_m2:.2f} m²", facts
    assert facts["Maximum floor area"] == "1 269.00 m²", facts["Maximum floor area"]
    assert env.max_gfa_m2 == 1269.0
    assert facts["Building"].startswith("R+2 (3 levels above ground), 10.8 m"), facts["Building"]
    assert program.building.above_ground_levels == 3
    assert facts["Homes"].startswith(f"{program.total_units} ("), facts["Homes"]
    for typology_id, count in program.units_by_typology.items():
        label = next(t.label for t in program.typologies if t.typology_id == typology_id)
        assert f"{count} × {label}" in facts["Homes"], (typology_id, facts["Homes"])
    assert facts["Commercial (gross)"].startswith("336.00 m²"), facts
    assert facts["Parking"].startswith("117.65 m²"), facts
    assert "benchmark" in facts["Legal envelope"], facts["Legal envelope"]
    # the extra-flat option is shown as such, never added to the homes count
    from dar_ai.proposal_sheet import option_facts
    svg, _, _, _, layout, _ = _sheet("CASA-MAA-002")
    extra = dict(option_facts(layout))
    assert extra["Possible extra"].startswith("+2 Studio") and "not counted" in extra["Possible extra"]
    assert facts["Homes"].startswith("8 ("), facts["Homes"]
    assert "OPTION — not in the program" in _texts(svg)
    _pass("test_key_figures_are_the_programs_own_numbers")


def test_levels_table_on_the_sheet_matches_the_table():
    svg, _, _, levels, _, _ = _sheet("CASA-MAA-002")
    texts = _texts(svg)
    for row in levels.rows:
        assert row.level_label in texts, row.level_label
        assert row.gross_floor_area_text in texts, row.gross_floor_area_text
        for line in row.lines:
            assert line.space_typology in texts, line.space_typology
            if line.units_text:
                assert line.units_text in texts, line.units_text
            for value in (line.average_area_m2, line.total_area_m2):
                if value is not None:
                    assert f"{value:.2f}" in texts, value
    _pass("test_levels_table_on_the_sheet_matches_the_table")


def test_plan_and_room_schedule_match_the_generated_layout():
    svg, _, _, _, layout, _ = _sheet("CASA-MAA-002")
    texts = _texts(svg)
    for u in layout.units:                      # the plan itself is on the sheet
        assert u.unit_id in texts, u.unit_id
        assert f"{u.label} — {u.rect.area:.2f} m²" in texts, u.unit_id
        for room in layout.rooms[u.unit_id].rooms:
            if room.room_type == "shaft":           # drawn crossed, without a label
                continue
            assert f"{room.rect.area:.2f} m²" in texts, (u.unit_id, room.label)
    schedule = room_schedule(layout)
    assert [caption.split(" — ")[0] for caption, _ in schedule] == [
        "Apartment 2BR", "Apartment 1BR", "Studio"
    ], [c for c, _ in schedule]
    assert schedule[2][0].endswith("(× 2)"), schedule[2][0]
    for (caption, rows), typology in zip(schedule, ("apartment_2BR", "apartment_1BR", "studio")):
        unit = next(u for u in layout.units if u.typology_id == typology)
        unit_rooms = layout.rooms[unit.unit_id]
        # rooms (counting repeats) + internal walls add up to the unit's area
        total = 0.0
        for label, area in rows:
            n = int(label.split(" × ")[1]) if " × " in label else 1
            total += n * float(area)
        assert abs(total - unit.rect.area) < 0.03, (caption, total, unit.rect.area)
        assert rows[-1] == ("Internal walls", f"{unit_rooms.partitions_area_m2:.2f}"), rows[-1]
    for value in layout.area_schedule.values():   # the floor area schedule
        assert f"{value:.2f}" in texts, value
    _pass("test_plan_and_room_schedule_match_the_generated_layout")


def test_status_panel_states_checks_uncertainty_and_what_is_missing():
    svg, program, brief, levels, layout, qc = _sheet("CASA-MAA-002")
    lines = status_lines(program, layout, qc, levels, build_building_model(brief, layout))
    assert lines[0] == "Floor-plan checks: PASSED (0 fail, 0 warning).", lines[0]
    assert not any("are deeper" in l for l in lines), lines
    assert lines[1].startswith("PRELIMINARY.") and "not for permit" in lines[1], lines[1]
    assert any("51.31 m² of the 336.00 m² floor (15%)" in l for l in lines), lines
    assert any(l.startswith("Light and air: every kitchen") and "4 shaft(s)" in l for l in lines), lines
    assert lines[-1] == "Not yet included on this sheet: " + ", ".join(MISSING_PANELS) + ".", lines[-1]
    assert "isometric view" not in lines[-1] and any("massing model" in l for l in lines), lines
    # without a 3D model, the isometric view is named as missing
    without = status_lines(program, layout, qc, levels)
    assert without[-1].startswith(
        "Not yet included on this sheet: isometric view, elevations, "), without[-1]
    assert "rendered views (façade and interior)" in lines[-1], lines[-1]
    joined = " ".join(_texts(svg))
    assert "Status — read before using this sheet" in joined
    assert "PRELIMINARY" in joined and "rendered views" in joined
    _pass("test_status_panel_states_checks_uncertainty_and_what_is_missing")


def test_plot_without_a_floor_plan_gets_a_sheet_that_says_so():
    """CASA-MAA-007 cannot be laid out. Its sheet must still be produced, with
    the numbers, and must say plainly that there is no floor plan."""
    svg, program, brief, levels, layout, qc = _sheet("CASA-MAA-007")
    ET.fromstring(svg)
    assert not layout.placed and not qc.passed
    texts = _texts(svg)
    assert "Floor plan not generated for this plot" in texts
    assert "No floor plan was generated." in texts            # room schedule
    lines = status_lines(program, layout, qc, levels)
    assert lines[0].startswith("Floor-plan checks: FAILED"), lines[0]
    assert any(l.startswith("The floor plan could NOT be generated") for l in lines), lines
    assert "LEVELS DETAILS" in texts and any(r.level_label in texts for r in levels.rows)
    assert "L1-U01" not in texts, "no unit may be drawn when nothing was placed"
    # the 3D model is still built, as plain volumes without openings
    model = build_building_model(brief, layout)
    assert model.built and all(not l.windows for l in model.levels)
    assert "Isometric View (massing model)" in texts
    _pass("test_plot_without_a_floor_plan_gets_a_sheet_that_says_so")


def test_corridor_plot_sheet_states_the_proposed_shape_and_corridor():
    """CASA-MAA-008: CES plate, double-loaded corridor. The sheet must say the
    shape is proposed and the corridor is unlit. (CASA-MAA-003, the earlier
    example, has no plan since Bucket 16; its sheet says why.)"""
    svg, program, brief, levels, layout, qc = _sheet("CASA-MAA-008")
    ET.fromstring(svg)
    texts = _texts(svg)
    assert "Proposed plate" in texts
    lines = status_lines(program, layout, qc, levels, build_building_model(brief, layout))
    joined = " ".join(lines)
    assert "shape is proposed" in joined and "internal corridor" in joined
    assert qc.fail_count == 0, [(f.check, f.message) for f in qc.findings]
    svg3, program3, brief3, levels3, layout3, qc3 = _sheet("CASA-MAA-003")
    assert "Floor plan not generated for this plot" in _texts(svg3)
    assert any("could NOT be generated" in l for l in status_lines(program3, layout3, qc3, levels3))
    _pass("test_corridor_plot_sheet_states_the_proposed_shape_and_corridor")


def test_open_envelope_question_is_stated_on_the_sheet():
    """A Tabriquet plot carries Known Discrepancy #2: the sheet must say the
    envelope is an open question, in the key figures and in the status."""
    svg, program, brief, levels, layout, qc = _sheet("SALE-TAB-002")
    facts = dict(sheet_facts(program, brief))
    assert facts["Legal envelope"].startswith("OPEN QUESTION"), facts["Legal envelope"]
    assert any("Discrepancy #2" in l for l in status_lines(program, layout, qc, levels))
    assert "OPEN QUESTION" in " ".join(_texts(svg))
    _pass("test_open_envelope_question_is_stated_on_the_sheet")


if __name__ == "__main__":
    tests = [
        test_sheet_is_one_well_formed_landscape_page,
        test_key_figures_are_the_programs_own_numbers,
        test_levels_table_on_the_sheet_matches_the_table,
        test_plan_and_room_schedule_match_the_generated_layout,
        test_status_panel_states_checks_uncertainty_and_what_is_missing,
        test_plot_without_a_floor_plan_gets_a_sheet_that_says_so,
        test_corridor_plot_sheet_states_the_proposed_shape_and_corridor,
        test_open_envelope_question_is_stated_on_the_sheet,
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
    print(f"{_GREEN}{_BOLD}All {len(tests)} tests passed{_RESET} -- Architectural Proposal sheet.")
