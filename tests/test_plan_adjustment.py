"""
Dar.AI — Architectural Proposal Agent
Tests for the plan-adjusted design run (dar_ai/plan_adjustment.py) and the
uses given to leftover areas (dar_ai/floorplan_generator._leftover_uses).

User decision 2026-11-23: a flat the drawn plan proves fits in leftover
floor area is ADDED to the building's numbers; the unit calculation itself
is unchanged and its count stays visible beside the plan's.
"""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import (
    build_levels_details,
    load_arch_rules,
    parse_geometry_result,
    run_floorplan_qc,
    validate_design_brief,
)
from dar_ai.plan_adjustment import run_design

ARCH_RULES_PATH = ROOT / "data" / "arch_rules" / "affordable_midrise.json"
_spec = importlib.util.spec_from_file_location(
    "generate_plot_report", ROOT / "scripts" / "generate_plot_report.py"
)
_report_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_report_mod)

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


def _run(plot_id: str):
    _, program = _report_mod.build_report(plot_id)
    return run_design(program, load_arch_rules(ARCH_RULES_PATH),
                      generated_at="2026-11-23T00:00:00+00:00")


def test_fitting_studio_is_added_to_the_numbers():
    run = _run("CASA-MAA-002")
    assert run.calculated_program.total_units == 8, "the calculation itself is unchanged"
    assert run.program.total_units == 10 and run.brief.total_units == 10
    assert run.added == [("studio", "Studio", 2, 46.3)], run.added
    assert run.program.units_by_typology["studio"] == 6, run.program.units_by_typology
    assert validate_design_brief(run.brief, run.program) == []
    layout = run.layouts[0]
    assert len(layout.units) == 5 and layout.options == []
    assert layout.units[-1].unit_id == "L1-U05" and layout.rooms["L1-U05"].template == "studio"
    # the plan's numbers reconcile with the checks: 5 units drawn, 5 required
    qc = run_floorplan_qc(parse_geometry_result(run.result, run.brief), run.brief)
    assert qc.passed and not qc.findings, [f.message for f in qc.findings]
    # the Levels Details table counts the added flats and says so
    table = build_levels_details(run.program)
    row = next(r for r in table.rows if r.level_label == "(Level 1)x2")
    studio = next(l for l in row.lines if l.typology_id == "studio")
    assert studio.units_text == "3x2" and studio.average_area_m2 == 45.15, studio
    assert any(n.startswith("Plan-adjusted:") and "alone gives 8 units" in n for n in table.notes)
    # gross floor area is unchanged: the flat is inside the existing floor
    assert row.gross_floor_area_text == "(336.00)x2"
    _pass("test_fitting_studio_is_added_to_the_numbers", "8 -> 10 flats")


def test_parking_follows_the_new_unit_count():
    """Parking is re-sized with the calculation's own rule (0.5 space per
    unit, 25 m2 per space, 0.85 efficiency): 10 units -> 5 spaces -> 147.06 m2."""
    run = _run("CASA-MAA-002")
    calc = next(l for l in run.calculated_program.levels if l.level_role == "underground")
    adj = next(l for l in run.program.levels if l.level_role == "underground")
    assert calc.gross_floor_area_m2 == 117.65 and adj.gross_floor_area_m2 == 147.06, (calc, adj)
    assert any("Parking re-sized" in w for w in run.program.provenance.warnings)
    _pass("test_parking_follows_the_new_unit_count")


def test_leftover_after_the_added_flat_is_small_and_labelled():
    run = _run("CASA-MAA-002")
    layout = run.layouts[0]
    s = layout.area_schedule
    total = (s["units_net_m2"] + s["stair_core_m2"] + s["landing_m2"]
             + s["unassigned_common_area_m2"] + s["walls_m2"])
    assert abs(total - s["floor_plate_m2"]) < 0.02, s
    assert s["unassigned_common_area_m2"] == 2.2, s
    assert [u[1] for u in layout.leftover_uses] == ["Shaft"], layout.leftover_uses
    rects = [u.rect for u in layout.units] + [layout.core, layout.landing] + list(layout.unassigned)
    for i, a in enumerate(rects):
        for b in rects[i + 1:]:
            w = min(a.x1, b.x1) - max(a.x0, b.x0)
            h = min(a.y1, b.y1) - max(a.y0, b.y0)
            assert not (w > 1e-6 and h > 1e-6), (a, b)
    _pass("test_leftover_after_the_added_flat_is_small_and_labelled")


def test_plots_without_a_fitting_flat_are_unchanged():
    for plot_id in ("CASA-MAA-001", "CASA-MAA-003", "CASA-MAA-009"):
        run = _run(plot_id)
        assert run.added == [] and run.program is run.calculated_program, plot_id
    _pass("test_plots_without_a_fitting_flat_are_unchanged")


def test_every_leftover_gets_a_use():
    """Reached from the circulation -> storage / technical; not reachable ->
    shaft or enclosed (with what the architect could do)."""
    seen = set()
    for plot_id in ("CASA-MAA-001", "CASA-MAA-009", "SALE-TAB-001", "SALE-MED-002"):
        layout = _run(plot_id).layouts[0]
        uses = {i: (label, why) for i, label, why in layout.leftover_uses}
        assert set(uses) == set(range(len(layout.unassigned))), (plot_id, uses)
        for i, (label, why) in uses.items():
            seen.add(label)
            reached = any(d.kind == "common" and d.connects[1] == f"unassigned#{i + 1}"
                          for d in layout.common_doors)
            assert (label in ("Storage", "Technical")) == reached, (plot_id, i, label)
            if label == "Enclosed":
                assert "not reachable" in why, why
    assert {"Storage", "Shaft", "Enclosed"} <= seen, seen
    _pass("test_every_leftover_gets_a_use", sorted(seen))


def test_report_keeps_both_counts():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_plot_report.py"),
                          "CASA-MAA-002"], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr[-500:]
    report = json.loads((ROOT / "output" / "CASA-MAA-002.json").read_text(encoding="utf-8"))
    adj = report["plan_adjustment"]
    assert (adj["calculated_total_units"], adj["plan_total_units"]) == (8, 10), adj
    program = json.loads((ROOT / "output" / "CASA-MAA-002.program.json").read_text(encoding="utf-8"))
    assert program["total_units"] == 10
    _pass("test_report_keeps_both_counts")


if __name__ == "__main__":
    tests = [
        test_fitting_studio_is_added_to_the_numbers,
        test_parking_follows_the_new_unit_count,
        test_leftover_after_the_added_flat_is_small_and_labelled,
        test_plots_without_a_fitting_flat_are_unchanged,
        test_every_leftover_gets_a_use,
        test_report_keeps_both_counts,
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
    print(f"{_GREEN}{_BOLD}All {len(tests)} tests passed{_RESET} -- plan-adjusted design.")
