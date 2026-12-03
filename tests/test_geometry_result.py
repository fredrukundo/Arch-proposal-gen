"""
Dar.AI — Architectural Proposal Agent
Geometry Result tests: the STRUCTURAL loader for the file Grasshopper
returns (dar_ai/geometry_result.py). These check only "is this a well-formed
result for this brief?" -- not whether the design is any good (that is QC
Layer 2, MVP/Architectural_Proposal_MVP_Updated.md §10, a later step).

The good-file fixture is the hand-made illustrative sample shipped to the
designer (handoff/c2_grasshopper/samples/CASA-MAA-002.result.sample.json),
loaded against the real CASA-MAA-002 brief built through the same pipeline
path as scripts/generate_plot_report.py. Each rejection test damages a copy
of that sample in exactly one way.
"""

import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import (
    GEOMETRY_RESULT_SCHEMA_VERSION,
    GeometryResultError,
    build_design_brief,
    load_arch_rules,
    load_geometry_result,
    parse_geometry_result,
)

ARCH_RULES_PATH = ROOT / "data" / "arch_rules" / "affordable_midrise.json"
SAMPLE_PATH = ROOT / "handoff" / "c2_grasshopper" / "samples" / "CASA-MAA-002.result.sample.json"

_spec = importlib.util.spec_from_file_location(
    "generate_plot_report", ROOT / "scripts" / "generate_plot_report.py"
)
_report_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_report_mod)

# -- Colored output helpers (same style as tests/test_envelope.py) -----------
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


def _brief(plot_id: str):
    _, program = _report_mod.build_report(plot_id)
    # the brief every command now writes (plan-adjusted, dar_ai/plan_adjustment.py)
    from dar_ai.plan_adjustment import run_design
    return run_design(program, load_arch_rules(ARCH_RULES_PATH)).brief


BRIEF_002 = _brief("CASA-MAA-002")
SAMPLE = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


def _rejected(data: dict, expect_in_message: str, brief=BRIEF_002) -> str:
    """Assert `data` is rejected and the message names the problem."""
    try:
        parse_geometry_result(data, brief)
    except GeometryResultError as e:
        assert expect_in_message in str(e), f"wrong reason: {e}"
        return str(e)
    raise AssertionError(f"expected rejection mentioning {expect_in_message!r}, but it loaded")


def _damaged(mutate) -> dict:
    data = copy.deepcopy(SAMPLE)
    mutate(data)
    return data


def test_sample_loads_against_its_brief():
    result = load_geometry_result(SAMPLE_PATH, BRIEF_002)
    assert result.schema_version == GEOMETRY_RESULT_SCHEMA_VERSION
    assert result.brief_id == "CASA-MAA-002"
    assert result.is_illustrative_sample is True
    assert len(result.levels) == 1
    level = result.levels[0]
    assert (level.level, level.level_role) == (1, "typical_floor")
    assert len(level.units) == 5  # 4 calculated + 1 studio added by the plan
    assert all(u.rooms for u in level.units)
    assert level.footprint.outline is not None and len(level.footprint.outline) == 4
    assert level.units[0].outline is None  # outlines are optional
    _pass("test_sample_loads_against_its_brief",
          f"{len(level.units)} units on level {level.level}, flagged illustrative")


def test_sample_values_trace_to_the_brief():
    """The sample's non-placeholder numbers must equal the brief's, so the
    file handed to the designer cannot drift from the brief it illustrates."""
    level = load_geometry_result(SAMPLE_PATH, BRIEF_002).levels[0]
    site, rules = BRIEF_002.site, BRIEF_002.rules
    # the sample reports the floor plate as (along the street) x (front to back)
    assert level.footprint.width_m == site.buildable_street_frontage_m
    assert level.footprint.depth_m == site.buildable_front_to_back_m
    assert level.footprint.area_m2 == site.footprint_area_m2
    assert level.core.stair_count == rules["core"]["stair_count"].value
    assert level.core.elevator_present == rules["core"]["elevator_required"].value
    assert level.core.width_m == rules["core"]["core_width_m"].value
    assert level.core.depth_m == rules["core"]["core_depth_m"].value
    assert level.circulation.corridor_typology == rules["circulation"]["corridor_typology"].value
    brief_level = next(l for l in BRIEF_002.levels if l.level == level.level)
    expected = sorted(
        (u.typology_id, float(u.target_net_area_m2)) for u in brief_level.units for _ in range(u.count)
    )
    assert sorted((u.typology_id, u.net_area_m2) for u in level.units) == expected
    _pass("test_sample_values_trace_to_the_brief")


def test_rejects_wrong_schema_version():
    msg = _rejected(_damaged(lambda d: d.update(schema_version="2.0")), "schema_version")
    _pass("test_rejects_wrong_schema_version", msg)


def test_rejects_result_for_another_brief():
    msg = _rejected(SAMPLE, "result is for brief 'CASA-MAA-002'", brief=_brief("CASA-MAA-001"))
    _rejected(_damaged(lambda d: d.update(brief_schema_version="0.9")), "Design Brief schema")
    _pass("test_rejects_result_for_another_brief", msg)


def test_rejects_missing_required_fields():
    _rejected(_damaged(lambda d: d.pop("generator")), "missing required field 'generator'")
    _rejected(_damaged(lambda d: d["levels"][0].pop("core")), "missing required field 'core'")
    _rejected(_damaged(lambda d: d["levels"][0]["units"][0].pop("travel_distance_to_stair_m")),
              "missing required field 'travel_distance_to_stair_m'")
    _rejected(_damaged(lambda d: d["levels"][0]["units"][0]["rooms"][0].pop("has_facade_opening")),
              "missing required field 'has_facade_opening'")
    _rejected(_damaged(lambda d: d.update(levels=[])), "at least one level")
    _pass("test_rejects_missing_required_fields")


def test_rejects_badly_typed_values():
    _rejected(_damaged(lambda d: d["levels"][0]["circulation"].update(min_clear_width_m="1,40 m")),
              "min_clear_width_m")
    _rejected(_damaged(lambda d: d["levels"][0]["units"][0].update(net_area_m2=-5)), "net_area_m2")
    _rejected(_damaged(lambda d: d["levels"][0]["core"].update(elevator_present="no")),
              "elevator_present")
    _rejected(_damaged(lambda d: d["levels"][0]["core"].update(stair_count=1.5)), "stair_count")
    _rejected(_damaged(lambda d: d["levels"][0]["footprint"].update(outline=[[0, 0], [1, 1]])),
              "outline")
    _pass("test_rejects_badly_typed_values")


def test_rejects_unknown_fields_but_allows_comments():
    msg = _rejected(_damaged(lambda d: d["levels"][0]["units"][0].update(net_area=58)),
                    "unknown field(s) ['net_area']")
    ok = _damaged(lambda d: d["levels"][0]["units"][0].update(_note="designer comment"))
    parse_geometry_result(ok, BRIEF_002)
    _pass("test_rejects_unknown_fields_but_allows_comments", msg)


def test_rejects_levels_that_do_not_match_the_brief():
    _rejected(_damaged(lambda d: d["levels"][0].update(level=9)), "does not exist in brief")
    _rejected(_damaged(lambda d: d["levels"][0].update(level_role="top_floor")), "level_role")
    _rejected(_damaged(lambda d: d["levels"].append(copy.deepcopy(d["levels"][0]))),
              "appears more than once")
    _pass("test_rejects_levels_that_do_not_match_the_brief")


def test_rejects_duplicate_unit_ids():
    def dup(d):
        d["levels"][0]["units"][1]["unit_id"] = d["levels"][0]["units"][0]["unit_id"]
    msg = _rejected(_damaged(dup), "duplicate unit_id")
    _pass("test_rejects_duplicate_unit_ids", msg)


def test_structural_loader_does_not_judge_the_design():
    """A well-formed result that VIOLATES the program (a unit dropped and
    reported as unplaced, a narrow corridor) must still LOAD -- judging it
    is QC Layer 2's job, and it can only do that if the file loads."""
    def spoil(d):
        lvl = d["levels"][0]
        dropped = lvl["units"].pop()
        lvl["unplaced_units"].append(
            {"typology_id": dropped["typology_id"], "count": 1, "reason": "did not fit"}
        )
        lvl["circulation"]["min_clear_width_m"] = 0.9
        lvl["warnings"].append("one unit could not be placed")
    result = parse_geometry_result(_damaged(spoil), BRIEF_002)
    level = result.levels[0]
    assert len(level.units) == 4 and level.unplaced_units[0].count == 1
    _pass("test_structural_loader_does_not_judge_the_design")


if __name__ == "__main__":
    tests = [
        test_sample_loads_against_its_brief,
        test_sample_values_trace_to_the_brief,
        test_rejects_wrong_schema_version,
        test_rejects_result_for_another_brief,
        test_rejects_missing_required_fields,
        test_rejects_badly_typed_values,
        test_rejects_unknown_fields_but_allows_comments,
        test_rejects_levels_that_do_not_match_the_brief,
        test_rejects_duplicate_unit_ids,
        test_structural_loader_does_not_judge_the_design,
    ]

    failures = []
    for test_fn in tests:
        try:
            test_fn()
        except AssertionError as e:
            _fail(test_fn.__name__, e)
            failures.append(test_fn.__name__)
        except Exception as e:  # noqa: BLE001 -- surface any unexpected error too, don't hide it
            _fail(test_fn.__name__, e)
            failures.append(test_fn.__name__)

    print()
    if failures:
        print(f"{_RED}{_BOLD}{len(failures)} of {len(tests)} tests FAILED{_RESET}: "
              f"{', '.join(failures)}")
        sys.exit(1)
    else:
        print(f"{_GREEN}{_BOLD}All {len(tests)} tests passed{_RESET} "
              f"-- Geometry Result structural loader accepts the sample and rejects malformed files.")
