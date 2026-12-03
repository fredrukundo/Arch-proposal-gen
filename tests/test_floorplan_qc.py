"""
Dar.AI — Architectural Proposal Agent
QC Layer 2 tests: floor-plan checks on a Geometry Result against its Design
Brief (dar_ai/floorplan_qc.py; MVP/Architectural_Proposal_MVP_Updated.md §10).

No Grasshopper output exists yet, so every result here is a TEST FIXTURE:
the illustrative sample shipped to the designer
(handoff/c2_grasshopper/samples/CASA-MAA-002.result.sample.json, which
passes every check), damaged in exactly ONE way per case. The damaged values
are chosen only to trip one check -- they are not architectural data. The
brief is the real CASA-MAA-002 brief built through the report pipeline.
"""

import copy
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import (
    build_design_brief,
    load_arch_rules,
    parse_geometry_result,
    qc_report_to_dict,
    run_floorplan_qc,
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


def _brief(plot_id: str, rule_overrides: dict | None = None):
    """The plot's real brief; `rule_overrides` ("family.name" -> (value, status))
    rewrites rules in a temp copy of the library -- TEST FIXTURES only."""
    path = ARCH_RULES_PATH
    if rule_overrides:
        raw = json.loads(ARCH_RULES_PATH.read_text(encoding="utf-8"))
        for key, (value, status) in rule_overrides.items():
            family, name = key.split(".")
            raw["rules"][family][name].update(value=value, status=status, source="test fixture")
        tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(raw, tmp)
        tmp.close()
        path = Path(tmp.name)
    try:
        _, program = _report_mod.build_report(plot_id)
        # The brief every command now writes is plan-adjusted
        # (dar_ai/plan_adjustment.py: CASA-MAA-002 gets a 5th flat). Overridden
        # rules are swapped into that SAME brief, so the fixture keeps the
        # sample's unit count whatever the overridden rules would draw.
        import dataclasses
        from dar_ai.plan_adjustment import run_design
        adjusted = run_design(program, load_arch_rules(ARCH_RULES_PATH)).brief
        if not rule_overrides:
            return adjusted
        overridden = build_design_brief(program, load_arch_rules(path))
        return dataclasses.replace(adjusted, rules=overridden.rules)
    finally:
        if rule_overrides:
            path.unlink()


BRIEF = _brief("CASA-MAA-002")
SAMPLE = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


def _qc(mutate=None, brief=BRIEF):
    data = copy.deepcopy(SAMPLE)
    if mutate:
        mutate(data)
    return run_floorplan_qc(parse_geometry_result(data, brief), brief)


def _only(report, check: str, severity: str):
    """Assert the report has exactly one finding, with this check id and severity."""
    assert len(report.findings) == 1, [(f.check, f.severity, f.message) for f in report.findings]
    f = report.findings[0]
    assert (f.check, f.severity) == (check, severity), (f.check, f.severity, f.message)
    assert report.passed == (severity != "fail")
    assert report.requires_architect_review
    return f


def _lvl(d):
    return d["levels"][0]


def _room(d, unit_index: int, room_type: str):
    return next(r for r in _lvl(d)["units"][unit_index]["rooms"] if r["room_type"] == room_type)


def test_sample_passes_every_check_and_is_flagged_illustrative():
    report = _qc()
    assert report.findings == [], [(f.check, f.message) for f in report.findings]
    assert report.passed and report.fail_count == 0 and report.warning_count == 0
    assert report.levels_checked == [1]
    assert report.is_illustrative_sample
    assert any("ILLUSTRATIVE SAMPLE" in r for r in report.review_reasons)
    # what this version cannot check is stated, never silently skipped
    joined = " | ".join(report.not_checked)
    assert "Wet-area adjacency" in joined and "Doors inside units" in joined, joined
    assert "[-1, 0, 2]" in joined, joined
    json.dumps(qc_report_to_dict(report))  # report is serialisable
    _pass("test_sample_passes_every_check_and_is_flagged_illustrative",
          f"{len(report.not_checked)} not-checked notes")


def test_unit_missing_a_required_room_is_flagged():
    """Each unit must contain the rooms its type's room list requires. The
    lists are `estimated`, so a missing room is a warning (severity follows
    the list's status, like every other check)."""
    def drop_toilet(d):
        unit = next(u for u in _lvl(d)["units"] if u["typology_id"] == "apartment_2BR")
        unit["rooms"] = [r for r in unit["rooms"] if r["room_type"] != "toilet"]

    f = _only(_qc(drop_toilet), "unit.required_rooms", "warning")
    assert "1 x toilet, 0 drawn" in f.message, f.message
    assert f.rule == "unit_room_programs.apartment_2BR" and f.rule_status == "estimated", f

    # an open kitchen does not satisfy a room list that asks for a separate one
    def open_kitchen(d):
        unit = next(u for u in _lvl(d)["units"] if u["typology_id"] == "apartment_1BR")
        for r in unit["rooms"]:
            if r["room_type"] == "kitchen":
                r["room_type"] = "kitchen_open"

    f = _only(_qc(open_kitchen), "unit.required_rooms", "warning")
    assert "kitchen (separate)" in f.message, f.message
    _pass("test_unit_missing_a_required_room_is_flagged")


def test_new_room_minimums_are_checked():
    """Bucket 11 minimums (kitchen/bathroom width, WC, studio main room) are
    `estimated` rules -> warnings."""
    def narrow(room_type, width):
        def mutate(d):
            unit = next(u for u in _lvl(d)["units"]
                        if any(r["room_type"] == room_type for r in u["rooms"]))
            next(r for r in unit["rooms"] if r["room_type"] == room_type)["min_width_m"] = width
        return mutate

    for room_type, width, rule in (
        ("kitchen", 1.5, "room_rules.kitchen_min_width_m"),
        ("bathroom", 1.2, "room_rules.bathroom_min_width_m"),
        ("toilet", 0.8, "room_rules.toilet_min_width_m"),
        ("main_room", 2.5, "room_rules.main_room_min_width_m"),
    ):
        f = _only(_qc(narrow(room_type, width)), "room.min_width", "warning")
        assert f.rule == rule and f.measured == width, (room_type, f)
    _pass("test_new_room_minimums_are_checked")


def test_program_mismatches_fail():
    """Dropping a unit, reporting it unplaced, or drawing a typology the brief
    does not define are all contradictions of the Development Program."""
    f = _only(_qc(lambda d: _lvl(d)["units"].pop()), "program.unit_count", "fail")
    assert f.required == {"apartment_1BR": 1, "apartment_2BR": 1, "studio": 3}, f.required

    def dropped_and_reported(d):
        gone = _lvl(d)["units"].pop()
        _lvl(d)["unplaced_units"].append(
            {"typology_id": gone["typology_id"], "count": 1, "reason": "did not fit"})
    report = _qc(dropped_and_reported)
    assert sorted(f.check for f in report.findings) == ["program.unit_count", "program.unplaced_units"]
    assert not report.passed and report.fail_count == 2

    def unknown(d):
        _lvl(d)["units"][0]["typology_id"] = "loft"
    checks = sorted(f.check for f in _qc(unknown).findings)
    assert checks == ["program.unit_count", "program.unknown_typology"], checks
    _pass("test_program_mismatches_fail", f.message)


def test_envelope_overruns_fail():
    """CASA-MAA-002: 24 m buildable frontage, 14 m front to back, 336 m2."""
    f = _only(_qc(lambda d: _lvl(d)["footprint"].update(width_m=24.5)), "envelope.frontage", "fail")
    assert (f.measured, f.required) == (24.5, 24.0)
    _only(_qc(lambda d: _lvl(d)["footprint"].update(depth_m=14.2)), "envelope.depth", "fail")
    _only(_qc(lambda d: _lvl(d)["footprint"].update(area_m2=340.0)), "envelope.area", "fail")
    # rounding tolerance only: 24.005 m is not an overrun
    assert _qc(lambda d: _lvl(d)["footprint"].update(width_m=24.005)).findings == []
    _pass("test_envelope_overruns_fail", f.message)


def test_core_checks():
    """Stair count is a verified rule (Decree 2-14-499) -> fail when short.
    The stair-only core size is an estimated rule -> warning when smaller.
    An elevator nobody required is a deviation, not a breach -> warning."""
    f = _only(_qc(lambda d: _lvl(d)["core"].update(stair_count=0)), "core.stair_count", "fail")
    assert f.rule == "core.stair_count" and f.rule_status == "verified" and "2-14-499" in f.rule_source
    _only(_qc(lambda d: _lvl(d)["core"].update(stair_count=2)), "core.stair_count", "warning")
    _only(_qc(lambda d: _lvl(d)["core"].update(elevator_present=True)), "core.elevator", "warning")
    _only(_qc(lambda d: _lvl(d)["core"].update(components_fit_inside_core=False)),
          "core.components_fit", "fail")
    size = _only(_qc(lambda d: _lvl(d)["core"].update(width_m=2.2)), "core.size", "warning")
    assert size.rule_status == "estimated"
    # same core drawn the other way round (5.0 x 2.5) is fine
    assert _qc(lambda d: _lvl(d)["core"].update(width_m=5.0, depth_m=2.5)).findings == []
    _pass("test_core_checks", size.message)


def test_required_elevator_missing_fails():
    """A building whose brief requires an elevator (fixture: schedule forcing
    one at any height) but whose plan has none breaks a configured rule."""
    brief = _brief("CASA-MAA-002", {"core.elevator_required": (True, "configured")})
    assert brief.rules["core"]["elevator_required"].value is True

    def with_lift_core(d):  # brief now expects the with-lift core size
        _lvl(d)["core"].update(width_m=5.5, depth_m=5.8)
    report = _qc(with_lift_core, brief=brief)
    f = _only(report, "core.elevator", "fail")
    assert f.rule_status == "configured"
    _pass("test_required_elevator_missing_fails", f.message)


def test_circulation_checks_fail():
    f = _only(_qc(lambda d: _lvl(d)["circulation"].update(min_clear_width_m=0.9)),
              "circulation.min_width", "fail")
    assert (f.measured, f.required, f.rule_status) == (0.9, 1.4, "configured")
    # another permitted typology is a deviation from the brief -> warning;
    # a typology outside the rule's options is a breach -> by the rule's status
    _only(_qc(lambda d: _lvl(d)["circulation"].update(corridor_typology="double_loaded")),
          "circulation.typology", "warning")
    _only(_qc(lambda d: _lvl(d)["circulation"].update(corridor_typology="gallery")),
          "circulation.typology", "fail")
    _pass("test_circulation_checks_fail", f.message)


def test_unit_checks():
    """Travel distance (verified, 15 m) and connection -> fail. Unit depth
    (estimated rules, 5-9 m) and the size range (estimated unit-mix data)
    -> warning."""
    f = _only(_qc(lambda d: _lvl(d)["units"][0].update(travel_distance_to_stair_m=16.0)),
              "unit.travel_distance", "fail")
    assert f.subject == "L1-U01" and f.required == 15 and f.rule_status == "verified"
    _only(_qc(lambda d: _lvl(d)["units"][1].update(connected_to_circulation=False)),
          "unit.connected", "fail")
    _only(_qc(lambda d: _lvl(d)["units"][0].update(depth_from_facade_m=9.5)), "unit.depth_max", "warning")
    _only(_qc(lambda d: _lvl(d)["units"][0].update(depth_from_facade_m=4.0)), "unit.depth_min", "warning")
    area = _only(_qc(lambda d: _lvl(d)["units"][0].update(net_area_m2=70.0)), "unit.area_range", "warning")
    assert area.required == [50, 65], area.required  # apartment_1BR range
    _pass("test_unit_checks", f.message)


def test_room_checks():
    """Room minimums and the facade-opening requirement are configured rules
    -> fail. The window ratio is an estimated rule -> warning."""
    f = _only(_qc(lambda d: _room(d, 0, "bedroom").update(area_m2=8.0, window_area_m2=1.4)),
              "room.min_area", "fail")
    assert f.subject == "L1-U01/bedroom#1" and f.required == 9.0
    _only(_qc(lambda d: _room(d, 0, "living").update(min_width_m=2.5)), "room.min_width", "fail")
    _only(_qc(lambda d: _room(d, 0, "kitchen").update(area_m2=4.0)), "room.min_area", "fail")
    _only(_qc(lambda d: _room(d, 0, "bedroom").update(has_facade_opening=False, window_area_m2=0)),
          "room.facade_opening", "fail")
    w = _only(_qc(lambda d: _room(d, 0, "living").update(window_area_m2=1.0)),
              "room.window_ratio", "warning")
    assert w.rule_status == "estimated"
    # since Bucket 16 a kitchen needs a facade window too (verified, art. 63)
    k = _only(_qc(lambda d: _room(d, 0, "kitchen").update(has_facade_opening=False)),
              "room.facade_opening", "fail")
    assert k.rule_status == "verified"
    _pass("test_room_checks", w.message)


def test_light_air_entrance_and_depth_checks():
    """Bucket 16 checks, all against `verified` rules (Casablanca's Arrete
    Municipal Permanent) -> fail: kitchen window >= 1 m2, every bathroom/WC
    ventilated, shaft of the minimum section, an entrance door, and a
    habitable room no deeper than 2 x the height to the top of its window."""
    def small_kitchen_window(d):      # a studio's 4 m2 kitchen zone: 0.9 m2 meets 1/6, not 1 m2
        unit = next(i for i, u in enumerate(_lvl(d)["units"]) if u["typology_id"] == "studio")
        _room(d, unit, "kitchen_open").update(window_area_m2=0.9)
    _only(_qc(small_kitchen_window), "room.kitchen_window", "fail")
    v = _only(_qc(lambda d: _room(d, 0, "bathroom").update(opens_onto="none")),
              "room.ventilation", "fail")
    assert v.rule == "daylight_openings.wet_rooms_require_ventilation"
    no_shaft = _qc(lambda d: _lvl(d)["units"][0].update(ventilation_shafts=[]))
    assert [(f.check, f.severity, f.subject) for f in no_shaft.findings] == [
        ("room.ventilation", "fail", "L1-U01/bathroom#1"),
        ("room.ventilation", "fail", "L1-U01/toilet#1")], no_shaft.findings
    s = _only(_qc(lambda d: _lvl(d)["units"][0]["ventilation_shafts"][0].update(width_m=0.6)),
              "unit.shaft_size", "fail")
    assert s.required == 0.8
    _only(_qc(lambda d: _lvl(d)["units"][0].update(has_entrance_door=False)),
          "unit.entrance_door", "fail")
    deep = _only(_qc(lambda d: _room(d, 0, "living").update(depth_from_window_m=6.0)),
                 "room.depth_to_window", "fail")
    assert deep.required == 2.0 and deep.measured == 6.0
    # 4.6 m (2 x (0.90 sill + 1.40 window)) is allowed
    assert _qc(lambda d: _room(d, 0, "living").update(depth_from_window_m=4.6)).findings == []
    # a result that does not report ventilation (schema 1.0 style) says so
    def silent(d):
        for room in _lvl(d)["units"][0]["rooms"]:
            room.pop("opens_onto", None)
    report = _qc(silent)
    assert report.findings == [] and any("do not report how they are ventilated" in n
                                         for n in report.not_checked), report.not_checked
    _pass("test_light_air_entrance_and_depth_checks")


def test_overlap_and_area_budget_fail():
    def overlap(d):
        _lvl(d)["overlaps"].append({"a": "L1-U01", "b": "L1-U02", "area_m2": 1.5})
    f = _only(_qc(overlap), "overlap", "fail")
    assert f.subject == "L1-U01 & L1-U02"

    # units 229.43 m2 + core 12.5 m2 on a floor plate drawn at only 240 m2
    budget = _only(_qc(lambda d: _lvl(d)["footprint"].update(area_m2=240.0)), "area_budget", "fail")
    _pass("test_overlap_and_area_budget_fail", budget.message)


def test_severity_follows_rule_status():
    """The same broken measurement is a warning against an `estimated` rule
    and a fail once that rule is `configured`/`verified` -- severity is
    never hard-coded per check."""
    def too_deep(d):
        _lvl(d)["units"][0].update(depth_from_facade_m=9.5)
    assert _only(_qc(too_deep), "unit.depth_max", "warning").rule_status == "estimated"

    firm = _brief("CASA-MAA-002", {"unit_placement.unit_max_depth_m": (9.0, "configured")})
    assert _only(_qc(too_deep, brief=firm), "unit.depth_max", "fail").rule_status == "configured"
    _pass("test_severity_follows_rule_status", "estimated -> warning; configured -> fail")


def test_rule_without_value_is_not_checked_and_says_so():
    brief = _brief("CASA-MAA-002", {"circulation.max_travel_distance_m": (None, "requires_review")})
    report = _qc(lambda d: _lvl(d)["units"][0].update(travel_distance_to_stair_m=40.0), brief=brief)
    assert not any(f.check == "unit.travel_distance" for f in report.findings)
    assert any("circulation.max_travel_distance_m" in n for n in report.not_checked), report.not_checked
    _pass("test_rule_without_value_is_not_checked_and_says_so")


def test_generator_warnings_and_missing_rooms_are_surfaced():
    def edit(d):
        _lvl(d)["warnings"].append("corner unit has an irregular shape")
        _lvl(d)["units"][3]["rooms"] = []
    report = _qc(edit)
    # a unit without rooms misses its room list (estimated -> warning)
    f = _only(report, "unit.required_rooms", "warning")
    assert "no rooms drawn" in f.message and report.passed
    assert report.generator_warnings == ["Level 1: corner unit has an irregular shape"]
    assert any("generator reported 1 warning" in r for r in report.review_reasons)
    assert any("1 unit(s) reported no rooms" in n for n in report.not_checked), report.not_checked
    _pass("test_generator_warnings_and_missing_rooms_are_surfaced")


if __name__ == "__main__":
    tests = [
        test_sample_passes_every_check_and_is_flagged_illustrative,
        test_unit_missing_a_required_room_is_flagged,
        test_new_room_minimums_are_checked,
        test_program_mismatches_fail,
        test_envelope_overruns_fail,
        test_core_checks,
        test_required_elevator_missing_fails,
        test_circulation_checks_fail,
        test_unit_checks,
        test_room_checks,
        test_light_air_entrance_and_depth_checks,
        test_overlap_and_area_budget_fail,
        test_severity_follows_rule_status,
        test_rule_without_value_is_not_checked_and_says_so,
        test_generator_warnings_and_missing_rooms_are_surfaced,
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
              f"-- QC Layer 2 flags each broken floor-plan fixture with the right check and severity.")
