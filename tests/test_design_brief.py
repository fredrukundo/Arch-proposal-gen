"""
Dar.AI — Architectural Proposal Agent
Phase C1 tests: Development Program packaging + Architectural Design Brief
QC Layer 1 (MVP/Architectural_Proposal_MVP_Updated.md §10):
  - required fields present and versioned
  - floor count, level roles and unit counts match the Development Program
  - architectural rule values explicitly statused; unknowns routed to review

Runs the real Phase A + B pipeline through scripts/generate_plot_report.py's
build_report() so the program/brief are tested on the same path that writes
output/<plot_id>.program.json and .brief.json. Phase A/B numbers themselves
are validated in tests/test_envelope.py and tests/test_massing.py, not here.
"""

import dataclasses
import importlib.util
import json
import math
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import (
    ArchRulesError,
    build_design_brief,
    design_brief_to_dict,
    development_program_to_dict,
    load_arch_rules,
    validate_design_brief,
)
from dar_ai.design_brief_schemas import DESIGN_BRIEF_SCHEMA_VERSION, REQUIRED_RULES

ARCH_RULES_PATH = ROOT / "data" / "arch_rules" / "affordable_midrise.json"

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


def approx(a: float, b: float, rel: float = 0.01) -> bool:
    return math.isclose(a, b, rel_tol=rel)


def _program_and_brief(plot_id: str):
    _, program = _report_mod.build_report(plot_id)
    brief = build_design_brief(program, load_arch_rules(ARCH_RULES_PATH))
    return program, brief


def test_program_packages_phase_ab_without_recompute():
    """CASA-MAA-001 (validated benchmark): numbers copied from Phase A/B,
    with LevelProgram.gfa_m2 relabeled as allocated unit area."""
    report, program = _report_mod.build_report("CASA-MAA-001")
    massing = report["massing_program"]
    assert program.provenance.phase_a_validation == "validated_benchmark"
    assert program.building.above_ground_levels == 4
    assert approx(program.envelope.footprint_area_m2, 128.0)
    assert program.total_units == massing["total_units"]
    for lvl, rep_lvl in zip(program.levels, massing["levels"]):
        assert lvl.level == rep_lvl["level"]
        if lvl.level_role == "underground":
            assert approx(lvl.gross_floor_area_m2, rep_lvl["gfa_sqm"])
            assert lvl.allocated_unit_area_m2 is None
        else:
            assert approx(lvl.gross_floor_area_m2, 128.0), lvl
            assert approx(lvl.allocated_unit_area_m2, rep_lvl["gfa_sqm"]), lvl
    assert sum(program.units_by_typology.values()) == program.total_units
    json.dumps(development_program_to_dict(program))  # must be JSON-serializable
    _pass("test_program_packages_phase_ab_without_recompute", program.units_by_typology)


def test_brief_passes_qc_layer1_and_matches_program():
    program, brief = _program_and_brief("CASA-MAA-001")
    errors = validate_design_brief(brief, program)
    assert errors == [], errors
    assert brief.schema_version == DESIGN_BRIEF_SCHEMA_VERSION
    assert brief.total_units == program.total_units
    assert brief.building.typical_floor_repeat_count == len(program.building.typical_levels)
    json.dumps(design_brief_to_dict(brief))
    _pass("test_brief_passes_qc_layer1_and_matches_program",
          f"{len(brief.levels)} levels, {brief.total_units} units")


def test_qc_catches_tampered_unit_count():
    """A brief whose unit count drifts from the program must fail QC --
    Grasshopper must never receive a silently changed Phase B program."""
    program, brief = _program_and_brief("CASA-MAA-001")
    idx = next(i for i, l in enumerate(brief.levels) if l.units)
    lvl = brief.levels[idx]
    bumped = dataclasses.replace(lvl.units[0], count=lvl.units[0].count + 1)
    tampered_levels = list(brief.levels)
    tampered_levels[idx] = dataclasses.replace(lvl, units=[bumped, *lvl.units[1:]])
    tampered = dataclasses.replace(brief, levels=tampered_levels)
    errors = validate_design_brief(tampered, program)
    assert any(f"level {lvl.level} units" in e for e in errors), errors
    _pass("test_qc_catches_tampered_unit_count", errors)


def test_unreviewed_rules_route_to_architect_review():
    program, brief = _program_and_brief("CASA-MAA-001")
    expected = sum(len(names) for names in REQUIRED_RULES.values())
    unreviewed = [
        f"{fam}.{name}"
        for fam, rules in brief.rules.items()
        for name, r in rules.items()
        if r.status == "requires_review"
    ]
    assert brief.provenance.rules_requiring_review == unreviewed
    if unreviewed:
        assert brief.review.requires_architect_review
    assert len([n for rules in brief.rules.values() for n in rules]) == expected
    _pass("test_unreviewed_rules_route_to_architect_review",
          f"{len(unreviewed)}/{expected} rules require review")


def test_tabriquet_open_discrepancy_propagates_to_brief():
    """Discrepancy #2 must stay visible all the way into the brief."""
    program, brief = _program_and_brief("SALE-TAB-001")
    assert program.provenance.phase_a_validation == "known_open_discrepancy"
    assert brief.provenance.phase_a_validation == "known_open_discrepancy"
    assert any("Discrepancy #2" in w for w in brief.provenance.program_warnings)
    assert brief.review.requires_architect_review
    _pass("test_tabriquet_open_discrepancy_propagates_to_brief")


def test_project_intention_outside_rule_set_is_flagged():
    """Salé's convention table defines residential_mid_market, but the MVP
    rule set covers residential_affordable only."""
    program, brief = _program_and_brief("SALE-TAB-001")
    assert program.provenance.project_intention == "residential_mid_market"
    assert any("project intention" in r for r in brief.review.reasons), brief.review.reasons
    _pass("test_project_intention_outside_rule_set_is_flagged")


def test_ces_governed_footprint_shape_is_flagged():
    """CASA-MAA-003: CES footprint 960 m2 < 1040 m2 setback rectangle -- Phase A
    fixes the area, not the shape, so the brief must say so."""
    program, brief = _program_and_brief("CASA-MAA-003")
    assert brief.site.footprint_source == "ces"
    assert any("CES-governed" in r for r in brief.review.reasons), brief.review.reasons
    assert validate_design_brief(brief, program) == []
    _pass("test_ces_governed_footprint_shape_is_flagged")


def _write_rules(mutate) -> Path:
    raw = json.loads(ARCH_RULES_PATH.read_text(encoding="utf-8"))
    mutate(raw)
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    json.dump(raw, tmp)
    tmp.close()
    return Path(tmp.name)


def test_loader_rejects_statused_rule_without_source():
    def mutate(raw):
        raw["rules"]["core"]["stair_count"].update(value=1, status="configured", source="")
    path = _write_rules(mutate)
    try:
        load_arch_rules(path)
        raise AssertionError("Expected ArchRulesError, none was raised")
    except ArchRulesError as e:
        _pass("test_loader_rejects_statused_rule_without_source", e)
    finally:
        path.unlink()


def test_loader_rejects_missing_rule():
    def mutate(raw):
        del raw["rules"]["walls"]["interior_wall_thickness_m"]
    path = _write_rules(mutate)
    try:
        load_arch_rules(path)
        raise AssertionError("Expected ArchRulesError, none was raised")
    except ArchRulesError as e:
        _pass("test_loader_rejects_missing_rule", e)
    finally:
        path.unlink()


def _set_rules(raw, values: dict) -> None:
    """Fills rules as "family.name" -> value. Values here are TEST FIXTURES
    only, chosen to exercise the checks -- not architectural data."""
    for path, value in values.items():
        family, name = path.split(".")
        raw["rules"][family][name].update(value=value, status="configured", source="test fixture")


def _brief_with_rules(plot_id: str, values: dict):
    path = _write_rules(lambda raw: _set_rules(raw, values))
    try:
        rules = load_arch_rules(path)
    finally:
        path.unlink()
    _, program = _report_mod.build_report(plot_id)
    return program, build_design_brief(program, rules)


def test_loader_rejects_badly_typed_values():
    """Typos an architect's reply could carry must fail loudly, not reach Grasshopper."""
    bad_values = [
        ("circulation.corridor_min_clear_width_m", "1,20 m"),
        ("walls.exterior_wall_thickness_m", -0.2),
        ("circulation.corridor_typology", "triple_loaded"),
        ("accessibility.accessible_unit_share", 10),
        ("core.elevator_required", "yes"),
    ]
    for path_, value in bad_values:
        path = _write_rules(lambda raw: _set_rules(raw, {path_: value}))
        try:
            load_arch_rules(path)
            raise AssertionError(f"Expected ArchRulesError for {path_}={value!r}")
        except ArchRulesError:
            pass
        finally:
            path.unlink()
    _pass("test_loader_rejects_badly_typed_values", f"{len(bad_values)} bad values rejected")


def test_filled_rules_leave_review_list():
    """A requires_review rule is listed for review; filling it removes it.
    The open rule is a fixture (not the live file), so this doesn't depend on
    how many rules the architect has filled."""
    def reopen(raw):
        raw["rules"]["walls"]["exterior_wall_thickness_m"].update(
            value=None, status="requires_review", source="")
    path = _write_rules(reopen)
    try:
        open_rules = load_arch_rules(path)
    finally:
        path.unlink()
    _, program = _report_mod.build_report("CASA-MAA-001")
    before = build_design_brief(program, open_rules)
    still_open = before.provenance.rules_requiring_review
    assert "walls.exterior_wall_thickness_m" in still_open, still_open
    assert before.review.requires_architect_review

    program, brief = _brief_with_rules("CASA-MAA-001", {"walls.exterior_wall_thickness_m": 0.3})
    assert "walls.exterior_wall_thickness_m" not in brief.provenance.rules_requiring_review
    assert len(brief.provenance.rules_requiring_review) == len(still_open) - 1
    assert brief.rules["walls"]["exterior_wall_thickness_m"].value == 0.3
    assert validate_design_brief(brief, program) == []
    _pass("test_filled_rules_leave_review_list",
          f"{len(brief.provenance.rules_requiring_review)} rule(s) still require review")


def test_elevator_default_only_from_r_plus_4():
    """Architect default (2026-11-06): elevator only for R+4 and above, i.e.
    5+ above-ground levels incl. ground. CASA-MAA-001 is R+3 (4 levels) -> no
    elevator; the live schedule must flip exactly at 5 levels."""
    program, brief = _program_and_brief("CASA-MAA-001")
    assert program.building.above_ground_levels == 4
    assert brief.rules["core"]["elevator_required"].value is False
    assert "core.elevator_required" not in brief.provenance.rules_requiring_review

    from dar_ai.design_brief import _resolve_height_schedules
    rules = load_arch_rules(ARCH_RULES_PATH).rules
    by_levels = {
        n: _resolve_height_schedules(rules, n)["core"]["elevator_required"].value
        for n in (1, 4, 5, 6, 10)
    }
    assert by_levels == {1: False, 4: False, 5: True, 6: True, 10: True}, by_levels
    _pass("test_elevator_default_only_from_r_plus_4", f"above-ground levels -> elevator: {by_levels}")


def test_height_schedule_resolves_per_building():
    """CASA-MAA-001 has 4 above-ground levels (0-3). The live stair-count
    schedule (Decree 2-14-499: 1 stair up to R+4) resolves to 1; a fixture
    schedule capping one stair at 3 levels resolves to 2."""
    program, brief = _program_and_brief("CASA-MAA-001")
    assert program.building.above_ground_levels == 4
    assert brief.rules["core"]["stair_count"].value == 1
    assert "Resolved from height schedule" in brief.rules["core"]["stair_count"].notes
    assert validate_design_brief(brief, program) == []

    _, tall = _brief_with_rules("CASA-MAA-001", {"core.stair_count": {
        "by_above_ground_levels": [{"max_levels": 3, "value": 1}, {"max_levels": None, "value": 2}]
    }})
    assert tall.rules["core"]["stair_count"].value == 2

    unresolved = dataclasses.replace(brief, rules={
        **brief.rules,
        "core": {**brief.rules["core"], "stair_count": dataclasses.replace(
            brief.rules["core"]["stair_count"],
            value={"by_above_ground_levels": [{"max_levels": None, "value": 1}]},
        )},
    })
    assert any("unresolved height schedule" in e
               for e in validate_design_brief(unresolved, program))
    _pass("test_height_schedule_resolves_per_building", "4 levels -> 1 stair; fixture cap 3 -> 2")


def test_loader_rejects_bad_height_schedules():
    bad_schedules = [
        {"by_above_ground_levels": []},
        {"by_storeys": [{"max_levels": None, "value": 1}]},
        {"by_above_ground_levels": [{"max_levels": 5, "value": 1}]},           # not open-ended
        {"by_above_ground_levels": [{"max_levels": 5, "value": 1},
                                    {"max_levels": 3, "value": 2},
                                    {"max_levels": None, "value": 3}]},        # not ascending
        {"by_above_ground_levels": [{"max_levels": 5, "value": 1.5},
                                    {"max_levels": None, "value": 2}]},        # not a whole stair
    ]
    for schedule in bad_schedules:
        path = _write_rules(lambda raw: _set_rules(raw, {"core.stair_count": schedule}))
        try:
            load_arch_rules(path)
            raise AssertionError(f"Expected ArchRulesError for {schedule!r}")
        except ArchRulesError:
            pass
        finally:
            path.unlink()
    _pass("test_loader_rejects_bad_height_schedules", f"{len(bad_schedules)} bad schedules rejected")


def test_frontage_preference_must_rank_program_typologies():
    """The architect's first draft used '2br'/'1br' -- IDs no unit-mix table
    has -- which Grasshopper would silently ignore."""
    _, brief = _program_and_brief("CASA-MAA-002")
    assert not any("frontage_preference" in r for r in brief.review.reasons), brief.review.reasons

    _, draft = _brief_with_rules("CASA-MAA-002", {
        "unit_placement.frontage_preference": ["2br", "1br", "studio"],
    })
    reasons = " | ".join(draft.review.reasons)
    assert "['apartment_1BR', 'apartment_2BR']" in reasons, reasons
    _pass("test_frontage_preference_must_rank_program_typologies")


def test_rule_vs_site_feasibility_flags():
    """CASA-MAA-001's buildable rectangle is 8 x 16 m. A double-loaded corridor
    with 8 m-deep units needs 2 x 8 + 1.5 = 17.5 m > 16 m; a 9 x 9 m core can't
    fit an 8 m side; min depth > max depth is a rule contradiction. 001 has no
    elevator, so its core size comes from the core_*_no_elevator_m rules."""
    _, brief = _brief_with_rules("CASA-MAA-001", {
        "circulation.corridor_typology": "double_loaded",
        "circulation.corridor_min_clear_width_m": 1.5,
        "unit_placement.unit_min_depth_m": 8,
        "unit_placement.unit_max_depth_m": 6,
        "core.core_width_no_elevator_m": 9,
        "core.core_depth_no_elevator_m": 9,
    })
    reasons = " | ".join(brief.review.reasons)
    assert "needs 17.5 m" in reasons, reasons
    assert "does not fit" in reasons, reasons
    assert "unit_min_depth_m (8) > unit_max_depth_m (6)" in reasons, reasons

    _, ok_brief = _brief_with_rules("CASA-MAA-001", {
        "circulation.corridor_typology": "single_loaded",
        "circulation.corridor_min_clear_width_m": 1.2,
        "unit_placement.unit_min_depth_m": 6,
        "core.core_width_no_elevator_m": 4,
        "core.core_depth_no_elevator_m": 6,
    })
    ok_reasons = " | ".join(ok_brief.review.reasons)
    assert "needs" not in ok_reasons and "does not fit" not in ok_reasons, ok_reasons
    _pass("test_rule_vs_site_feasibility_flags")


def test_core_size_resolves_for_lift_or_no_lift():
    """CASA-MAA-001 (4 levels, no elevator): the brief's core_width_m /
    core_depth_m are the stair-only values (2.5 x 5.0 m, Decree 2-14-499
    §3.7.1.2 + a labelled flight-length assumption). With an elevator
    (5+ levels) the with-lift core (5.5 x 5.8 m) is kept."""
    from dar_ai.design_brief import _resolve_core_for_elevator, _resolve_height_schedules

    program, brief = _program_and_brief("CASA-MAA-001")
    core = brief.rules["core"]
    assert core["elevator_required"].value is False
    assert (core["core_width_m"].value, core["core_depth_m"].value) == (2.5, 5.0), core
    assert core["core_width_m"].status == "estimated"
    assert "2-14-499" in core["core_width_m"].source
    assert "WITHOUT an elevator" in core["core_width_m"].notes
    assert validate_design_brief(brief, program) == []

    rules = load_arch_rules(ARCH_RULES_PATH).rules
    tall = _resolve_core_for_elevator(_resolve_height_schedules(rules, 5))["core"]
    assert tall["elevator_required"].value is True
    assert (tall["core_width_m"].value, tall["core_depth_m"].value) == (5.5, 5.8), tall
    _pass("test_core_size_resolves_for_lift_or_no_lift", "no lift -> 2.5 x 5.0 m; lift -> 5.5 x 5.8 m")


def test_area_budget_flags_units_plus_core_over_floor():
    """Units + core must not exceed the floor. The live rules pass on
    CASA-MAA-001; a fixture core of 8 x 8 m (64 m2) on top of the level's
    allocated unit area cannot fit the 128 m2 floor and must be flagged."""
    program, brief = _program_and_brief("CASA-MAA-001")
    assert not any("exceeds the" in r for r in brief.review.reasons), brief.review.reasons

    program, big = _brief_with_rules("CASA-MAA-001", {
        "core.core_width_no_elevator_m": 8,
        "core.core_depth_no_elevator_m": 8,
    })
    allocated = program.levels[1].allocated_unit_area_m2
    assert allocated + 64 > 128, allocated
    flagged = [r for r in big.review.reasons if "exceeds the 128 m² floor" in r]
    assert len(flagged) == program.building.above_ground_levels, big.review.reasons
    _pass("test_area_budget_flags_units_plus_core_over_floor", flagged[0])


def test_brief_states_street_orientation_explicitly():
    """Phase A subtracts front/rear setbacks from width_m, so width_m is the
    front-to-back dimension. The brief restates the same numbers under
    explicit names; nothing is recomputed. CASA-MAA-001: 12 x 16 plot, 4 m
    rear setback -> 16 m street frontage, 12 m front to back, building
    16 m along the street x 8 m deep."""
    program, brief = _program_and_brief("CASA-MAA-001")
    site = brief.site
    assert (site.street_frontage_m, site.front_to_back_m) == (16.0, 12.0), site
    assert (site.buildable_street_frontage_m, site.buildable_front_to_back_m) == (16.0, 8.0), site
    assert site.front_to_back_m - site.front_setback_m - site.rear_setback_m \
        == site.buildable_front_to_back_m
    assert site.street_frontage_m - 2 * site.side_setback_m == site.buildable_street_frontage_m
    assert (site.street_frontage_m, site.front_to_back_m) == (site.depth_m, site.width_m)
    _pass("test_brief_states_street_orientation_explicitly",
          f"frontage {site.street_frontage_m:g} m, front-to-back {site.front_to_back_m:g} m")


def test_commercial_ground_floor_is_carried_to_program_and_brief():
    """CASA-MAA-002 (336 m2 floor >= 300): the whole ground floor is
    commercial. The program and the brief both carry it as a level with no
    units and a gross commercial area equal to the floor; QC Layer 1 passes;
    the small plot CASA-MAA-001 has none."""
    report, program = _report_mod.build_report("CASA-MAA-002")
    brief = build_design_brief(program, load_arch_rules(ARCH_RULES_PATH))
    p_ground = next(l for l in program.levels if l.level_role == "ground_floor")
    b_ground = next(l for l in brief.levels if l.level_role == "ground_floor")
    assert p_ground.use == b_ground.use == "commercial"
    assert p_ground.units == [] and b_ground.units == []
    assert p_ground.commercial_gross_area_m2 == b_ground.commercial_gross_area_m2 == 336.0
    assert p_ground.gross_floor_area_m2 == 336.0
    assert program.total_units == brief.total_units == 8
    assert validate_design_brief(brief, program) == []
    assert "fully commercial (336m² gross" in report["massing_program"]["explanation"]
    assert not any("commercial" in w for w in program.provenance.warnings), program.provenance.warnings

    _, small = _program_and_brief("CASA-MAA-001")
    assert all(l.commercial_gross_area_m2 is None for l in small.levels)
    _pass("test_commercial_ground_floor_is_carried_to_program_and_brief",
          "CASA-MAA-002: ground = 336 m2 commercial, 8 units")


def test_report_labels_levels_as_r_plus_n_minus_1():
    """R+N = ground + N upper floors = N+1 levels (user, 2026-11-10; Decree
    2-14-499 §3.7.1.1 §2). CASA-MAA-001 has 4 levels -> 'R+3'."""
    report, program = _report_mod.build_report("CASA-MAA-001")
    built = report["what_you_can_build"]
    assert built["max_floors"] == program.building.above_ground_levels == 4
    assert built["max_floors_label"] == "R+3", built["max_floors_label"]
    assert "4 levels incl. ground (R+3)" in built["explanation"], built["explanation"]
    assert _report_mod.r_plus_label(5) == "R+4"
    _pass("test_report_labels_levels_as_r_plus_n_minus_1", built["explanation"])


def test_room_lists_are_carried_into_the_brief_unchanged():
    """Each unit module states its rooms exactly as the rule library has
    them (user decisions 2026-11-11, docs/room_lists/README.md)."""
    rules = load_arch_rules(ARCH_RULES_PATH)
    _, brief = _program_and_brief("CASA-MAA-002")
    got = {
        m.typology_id: [(r.room_type, r.count, r.enclosed) for r in m.room_program.rooms]
        for m in brief.unit_modules
    }
    assert got == {
        "studio": [("main_room", 1, None), ("kitchen", 1, False), ("bathroom", 1, None)],
        "apartment_1BR": [("living", 1, None), ("bedroom", 1, None), ("kitchen", 1, True),
                          ("bathroom", 1, None), ("toilet", 1, None)],
        "apartment_2BR": [("living", 1, None), ("bedroom", 2, None), ("kitchen", 1, True),
                          ("bathroom", 1, None), ("toilet", 1, None)],
    }, got
    for m in brief.unit_modules:
        assert m.room_program == rules.unit_room_programs[m.typology_id], m.typology_id
        assert m.room_program.status == "estimated" and m.room_program.source, m.typology_id
    as_dict = design_brief_to_dict(brief)
    assert as_dict["unit_modules"][0]["room_program"]["rooms"], as_dict["unit_modules"][0]
    _pass("test_room_lists_are_carried_into_the_brief_unchanged")


def test_room_list_open_points_route_the_brief_to_review():
    """An undecided kitchen form or an open point in a room list must appear
    as a review reason, never be silently settled. (The real lists have had
    none since the 1BR points were decided on 2026-11-11, so this mutates a
    copy of the rule file.)"""
    _, brief = _program_and_brief("CASA-MAA-002")
    assert not any("Room list" in r for r in brief.review.reasons), brief.review.reasons

    def mutate(raw):
        one_br = raw["unit_room_programs"]["apartment_1BR"]
        next(r for r in one_br["rooms"] if r["room_type"] == "kitchen")["enclosed"] = None
        one_br["open_points"] = ["the two wet rooms need confirming."]

    path = _write_rules(mutate)
    try:
        _, program = _report_mod.build_report("CASA-MAA-002")
        flagged = build_design_brief(program, load_arch_rules(path))
        _, studio_program = _report_mod.build_report("CASA-MAA-001")
        studio_brief = build_design_brief(studio_program, load_arch_rules(path))
    finally:
        path.unlink()
    reasons = flagged.review.reasons
    assert any("apartment_1BR" in r and "kitchen form" in r for r in reasons), reasons
    assert any("apartment_1BR" in r and "two wet rooms" in r for r in reasons), reasons
    assert not any("Room list for 'studio'" in r for r in reasons), reasons
    # A program without the 1BR (CASA-MAA-001 is all studios) carries no such reason.
    assert not any("Room list" in r for r in studio_brief.review.reasons), studio_brief.review.reasons
    _pass("test_room_list_open_points_route_the_brief_to_review")


def test_typology_without_room_list_is_flagged():
    """A typology with no room list in the rule set (fixture: Sale's
    apartment_A list removed -- it has one since Bucket 16) carries
    room_program=None and the brief says so."""
    program, _ = _program_and_brief("SALE-BAB-002")
    path = _write_rules(lambda raw: raw["unit_room_programs"].pop("apartment_A"))
    try:
        brief = build_design_brief(program, load_arch_rules(path))
    finally:
        path.unlink()
    missing = [m.typology_id for m in brief.unit_modules if m.room_program is None]
    assert missing == ["apartment_A"], missing
    assert missing, [m.typology_id for m in brief.unit_modules]
    for typology_id in missing:
        assert any(f"No room list for typology_id '{typology_id}'" in r for r in brief.review.reasons), (
            typology_id, brief.review.reasons
        )
    _pass("test_typology_without_room_list_is_flagged", f"flagged: {missing}")


def test_loader_rejects_bad_room_lists():
    def expect_rejected(mutate, fragment):
        path = _write_rules(mutate)
        try:
            load_arch_rules(path)
        except ArchRulesError as e:
            assert fragment in str(e), (fragment, str(e))
        else:
            raise AssertionError(f"loader accepted a rule file that should fail: {fragment}")
        finally:
            path.unlink()

    def studio(raw):
        return raw["unit_room_programs"]["studio"]

    expect_rejected(lambda raw: raw.pop("unit_room_programs"), "unit_room_programs")
    expect_rejected(lambda raw: studio(raw).update(rooms=[]), "non-empty room list")
    expect_rejected(lambda raw: studio(raw).update(source=""), "no source")
    expect_rejected(lambda raw: studio(raw).update(status="requires_review"), "status=")
    expect_rejected(lambda raw: studio(raw)["rooms"][0].update(room_type="ballroom"), "unknown room_type")
    expect_rejected(lambda raw: studio(raw)["rooms"][0].update(count=0), "whole number >= 1")
    expect_rejected(lambda raw: studio(raw)["rooms"][0].update(count=1.5), "whole number >= 1")
    expect_rejected(lambda raw: studio(raw)["rooms"][0].update(enclosed=True), "kitchen only")
    expect_rejected(
        lambda raw: studio(raw)["rooms"].append({"room_type": "bathroom", "count": 1}), "listed twice"
    )
    _pass("test_loader_rejects_bad_room_lists")


if __name__ == "__main__":
    tests = [
        test_program_packages_phase_ab_without_recompute,
        test_brief_passes_qc_layer1_and_matches_program,
        test_qc_catches_tampered_unit_count,
        test_unreviewed_rules_route_to_architect_review,
        test_tabriquet_open_discrepancy_propagates_to_brief,
        test_project_intention_outside_rule_set_is_flagged,
        test_ces_governed_footprint_shape_is_flagged,
        test_loader_rejects_statused_rule_without_source,
        test_loader_rejects_missing_rule,
        test_loader_rejects_badly_typed_values,
        test_filled_rules_leave_review_list,
        test_height_schedule_resolves_per_building,
        test_elevator_default_only_from_r_plus_4,
        test_loader_rejects_bad_height_schedules,
        test_frontage_preference_must_rank_program_typologies,
        test_rule_vs_site_feasibility_flags,
        test_core_size_resolves_for_lift_or_no_lift,
        test_area_budget_flags_units_plus_core_over_floor,
        test_brief_states_street_orientation_explicitly,
        test_report_labels_levels_as_r_plus_n_minus_1,
        test_commercial_ground_floor_is_carried_to_program_and_brief,
        test_room_lists_are_carried_into_the_brief_unchanged,
        test_room_list_open_points_route_the_brief_to_review,
        test_typology_without_room_list_is_flagged,
        test_loader_rejects_bad_room_lists,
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
              f"-- Phase C1 Design Brief passes QC Layer 1 against the Development Program.")
