"""
Dar.AI — Architectural Proposal Agent
Tests for the page-3 LEVELS DETAILS table (dar_ai/levels_details.py).

The table is presentation only: these tests check that it reproduces the
reference layout (page 3 of the Dar Sala deck) and that every number in it
is the Development Program's own number.

The Dar Sala comparison uses the hand-built envelope fixture from
tests/test_massing.py (via scripts/build_dar_sala_reference_table.py), NOT a
zoning result -- see that script's docstring and Known Discrepancy #2.
"""

import dataclasses
import importlib.util
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import (
    build_levels_details,
    levels_details_to_dict,
    render_levels_details_html,
)
from dar_ai.levels_details import COLUMN_HEADERS


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_report_mod = _load_script("generate_plot_report")
_reference_mod = _load_script("build_dar_sala_reference_table")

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


def _table(plot_id: str):
    _, program = _report_mod.build_report(plot_id)
    return build_levels_details(program), program


def _row(table, label: str):
    matches = [r for r in table.rows if r.level_label == label]
    assert len(matches) == 1, (label, [r.level_label for r in table.rows])
    return matches[0]


def _cells(row):
    return [(l.space_typology, l.units_text, l.average_area_m2, l.total_area_m2) for l in row.lines]


def test_columns_are_the_page_3_columns():
    assert COLUMN_HEADERS == (
        "Levels", "Space Typology", "Units", "Average Surface / Unit", "Total",
        "Total Gross Floor Area (m²)",
    ), COLUMN_HEADERS


def test_dar_sala_typical_and_top_rows_match_page_3_exactly():
    """Rows '(Level 1)x4' and 'Level 5' of the architect's table: units,
    average surface and totals are identical, incl. the merged-level layout."""
    table, _ = _reference_mod.build_reference_table()

    typical = _row(table, "(Level 1)x4")
    assert typical.levels == [1, 2, 3, 4], typical.levels
    assert typical.gross_floor_area_text == "(440.50)x4", typical.gross_floor_area_text
    assert _cells(typical) == [
        ("Apartment Type A", "1x4", 72.80, 291.20),
        ("Apartment Type B", "1x4", 110.00, 440.00),
        ("Studio", "2x4", 44.15, 353.20),
    ], _cells(typical)

    top = _row(table, "Level 5")
    assert _cells(top) == [("Penthouse", "1", 180.10, 180.10)], _cells(top)

    parking = _row(table, "Level -1")
    assert _cells(parking) == [("Parking", "", None, None)], _cells(parking)


def test_dar_sala_differences_from_page_3_are_exactly_the_known_ones():
    """The table must differ from page 3 ONLY where the model is known to
    differ: (a) floor sizes -- one footprint per level and a rule-based
    parking area, vs. the architect's drawn 411.02 / 336.20 / 538.40;
    (b) the ground floor's unit count -- sale.json's documented source
    conflict (5 units from the model vs. 3 in the table). Any other
    difference is a regression. Nothing is tuned to hide these."""
    table, _ = _reference_mod.build_reference_table()
    diffs = _reference_mod.compare_with_page_3(table)
    assert diffs == [
        "Level -1 / Total Gross Floor Area: page 3 = 538.40, ours = 446.43",
        "Level 0 / Total Gross Floor Area: page 3 = 411.02, ours = 440.50",
        "Level 0 / Apart.A / Units: page 3 = 1, ours = 2",
        "Level 0 / Apart.A / Total: page 3 = 72.8, ours = 145.6",
        "Level 0 / Studio / Units: page 3 = 2, ours = 3",
        "Level 0 / Studio / Total: page 3 = 88.3, ours = 132.45",
        "Level 5 / Total Gross Floor Area: page 3 = 336.20, ours = 440.50",
    ], diffs


def test_reference_table_is_labelled_as_not_a_zoning_result():
    table, _ = _reference_mod.build_reference_table()
    assert table.notes[0].startswith("REFERENCE COMPARISON, not a zoning result"), table.notes
    assert any("Discrepancy #2" in n for n in table.notes), table.notes


def test_casa_maa_002_table():
    table, program = _table("CASA-MAA-002")
    assert [r.level_label for r in table.rows] == ["Level -1", "Level 0", "(Level 1)x2"], (
        [r.level_label for r in table.rows]
    )
    ground = _row(table, "Level 0")
    assert _cells(ground) == [("Commercial", "", None, 336.0)], _cells(ground)
    assert ground.gross_floor_area_text == "336.00", ground.gross_floor_area_text

    upper = _row(table, "(Level 1)x2")
    assert _cells(upper) == [
        ("Apartment 1BR", "1x2", 61.0, 122.0),
        ("Apartment 2BR", "1x2", 79.29, 158.58),
        ("Studio", "2x2", 44.57, 178.28),
    ], _cells(upper)
    assert upper.gross_floor_area_text == "(336.00)x2", upper.gross_floor_area_text
    assert table.total_units == program.total_units == 8, table.total_units
    assert any("whole ground floor" in n for n in table.notes), table.notes


def test_every_number_comes_from_the_program():
    """Units and areas in the table add back up to the program's own totals;
    every level appears in exactly one row."""
    for plot_id in ("CASA-MAA-001", "CASA-MAA-002", "CASA-MAA-003"):
        table, program = _table(plot_id)
        covered = sorted(n for r in table.rows for n in r.levels)
        assert covered == sorted(l.level for l in program.levels), (plot_id, covered)

        units = sum((l.units_per_level or 0) * r.repeat for r in table.rows for l in r.lines)
        assert units == program.total_units, (plot_id, units, program.total_units)

        by_level = {l.level: l for l in program.levels}
        for r in table.rows:
            for n in r.levels:
                assert r.gross_floor_area_per_level_m2 == round(by_level[n].gross_floor_area_m2, 2), (
                    plot_id, n
                )
            for line in r.lines:
                if line.typology_id is None:
                    continue
                source = [u for u in by_level[r.levels[0]].units if u.typology == line.typology_id]
                assert len(source) == 1, (plot_id, line.typology_id)
                assert line.units_per_level == source[0].count, (plot_id, line)
                assert line.average_area_m2 == round(source[0].avg_area_m2, 2), (plot_id, line)


def test_levels_merge_only_when_consecutive_and_identical():
    table, program = _table("CASA-MAA-002")
    # Enlarging one unit on the top level must split the merged row.
    levels = list(program.levels)
    top = levels[-1]
    changed_units = [dataclasses.replace(top.units[0], avg_area_m2=top.units[0].avg_area_m2 + 1)] + list(top.units[1:])
    levels[-1] = dataclasses.replace(top, units=changed_units)
    split = build_levels_details(dataclasses.replace(program, levels=levels))
    assert [r.level_label for r in split.rows] == ["Level -1", "Level 0", "Level 1", "Level 2"], (
        [r.level_label for r in split.rows]
    )
    assert _row(split, "Level 1").lines[0].units_text == "1", _row(split, "Level 1").lines[0]


def test_level_without_units_is_shown_not_hidden():
    """SALE-BAB-002's top floor fits no unit of Sale's mix (CLAUDE.md, 'not a
    bug' #5). The table must show that level with 0 units."""
    table, _ = _table("SALE-BAB-002")
    empty = [r for r in table.rows if any(l.space_typology == "No unit placed" for l in r.lines)]
    assert len(empty) == 1, [r.level_label for r in table.rows]
    assert empty[0].lines[0].units_per_level == 0, empty[0].lines


def test_html_and_dict_carry_the_same_rows():
    table, _ = _table("CASA-MAA-002")
    html = render_levels_details_html(table)
    for header in COLUMN_HEADERS:
        assert header in html, header
    assert "LEVELS DETAILS" in html
    for row in table.rows:
        assert row.level_label in html, row.level_label
        assert row.gross_floor_area_text in html, row.gross_floor_area_text
        for line in row.lines:
            assert line.space_typology in html, line.space_typology
    for note in table.notes:
        assert escape(note) in html, note

    data = levels_details_to_dict(table)
    assert data["schema_version"] == "1.0", data["schema_version"]
    assert data["column_headers"] == list(COLUMN_HEADERS)
    assert [r["level_label"] for r in data["rows"]] == [r.level_label for r in table.rows]


if __name__ == "__main__":
    tests = [
        test_columns_are_the_page_3_columns,
        test_dar_sala_typical_and_top_rows_match_page_3_exactly,
        test_dar_sala_differences_from_page_3_are_exactly_the_known_ones,
        test_reference_table_is_labelled_as_not_a_zoning_result,
        test_casa_maa_002_table,
        test_every_number_comes_from_the_program,
        test_levels_merge_only_when_consecutive_and_identical,
        test_level_without_units_is_shown_not_hidden,
        test_html_and_dict_carry_the_same_rows,
    ]

    failures = []
    for test_fn in tests:
        try:
            test_fn()
            _pass(test_fn.__name__)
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
    print(f"{_GREEN}{_BOLD}All {len(tests)} tests passed{_RESET} -- LEVELS DETAILS table.")
