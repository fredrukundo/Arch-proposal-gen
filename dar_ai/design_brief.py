"""
Dar.AI — Architectural Proposal Agent
Phase C1: Architectural Design Brief builder + QC Layer 1 -- see
MVP/Architectural_Proposal_MVP_Updated.md §4 and §10.

build_design_brief(program, rules) combines a DevelopmentProgram (Phase A/B
output, copied verbatim -- floor count, level roles and unit counts are
never changed here) with an ArchRuleLibrary (data/arch_rules/<set>.json)
into one versioned DesignBrief that Grasshopper, QC and the web app read.

Review routing (doc §4: "Mark unknowns as missing/assumed and route them
for architect review"): the brief sets review.requires_architect_review
whenever any rule is still `requires_review`, the Development Program
carries warnings, the rule set doesn't cover the program's project
intention, or Phase A leaves the footprint SHAPE undetermined (CES-governed
footprint smaller than the setback rectangle -- Phase A gives only an area
there, and choosing the shape is a design decision, not a computed fact).

Rule values are type-checked on load against RULE_SPECS (a typo like
"1,20 m" or an unknown corridor type fails loudly). Once values exist, the
brief also runs rule-vs-site feasibility checks (_rule_feasibility_reasons).
These are NECESSARY conditions only -- each flags a combination that cannot
fit in ANY orientation of the buildable rectangle -- so a flag is a real
conflict for the architect to resolve, never a layout opinion, and nothing
is auto-adjusted. It also flags program typologies that frontage_preference
doesn't rank (a list of IDs that don't match the unit-mix table would
otherwise be silently ignored downstream).

Height-scheduled rule values (e.g. a stair count the fire regulation ties to
building height) are resolved against the program's above_ground_levels,
so the brief Grasshopper reads always carries plain values.

validate_design_brief(brief, program) is QC Layer 1: required fields
present and versioned; floor count, level roles and unit counts equal to
the Development Program; every rule value explicitly statused.
"""

import dataclasses
import json
from dataclasses import asdict
from pathlib import Path

from .design_brief_schemas import (
    DESIGN_BRIEF_SCHEMA_VERSION,
    HEIGHT_SCHEDULE_KEY,
    REQUIRED_RULES,
    ROOM_PROGRAM_STATUSES,
    ROOM_TYPES,
    RULE_SPECS,
    RULE_STATUSES,
    ArchRuleLibrary,
    BriefBuilding,
    BriefLevel,
    BriefProvenance,
    BriefReview,
    BriefSite,
    BriefUnitModule,
    BriefUnitRequirement,
    DesignBrief,
    RoomRequirement,
    RuleValue,
    UnitRoomProgram,
)
from .development_program import DevelopmentProgram


class ArchRulesError(ValueError):
    """Raised when an architectural rule library file is missing rules or malformed."""


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _rule_value_error(kind, value) -> str | None:
    """Returns a description of what's wrong with `value` for `kind`, or None if valid."""
    if isinstance(kind, tuple) and kind[0] == "choice":
        return None if value in kind[1] else f"must be one of {list(kind[1])}"
    if kind == "positive_number":
        return None if _is_number(value) and value > 0 else "must be a number > 0"
    if kind == "positive_int":
        return None if isinstance(value, int) and not isinstance(value, bool) and value > 0 \
            else "must be a whole number > 0"
    if kind == "ratio":
        return None if _is_number(value) and 0 <= value <= 1 else "must be a number from 0 to 1"
    if kind == "boolean":
        return None if isinstance(value, bool) else "must be true or false"
    if kind == "string":
        return None if isinstance(value, str) and value.strip() else "must be non-empty text"
    if kind == "string_list":
        ok = isinstance(value, list) and value and all(isinstance(x, str) and x.strip() for x in value)
        return None if ok else "must be a non-empty list of text values"
    if kind == "angle_list":
        ok = isinstance(value, list) and value and all(_is_number(x) and 0 <= x < 360 for x in value)
        return None if ok else "must be a non-empty list of angles in [0, 360)"
    raise ValueError(f"unknown rule kind {kind!r}")


def _schedule_error(kind, value: dict) -> str | None:
    """Checks a height schedule (see design_brief_schemas.HEIGHT_SCHEDULE_KEY)."""
    entries = value.get(HEIGHT_SCHEDULE_KEY)
    if set(value) != {HEIGHT_SCHEDULE_KEY} or not isinstance(entries, list) or not entries:
        return f"must be a plain value or {{'{HEIGHT_SCHEDULE_KEY}': [...]}}"
    previous = 0
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict) or set(entry) != {"max_levels", "value"}:
            return f"schedule entry {i} must have exactly 'max_levels' and 'value'"
        cap = entry["max_levels"]
        last = i == len(entries) - 1
        if last and cap is not None:
            return "last schedule entry must be open-ended (max_levels: null)"
        if not last and not (isinstance(cap, int) and not isinstance(cap, bool) and cap > previous):
            return "schedule max_levels must be whole numbers in ascending order"
        problem = _rule_value_error(kind, entry["value"])
        if problem:
            return f"schedule entry {i} value {entry['value']!r} {problem}"
        previous = cap if cap is not None else previous
    return None


def _resolve_height_schedules(
    rules: dict[str, dict[str, RuleValue]], above_ground_levels: int
) -> dict[str, dict[str, RuleValue]]:
    """Replaces every height-scheduled rule value with the value for this building."""
    resolved: dict[str, dict[str, RuleValue]] = {}
    for family, family_rules in rules.items():
        resolved[family] = {}
        for name, rule in family_rules.items():
            if isinstance(rule.value, dict):
                entry = next(
                    e for e in rule.value[HEIGHT_SCHEDULE_KEY]
                    if e["max_levels"] is None or above_ground_levels <= e["max_levels"]
                )
                note = (
                    f"Resolved from height schedule for {above_ground_levels} above-ground "
                    f"level(s): {rule.value[HEIGHT_SCHEDULE_KEY]}."
                )
                rule = dataclasses.replace(
                    rule,
                    value=entry["value"],
                    notes=f"{rule.notes} {note}" if rule.notes else note,
                )
            resolved[family][name] = rule
    return resolved


def _resolve_core_for_elevator(
    rules: dict[str, dict[str, RuleValue]]
) -> dict[str, dict[str, RuleValue]]:
    """When this building has no elevator, core_width_m / core_depth_m take the
    stair-only values (core_*_no_elevator_m), so a brief's core size is always
    the one for THIS building. Call after height schedules are resolved."""
    core = rules["core"]
    if core["elevator_required"].value is not False:
        return rules
    core = dict(core)
    for target, source in (
        ("core_width_m", "core_width_no_elevator_m"),
        ("core_depth_m", "core_depth_no_elevator_m"),
    ):
        src = core[source]
        note = (
            f"Resolved for a building WITHOUT an elevator: taken from core.{source} "
            f"(the with-elevator value was {core[target].value!r})."
        )
        core[target] = dataclasses.replace(
            src, notes=f"{src.notes} {note}" if src.notes else note
        )
    return {**rules, "core": core}


def _area_budget_reasons(program: DevelopmentProgram, rules: dict[str, dict[str, RuleValue]]) -> list[str]:
    """Flags any above-ground level whose allocated unit area plus the core
    area exceeds the level's gross floor area -- a NECESSARY condition only
    (walls, landings and corridors need room too), so a flag is a real
    conflict between the unit program and the core rule, never an opinion."""
    core_w, core_d = rules["core"]["core_width_m"].value, rules["core"]["core_depth_m"].value
    if core_w is None or core_d is None:
        return []
    core_area = core_w * core_d
    reasons = []
    for lvl in program.levels:
        if lvl.allocated_unit_area_m2 is None or not lvl.units:
            continue
        needed = lvl.allocated_unit_area_m2 + core_area
        if needed > lvl.gross_floor_area_m2 + 1e-9:
            reasons.append(
                f"Level {lvl.level}: units ({lvl.allocated_unit_area_m2:g} m²) + core "
                f"({core_w:g} x {core_d:g} m = {core_area:g} m²) = {needed:g} m² exceeds the "
                f"{lvl.gross_floor_area_m2:g} m² floor, before walls and circulation."
            )
    return reasons


def _load_unit_room_programs(path: Path, raw) -> dict[str, UnitRoomProgram]:
    """Strict loader for the rule library's `unit_room_programs` block."""
    if not isinstance(raw, dict):
        raise ArchRulesError(f"{path}: 'unit_room_programs' must be an object keyed by typology_id")
    programs: dict[str, UnitRoomProgram] = {}
    for typology_id, entry in raw.items():
        where = f"{path}: unit_room_programs.{typology_id}"
        if not isinstance(entry, dict):
            raise ArchRulesError(f"{where} must be an object")
        status = entry.get("status")
        if status not in ROOM_PROGRAM_STATUSES:
            raise ArchRulesError(
                f"{where} has status={status!r}; expected one of {ROOM_PROGRAM_STATUSES}"
            )
        source = entry.get("source")
        if not isinstance(source, str) or not source.strip():
            raise ArchRulesError(f"{where} has no source")
        rooms_raw = entry.get("rooms")
        if not isinstance(rooms_raw, list) or not rooms_raw:
            raise ArchRulesError(f"{where} has no rooms -- a unit type needs a non-empty room list")
        rooms: list[RoomRequirement] = []
        seen: set[str] = set()
        for r in rooms_raw:
            if not isinstance(r, dict):
                raise ArchRulesError(f"{where}: each room must be an object")
            room_type = r.get("room_type")
            if room_type not in ROOM_TYPES:
                raise ArchRulesError(
                    f"{where}: unknown room_type {room_type!r}; expected one of {ROOM_TYPES}"
                )
            if room_type in seen:
                raise ArchRulesError(f"{where}: room_type '{room_type}' listed twice -- use count")
            seen.add(room_type)
            count = r.get("count")
            if isinstance(count, bool) or not isinstance(count, int) or count < 1:
                raise ArchRulesError(
                    f"{where}: room '{room_type}' count={count!r} must be a whole number >= 1"
                )
            enclosed = r.get("enclosed")
            if room_type == "kitchen":
                if enclosed is not None and not isinstance(enclosed, bool):
                    raise ArchRulesError(f"{where}: kitchen 'enclosed' must be true, false or null")
            elif enclosed is not None:
                raise ArchRulesError(
                    f"{where}: 'enclosed' applies to the kitchen only, not '{room_type}'"
                )
            rooms.append(RoomRequirement(
                room_type=room_type, count=count, enclosed=enclosed, notes=r.get("notes"),
            ))
        open_points = entry.get("open_points", [])
        if not isinstance(open_points, list) or not all(
            isinstance(o, str) and o.strip() for o in open_points
        ):
            raise ArchRulesError(f"{where}: open_points must be a list of non-empty text")
        programs[typology_id] = UnitRoomProgram(
            typology_id=typology_id, rooms=rooms, status=status, source=source,
            notes=entry.get("notes"), open_points=list(open_points),
        )
    return programs


def _room_program_reasons(
    program: DevelopmentProgram, room_programs: dict[str, UnitRoomProgram]
) -> list[str]:
    """Review reasons about the room lists of THIS program's typologies."""
    reasons: list[str] = []
    for t in program.typologies:
        rp = room_programs.get(t.typology_id)
        if rp is None:
            reasons.append(
                f"No room list for typology_id '{t.typology_id}' in the rule set's "
                f"unit_room_programs -- its rooms cannot be drawn."
            )
            continue
        if any(r.room_type == "kitchen" and r.enclosed is None for r in rp.rooms):
            reasons.append(
                f"Room list for '{t.typology_id}': kitchen form (open counter or "
                f"separate room) is not decided."
            )
        reasons.extend(f"Room list for '{t.typology_id}': {point}" for point in rp.open_points)
    return reasons


def load_arch_rules(path: str | Path) -> ArchRuleLibrary:
    path = Path(path)
    with path.open(encoding="utf-8") as f:
        raw = json.load(f)

    for key in ("rule_set_id", "version", "typology", "applies_to_project_intentions", "rules",
                "unit_room_programs"):
        if key not in raw:
            raise ArchRulesError(f"{path}: missing top-level key '{key}'")

    rules: dict[str, dict[str, RuleValue]] = {}
    for family, names in REQUIRED_RULES.items():
        family_raw = raw["rules"].get(family)
        if family_raw is None:
            raise ArchRulesError(f"{path}: missing rule family '{family}'")
        rules[family] = {}
        for name in names:
            entry = family_raw.get(name)
            if entry is None:
                raise ArchRulesError(f"{path}: missing rule '{family}.{name}'")
            status = entry.get("status")
            if status not in RULE_STATUSES:
                raise ArchRulesError(
                    f"{path}: rule '{family}.{name}' has status={status!r}; "
                    f"expected one of {RULE_STATUSES}"
                )
            rule = RuleValue(
                value=entry.get("value"),
                status=status,
                source=entry.get("source") or "",
                unit=entry.get("unit"),
                notes=entry.get("notes"),
            )
            if status != "requires_review" and (rule.value is None or not rule.source):
                raise ArchRulesError(
                    f"{path}: rule '{family}.{name}' is '{status}' but has no value "
                    f"and/or no source -- use status 'requires_review' for unknowns"
                )
            if rule.value is not None:
                kind = RULE_SPECS[family][name]
                problem = (
                    _schedule_error(kind, rule.value) if isinstance(rule.value, dict)
                    else _rule_value_error(kind, rule.value)
                )
                if problem:
                    raise ArchRulesError(
                        f"{path}: rule '{family}.{name}' value {rule.value!r} {problem}"
                    )
            rules[family][name] = rule

    return ArchRuleLibrary(
        rule_set_id=raw["rule_set_id"],
        version=raw["version"],
        typology=raw["typology"],
        applies_to_project_intentions=list(raw["applies_to_project_intentions"]),
        rules=rules,
        source_file=path.name,
        unit_room_programs=_load_unit_room_programs(path, raw["unit_room_programs"]),
    )


def _rule_feasibility_reasons(
    rules: dict[str, dict[str, RuleValue]], buildable_width_m: float, buildable_depth_m: float
) -> list[str]:
    """Rule-vs-site conflicts that cannot be resolved by any orientation of the
    buildable rectangle. Only checks rules that have values."""
    def val(family, name):
        return rules[family][name].value

    reasons: list[str] = []
    long_side = max(buildable_width_m, buildable_depth_m)
    short_side = min(buildable_width_m, buildable_depth_m)
    rect = f"{buildable_width_m:g} x {buildable_depth_m:g} m buildable rectangle"

    min_depth, max_depth = val("unit_placement", "unit_min_depth_m"), val("unit_placement", "unit_max_depth_m")
    if min_depth is not None and max_depth is not None and min_depth > max_depth:
        reasons.append(
            f"Rule conflict: unit_min_depth_m ({min_depth:g}) > unit_max_depth_m ({max_depth:g})."
        )

    core_w, core_d = val("core", "core_width_m"), val("core", "core_depth_m")
    if core_w is not None and core_d is not None:
        if max(core_w, core_d) > long_side or min(core_w, core_d) > short_side:
            reasons.append(
                f"Core {core_w:g} x {core_d:g} m does not fit the {rect} in either orientation."
            )

    corridor, corridor_w = val("circulation", "corridor_typology"), val("circulation", "corridor_min_clear_width_m")
    if min_depth is not None and corridor_w is not None and corridor in ("single_loaded", "double_loaded"):
        rows = 2 if corridor == "double_loaded" else 1
        span = rows * min_depth + corridor_w
        if span > long_side:
            reasons.append(
                f"A {corridor} corridor ({corridor_w:g} m) with {rows} row(s) of units at the "
                f"minimum depth ({min_depth:g} m) needs {span:g} m, more than the longest side "
                f"of the {rect}."
            )
    return reasons


def _resolve_circulation(
    rules: dict[str, dict[str, RuleValue]], program: DevelopmentProgram
) -> tuple[dict[str, dict[str, RuleValue]], list[str]]:
    """Switch corridor_typology to double_loaded (and unit_access to
    from_corridor) when a residential floor has more units than one landing
    serves. Daba.Dar's corridor_typology note anticipates the switch ("Switch
    to single_loaded or double_loaded based on floor plate geometry"); the
    threshold is circulation.max_units_per_landing, so a switched value takes
    that rule's status. Returns (rules, review reasons)."""
    limit = rules["circulation"]["max_units_per_landing"]
    most = max((sum(u.count for u in l.units) for l in program.levels), default=0)
    if limit.value is None or most <= limit.value:
        return rules, []
    note = (f"Resolved for this building: {most} units on a floor, more than "
            f"circulation.max_units_per_landing ({limit.value}).")
    resolved = {family: dict(family_rules) for family, family_rules in rules.items()}
    for family, name, value in (("circulation", "corridor_typology", "double_loaded"),
                                ("entrances", "unit_access", "from_corridor")):
        rule = resolved[family][name]
        resolved[family][name] = dataclasses.replace(
            rule, value=value, status=limit.status,
            source=f"{rule.source} | switched by {limit.source}",
            notes=f"{rule.notes} {note}" if rule.notes else note,
        )
    return resolved, [
        f"Circulation switched to a double-loaded corridor: {most} units on a floor, more than "
        f"{limit.value} per landing (corridor_typology was '{rules['circulation']['corridor_typology'].value}')."
    ]


def _floor_plate(env, rules: dict[str, dict[str, RuleValue]]) -> tuple[float, float, str]:
    """(street frontage, front-to-back depth, source) of the plate the design uses."""
    frontage, depth = env.buildable_depth_m, env.buildable_width_m
    rect = frontage * depth
    if env.footprint_source == "ces" and env.footprint_area_m2 < rect - 1e-9 and frontage > 0:
        shape = rules["unit_placement"]["ces_footprint_shape"].value
        if shape == "full_frontage_reduced_depth":
            return frontage, round(env.footprint_area_m2 / frontage, 4), \
                "ces_full_frontage_reduced_depth"
    return frontage, depth, "setback_rectangle"


def build_design_brief(program: DevelopmentProgram, rules: ArchRuleLibrary) -> DesignBrief:
    env = program.envelope
    ranges = {t.typology_id: t.net_area_m2 for t in program.typologies}

    levels = [
        BriefLevel(
            level=lvl.level,
            level_role=lvl.level_role,
            use=lvl.use,
            gross_floor_area_m2=lvl.gross_floor_area_m2,
            repeats_typical_floor=lvl.level_role == "typical_floor",
            units=[
                BriefUnitRequirement(
                    typology_id=u.typology,
                    count=u.count,
                    target_net_area_m2=u.avg_area_m2,
                    net_area_range_m2=ranges[u.typology],
                )
                for u in lvl.units
            ],
            commercial_gross_area_m2=lvl.commercial_gross_area_m2,
        )
        for lvl in program.levels
    ]

    brief_rules = _resolve_height_schedules(rules.rules, program.building.above_ground_levels)
    brief_rules = _resolve_core_for_elevator(brief_rules)
    brief_rules, circulation_reasons = _resolve_circulation(brief_rules, program)
    plate_frontage, plate_depth, plate_source = _floor_plate(env, brief_rules)

    rules_requiring_review = [
        f"{family}.{name}"
        for family, family_rules in brief_rules.items()
        for name, rule in family_rules.items()
        if rule.status == "requires_review"
    ]

    reasons: list[str] = []
    if rules_requiring_review:
        reasons.append(
            f"{len(rules_requiring_review)} architectural rule value(s) in "
            f"'{rules.rule_set_id}' are 'requires_review' (see "
            f"provenance.rules_requiring_review)."
        )
    if program.provenance.project_intention not in rules.applies_to_project_intentions:
        reasons.append(
            f"Rule set '{rules.rule_set_id}' covers project intention(s) "
            f"{rules.applies_to_project_intentions}, but this program was built for "
            f"'{program.provenance.project_intention}'."
        )
    setback_rect_m2 = env.buildable_width_m * env.buildable_depth_m
    if env.footprint_source == "ces" and env.footprint_area_m2 < setback_rect_m2:
        reasons.append(
            f"Footprint is CES-governed: {env.footprint_area_m2:g} m² inside a "
            f"{env.buildable_width_m:g} x {env.buildable_depth_m:g} m setback rectangle "
            f"({setback_rect_m2:g} m²). Phase A fixes the area, not the shape -- the "
            f"footprint outline must be chosen by the designer. Proposed plate "
            f"(unit_placement.ces_footprint_shape, estimated): {plate_frontage:g} m along the "
            f"street x {plate_depth:g} m deep."
        )
    reasons.extend(circulation_reasons)
    reasons.extend(
        _rule_feasibility_reasons(brief_rules, env.buildable_width_m, env.buildable_depth_m)
    )
    reasons.extend(_area_budget_reasons(program, brief_rules))
    frontage = brief_rules["unit_placement"]["frontage_preference"].value
    if frontage is not None:
        unranked = [t.typology_id for t in program.typologies if t.typology_id not in frontage]
        if unranked:
            reasons.append(
                f"frontage_preference {frontage} does not rank this program's "
                f"typology_id(s) {unranked} -- the IDs must match the unit-mix table."
            )
    reasons.extend(_room_program_reasons(program, rules.unit_room_programs))
    if program.provenance.warnings:
        reasons.append(
            f"Development Program carries {len(program.provenance.warnings)} warning(s) "
            f"(see provenance.program_warnings)."
        )

    return DesignBrief(
        schema_version=DESIGN_BRIEF_SCHEMA_VERSION,
        brief_id=program.plot.plot_id,
        site=BriefSite(
            plot_id=program.plot.plot_id,
            width_m=program.plot.width_m,
            depth_m=program.plot.depth_m,
            area_m2=program.plot.area_m2,
            front_setback_m=program.zoning.front_setback_m,
            rear_setback_m=program.zoning.rear_setback_m,
            side_setback_m=program.zoning.side_setback_m,
            buildable_width_m=env.buildable_width_m,
            buildable_depth_m=env.buildable_depth_m,
            footprint_area_m2=env.footprint_area_m2,
            footprint_source=env.footprint_source,
            street_frontage_m=program.plot.depth_m,
            front_to_back_m=program.plot.width_m,
            buildable_street_frontage_m=env.buildable_depth_m,
            buildable_front_to_back_m=env.buildable_width_m,
            plate_street_frontage_m=plate_frontage,
            plate_front_to_back_m=plate_depth,
            plate_source=plate_source,
        ),
        building=BriefBuilding(
            above_ground_levels=program.building.above_ground_levels,
            floor_to_floor_m=program.building.floor_to_floor_m,
            realized_height_m=program.building.realized_height_m,
            has_underground=program.building.has_underground,
            typical_levels=list(program.building.typical_levels),
            typical_floor_repeat_count=len(program.building.typical_levels),
            top_floor_condition=program.building.top_floor_condition,
        ),
        levels=levels,
        unit_modules=[
            BriefUnitModule(
                typology_id=t.typology_id,
                label=t.label,
                net_area_range_m2=t.net_area_m2,
                readiness=t.readiness,
                room_program=rules.unit_room_programs.get(t.typology_id),
            )
            for t in program.typologies
        ],
        total_units=program.total_units,
        rules=brief_rules,
        provenance=BriefProvenance(
            development_program_schema_version=program.schema_version,
            rule_set_id=rules.rule_set_id,
            rule_set_version=rules.version,
            rule_set_source=rules.source_file,
            phase_a_validation=program.provenance.phase_a_validation,
            unit_mix_readiness=program.provenance.unit_mix_readiness,
            program_warnings=list(program.provenance.warnings),
            rules_requiring_review=rules_requiring_review,
        ),
        review=BriefReview(requires_architect_review=bool(reasons), reasons=reasons),
    )


def validate_design_brief(brief: DesignBrief, program: DevelopmentProgram) -> list[str]:
    """QC Layer 1. Returns a list of error strings; empty means the brief passes."""
    errors: list[str] = []

    if brief.schema_version != DESIGN_BRIEF_SCHEMA_VERSION:
        errors.append(
            f"schema_version={brief.schema_version!r}, expected {DESIGN_BRIEF_SCHEMA_VERSION!r}"
        )
    if brief.brief_id != program.plot.plot_id:
        errors.append(f"brief_id={brief.brief_id!r} != program plot_id={program.plot.plot_id!r}")

    if brief.building.above_ground_levels != program.building.above_ground_levels:
        errors.append(
            f"above_ground_levels {brief.building.above_ground_levels} != program "
            f"{program.building.above_ground_levels}"
        )
    brief_roles = [(l.level, l.level_role) for l in brief.levels]
    program_roles = [(l.level, l.level_role) for l in program.levels]
    if brief_roles != program_roles:
        errors.append(f"level roles {brief_roles} != program {program_roles}")

    program_units = {
        l.level: sorted((u.typology, u.count) for u in l.units) for l in program.levels
    }
    for lvl in brief.levels:
        brief_units = sorted((u.typology_id, u.count) for u in lvl.units)
        if brief_units != program_units.get(lvl.level, []):
            errors.append(
                f"level {lvl.level} units {brief_units} != program "
                f"{program_units.get(lvl.level, [])}"
            )
    brief_total = sum(u.count for l in brief.levels for u in l.units)
    if brief_total != program.total_units or brief.total_units != program.total_units:
        errors.append(
            f"total units (levels sum {brief_total}, total_units {brief.total_units}) "
            f"!= program {program.total_units}"
        )

    for family, names in REQUIRED_RULES.items():
        family_rules = brief.rules.get(family)
        if family_rules is None:
            errors.append(f"missing rule family '{family}'")
            continue
        for name in names:
            rule = family_rules.get(name)
            if rule is None:
                errors.append(f"missing rule '{family}.{name}'")
            elif rule.status not in RULE_STATUSES:
                errors.append(f"rule '{family}.{name}' has invalid status {rule.status!r}")
            elif rule.status != "requires_review" and (rule.value is None or not rule.source):
                errors.append(f"rule '{family}.{name}' is '{rule.status}' without value/source")
            elif isinstance(rule.value, dict):
                errors.append(f"rule '{family}.{name}' carries an unresolved height schedule")

    if brief.provenance.rules_requiring_review and not brief.review.requires_architect_review:
        errors.append("rules require review but review.requires_architect_review is False")

    return errors


def design_brief_to_dict(brief: DesignBrief) -> dict:
    return asdict(brief)
