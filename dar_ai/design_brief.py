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

validate_design_brief(brief, program) is QC Layer 1: required fields
present and versioned; floor count, level roles and unit counts equal to
the Development Program; every rule value explicitly statused.
"""

import json
from dataclasses import asdict
from pathlib import Path

from .design_brief_schemas import (
    DESIGN_BRIEF_SCHEMA_VERSION,
    REQUIRED_RULES,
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
    RuleValue,
)
from .development_program import DevelopmentProgram


class ArchRulesError(ValueError):
    """Raised when an architectural rule library file is missing rules or malformed."""


def load_arch_rules(path: str | Path) -> ArchRuleLibrary:
    path = Path(path)
    with path.open(encoding="utf-8") as f:
        raw = json.load(f)

    for key in ("rule_set_id", "version", "typology", "applies_to_project_intentions", "rules"):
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
            rules[family][name] = rule

    return ArchRuleLibrary(
        rule_set_id=raw["rule_set_id"],
        version=raw["version"],
        typology=raw["typology"],
        applies_to_project_intentions=list(raw["applies_to_project_intentions"]),
        rules=rules,
        source_file=path.name,
    )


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
        )
        for lvl in program.levels
    ]

    rules_requiring_review = [
        f"{family}.{name}"
        for family, family_rules in rules.rules.items()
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
            f"footprint outline must be chosen by the designer."
        )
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
            )
            for t in program.typologies
        ],
        total_units=program.total_units,
        rules=rules.rules,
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

    if brief.provenance.rules_requiring_review and not brief.review.requires_architect_review:
        errors.append("rules require review but review.requires_architect_review is False")

    return errors


def design_brief_to_dict(brief: DesignBrief) -> dict:
    return asdict(brief)
