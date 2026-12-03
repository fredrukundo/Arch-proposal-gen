"""
Dar.AI — Architectural Proposal Agent
QC Layer 2 — floor-plan geometry checks
(MVP/Architectural_Proposal_MVP_Updated.md §10: "Never let geometry silently
violate the Development Program").

    Design Brief + Geometry Result (what Grasshopper drew)  ->  QCReport

run_floorplan_qc(result, brief) compares the MEASUREMENTS Grasshopper
reported (dar_ai/geometry_result.py) with the Design Brief and returns a
list of findings. It never changes the brief, the program or the result.

SEVERITY POLICY (user decision 2026-11-10) -- no thresholds are invented;
each finding inherits the firmness of what it was checked against:

    fail     the plan contradicts the Development Program / envelope, or
             breaks a rule whose status is `verified` (regulation) or
             `configured` (Daba.Dar default)
    warning  the plan breaks a rule whose status is `estimated` (a labelled
             working assumption), or deviates from the brief without
             breaking a rule (e.g. an elevator drawn where none is required)

    A rule still `requires_review` (no value) is not checked; it is listed
    under `not_checked`.

Either severity routes the plan to architect review. A `fail` also means
the plan must not be presented as matching the program (`passed = False`).

TOLERANCE: only measurement rounding -- LENGTH_TOLERANCE_M and
AREA_TOLERANCE_M2. There is deliberately NO design tolerance (such as "area
within 5% of target"); none has been given.

NOT COVERED IN THIS VERSION (also reported in QCReport.not_checked):
  - doors and wet-area adjacency/stacking: the return contract (schema 1.0)
    has no fields for them;
  - "required rooms exist": the room list per unit typology is undefined,
    so only the rooms actually reported are checked;
  - independent re-measurement from outlines: the reported measurements are
    trusted as given;
  - levels of the brief that the result does not contain.

An illustrative sample result (`is_illustrative_sample`) can be run through
the checks to demonstrate the report format, but its report is flagged and
is never evidence about a design.
"""

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from .design_brief_schemas import RULE_SPECS, DesignBrief, RuleValue
from .geometry_result import GeometryResult, ResultLevel

FLOORPLAN_QC_SCHEMA_VERSION = "1.0"

# Measurement rounding only -- not design tolerances.
LENGTH_TOLERANCE_M = 0.01
AREA_TOLERANCE_M2 = 0.01

Severity = Literal["fail", "warning"]

# Room rules: room_type -> [(rule name, measured attribute, check id)]
_ROOM_MINIMUMS: dict[str, list[tuple[str, str, str]]] = {
    "bedroom": [("bedroom_min_area_m2", "area_m2", "room.min_area"),
                ("bedroom_min_width_m", "min_width_m", "room.min_width")],
    "living": [("living_min_area_m2", "area_m2", "room.min_area"),
               ("living_min_width_m", "min_width_m", "room.min_width")],
    # kitchen = a separate (enclosed) kitchen; an open kitchen zone is reported
    # as "kitchen_open" and has no minimum in the rule library.
    "kitchen": [("kitchen_min_area_m2", "area_m2", "room.min_area"),
                ("kitchen_min_width_m", "min_width_m", "room.min_width")],
    "bathroom": [("bathroom_min_area_m2", "area_m2", "room.min_area"),
                 ("bathroom_min_width_m", "min_width_m", "room.min_width")],
    "toilet": [("toilet_min_area_m2", "area_m2", "room.min_area"),
               ("toilet_min_width_m", "min_width_m", "room.min_width")],
    "main_room": [("main_room_min_area_m2", "area_m2", "room.min_area"),
                  ("main_room_min_width_m", "min_width_m", "room.min_width")],
    "hall": [("hall_min_width_m", "min_width_m", "room.min_width")],
    # a studio's open kitchen zone (Arrete Municipal Permanent art. 63: 4 m2
    # in a one-room flat)
    "kitchen_open": [("studio_kitchen_min_area_m2", "area_m2", "room.min_area")],
}
_HABITABLE = ("living", "bedroom", "main_room")
_WET = ("bathroom", "toilet")


def _drawn_room_type(room_type: str, enclosed: bool | None) -> tuple[str, ...]:
    """Room types in a result that satisfy one room-list entry of the brief."""
    if room_type != "kitchen":
        return (room_type,)
    if enclosed is True:
        return ("kitchen",)
    if enclosed is False:
        return ("kitchen_open",)
    return ("kitchen", "kitchen_open")


@dataclass(frozen=True)
class QCFinding:
    severity: Severity
    check: str                    # stable id, e.g. "unit.travel_distance"
    level: int
    subject: str                  # "level", "core", "circulation", a unit_id, or "<unit_id>/<room_type>#n"
    message: str                  # plain sentence with the numbers
    measured: Any = None          # what Grasshopper reported
    required: Any = None          # what the brief requires
    rule: str | None = None       # "family.name" when a rule was involved
    rule_status: str | None = None
    rule_source: str | None = None


@dataclass(frozen=True)
class QCReport:
    schema_version: str
    brief_id: str
    brief_schema_version: str
    result_schema_version: str
    generator: str
    is_illustrative_sample: bool
    levels_checked: list[int]
    findings: list[QCFinding] = field(default_factory=list)
    generator_warnings: list[str] = field(default_factory=list)   # free text from Grasshopper, by level
    not_checked: list[str] = field(default_factory=list)
    fail_count: int = 0
    warning_count: int = 0
    passed: bool = True                      # no `fail` finding
    requires_architect_review: bool = False  # any finding, any generator warning, or the brief itself
    review_reasons: list[str] = field(default_factory=list)


def _severity_for(status: str) -> Severity:
    return "warning" if status == "estimated" else "fail"


class _Checker:
    def __init__(self, brief: DesignBrief):
        self.brief = brief
        self.findings: list[QCFinding] = []
        self.not_checked: list[str] = []
        self._skipped_rules: set[str] = set()

    def rule(self, family: str, name: str) -> RuleValue | None:
        """The rule, or None (and a not_checked note) when it has no value yet."""
        r = self.brief.rules[family][name]
        if r.value is None:
            path = f"{family}.{name}"
            if path not in self._skipped_rules:
                self._skipped_rules.add(path)
                self.not_checked.append(f"Rule {path} has no value yet (requires_review) -- not checked.")
            return None
        return r

    def add(self, severity: Severity, check: str, level: int, subject: str, message: str,
            measured=None, required=None, family: str | None = None, name: str | None = None) -> None:
        r = self.brief.rules[family][name] if family else None
        self.findings.append(QCFinding(
            severity=severity, check=check, level=level, subject=subject, message=message,
            measured=measured, required=required,
            rule=f"{family}.{name}" if family else None,
            rule_status=r.status if r else None,
            rule_source=r.source if r else None,
        ))

    def add_by_rule(self, family: str, name: str, check: str, level: int, subject: str,
                    message: str, measured=None) -> None:
        r = self.brief.rules[family][name]
        self.add(_severity_for(r.status), check, level, subject, message,
                 measured=measured, required=r.value, family=family, name=name)

    # --- checks, one level at a time -----------------------------------------

    def check_level(self, lvl: ResultLevel) -> None:
        self._program(lvl)
        self._envelope(lvl)
        self._core(lvl)
        self._circulation(lvl)
        self._units(lvl)
        self._overlaps(lvl)
        self._area_budget(lvl)

    def _program(self, lvl: ResultLevel) -> None:
        brief_level = next(l for l in self.brief.levels if l.level == lvl.level)
        required = {u.typology_id: u.count for u in brief_level.units}
        drawn: dict[str, int] = {}
        for u in lvl.units:
            drawn[u.typology_id] = drawn.get(u.typology_id, 0) + 1

        known = {m.typology_id for m in self.brief.unit_modules}
        for tid in sorted(set(drawn) - known):
            self.add("fail", "program.unknown_typology", lvl.level, "level",
                     f"{drawn[tid]} unit(s) of typology '{tid}', which the brief does not define "
                     f"(brief typologies: {sorted(known)}).",
                     measured=tid, required=sorted(known))
        if drawn != required:
            self.add("fail", "program.unit_count", lvl.level, "level",
                     f"Units drawn {dict(sorted(drawn.items()))} do not match the program's "
                     f"{dict(sorted(required.items()))} for this level.",
                     measured=dict(sorted(drawn.items())), required=dict(sorted(required.items())))
        for up in lvl.unplaced_units:
            self.add("fail", "program.unplaced_units", lvl.level, "level",
                     f"{up.count} x {up.typology_id} reported as not placed: {up.reason}",
                     measured=up.count, required=0)

    def _envelope(self, lvl: ResultLevel) -> None:
        site, fp = self.brief.site, lvl.footprint
        if fp.width_m > site.buildable_street_frontage_m + LENGTH_TOLERANCE_M:
            self.add("fail", "envelope.frontage", lvl.level, "level",
                     f"Floor plate is {fp.width_m:g} m along the street; the buildable frontage "
                     f"is {site.buildable_street_frontage_m:g} m.",
                     measured=fp.width_m, required=site.buildable_street_frontage_m)
        if fp.depth_m > site.buildable_front_to_back_m + LENGTH_TOLERANCE_M:
            self.add("fail", "envelope.depth", lvl.level, "level",
                     f"Floor plate is {fp.depth_m:g} m front to back; the buildable depth is "
                     f"{site.buildable_front_to_back_m:g} m.",
                     measured=fp.depth_m, required=site.buildable_front_to_back_m)
        if fp.area_m2 > site.footprint_area_m2 + AREA_TOLERANCE_M2:
            self.add("fail", "envelope.area", lvl.level, "level",
                     f"Floor plate is {fp.area_m2:g} m²; the allowed footprint is "
                     f"{site.footprint_area_m2:g} m² ({site.footprint_source}-governed).",
                     measured=fp.area_m2, required=site.footprint_area_m2)

    def _core(self, lvl: ResultLevel) -> None:
        core = lvl.core
        stairs = self.rule("core", "stair_count")
        if stairs is not None and core.stair_count != stairs.value:
            if core.stair_count < stairs.value:
                self.add_by_rule("core", "stair_count", "core.stair_count", lvl.level, "core",
                                 f"{core.stair_count} stair(s) drawn; {stairs.value} required.",
                                 measured=core.stair_count)
            else:
                self.add("warning", "core.stair_count", lvl.level, "core",
                         f"{core.stair_count} stairs drawn; the brief prescribes {stairs.value} "
                         f"(more than required -- a deviation from the brief, not a rule breach).",
                         measured=core.stair_count, required=stairs.value,
                         family="core", name="stair_count")
        lift = self.rule("core", "elevator_required")
        if lift is not None and core.elevator_present != lift.value:
            if lift.value:
                self.add_by_rule("core", "elevator_required", "core.elevator", lvl.level, "core",
                                 "No elevator drawn; the brief requires one.",
                                 measured=core.elevator_present)
            else:
                self.add("warning", "core.elevator", lvl.level, "core",
                         "An elevator is drawn; the brief does not require one for this height "
                         "(a deviation from the brief, not a rule breach).",
                         measured=True, required=False, family="core", name="elevator_required")
        if not core.components_fit_inside_core:
            self.add("fail", "core.components_fit", lvl.level, "core",
                     "Stairs/elevator/shafts are reported as NOT fitting inside the core outline.",
                     measured=False, required=True)
        cw, cd = self.rule("core", "core_width_m"), self.rule("core", "core_depth_m")
        if cw is not None and cd is not None:
            drawn = sorted((core.width_m, core.depth_m))
            needed = sorted((cw.value, cd.value))
            if drawn[0] < needed[0] - LENGTH_TOLERANCE_M or drawn[1] < needed[1] - LENGTH_TOLERANCE_M:
                # the two core rules share a status; the stricter of the two decides
                sev = "fail" if "fail" in (_severity_for(cw.status), _severity_for(cd.status)) else "warning"
                self.add(sev, "core.size", lvl.level, "core",
                         f"Core drawn {core.width_m:g} x {core.depth_m:g} m is smaller than the "
                         f"brief's {cw.value:g} x {cd.value:g} m (either orientation).",
                         measured=[core.width_m, core.depth_m], required=[cw.value, cd.value],
                         family="core", name="core_width_m")

    def _circulation(self, lvl: ResultLevel) -> None:
        circ = lvl.circulation
        typ = self.rule("circulation", "corridor_typology")
        if typ is not None and circ.corridor_typology != typ.value:
            allowed = RULE_SPECS["circulation"]["corridor_typology"][1]
            if circ.corridor_typology in allowed:
                # another permitted typology: a deviation from the brief that breaks no rule
                self.add("warning", "circulation.typology", lvl.level, "circulation",
                         f"Corridor typology '{circ.corridor_typology}' used; the brief prefers "
                         f"'{typ.value}' (a permitted alternative -- a deviation, not a rule "
                         f"breach).", measured=circ.corridor_typology, required=typ.value,
                         family="circulation", name="corridor_typology")
            else:
                self.add_by_rule("circulation", "corridor_typology", "circulation.typology",
                                 lvl.level, "circulation",
                                 f"Corridor typology '{circ.corridor_typology}' used; the brief "
                                 f"prescribes '{typ.value}'.", measured=circ.corridor_typology)
        width = self.rule("circulation", "corridor_min_clear_width_m")
        if width is not None and circ.min_clear_width_m < width.value - LENGTH_TOLERANCE_M:
            self.add_by_rule("circulation", "corridor_min_clear_width_m", "circulation.min_width",
                             lvl.level, "circulation",
                             f"Narrowest clear circulation width is {circ.min_clear_width_m:g} m; "
                             f"the minimum is {width.value:g} m.", measured=circ.min_clear_width_m)

    def _units(self, lvl: ResultLevel) -> None:
        modules = {m.typology_id: m for m in self.brief.unit_modules}
        travel = self.rule("circulation", "max_travel_distance_m")
        dmin = self.rule("unit_placement", "unit_min_depth_m")
        dmax = self.rule("unit_placement", "unit_max_depth_m")
        needs_opening = self.rule("daylight_openings", "rooms_requiring_facade_opening")
        ratio = self.rule("daylight_openings", "min_window_to_floor_area_ratio")
        kit_win = self.rule("daylight_openings", "kitchen_min_window_area_m2")
        wet_vent = self.rule("daylight_openings", "wet_rooms_require_ventilation")
        shaft_w = self.rule("daylight_openings", "ventilation_shaft_min_width_m")
        shaft_d = self.rule("daylight_openings", "ventilation_shaft_min_depth_m")
        depth_ratio = self.rule("room_rules", "habitable_room_max_depth_ratio")
        sill = self.rule("daylight_openings", "window_sill_height_m")
        win_h = self.rule("daylight_openings", "window_height_m")
        lit = set(needs_opening.value) if needs_opening is not None else set()
        if "kitchen" in lit:
            lit.add("kitchen_open")           # a studio's open kitchen zone is its kitchen
        without_rooms = 0
        vent_unknown = 0

        for u in lvl.units:
            if not u.connected_to_circulation:
                self.add("fail", "unit.connected", lvl.level, u.unit_id,
                         "Unit is not connected to the common circulation.",
                         measured=False, required=True)
            if u.has_entrance_door is False:
                self.add("fail", "unit.entrance_door", lvl.level, u.unit_id,
                         "Unit has no entrance door from the common circulation.",
                         measured=False, required=True)
            for i, (sw, sd) in enumerate(u.ventilation_shafts):
                for rule, name, measured in ((shaft_w, "ventilation_shaft_min_width_m", sw),
                                             (shaft_d, "ventilation_shaft_min_depth_m", sd)):
                    if rule is not None and measured < rule.value - LENGTH_TOLERANCE_M:
                        self.add_by_rule("daylight_openings", name, "unit.shaft_size", lvl.level,
                                         f"{u.unit_id}/shaft#{i + 1}",
                                         f"Ventilation shaft is {sw:g} x {sd:g} m; the minimum "
                                         f"section is {shaft_w.value:g} x {shaft_d.value:g} m.",
                                         measured=measured)
            if travel is not None and u.travel_distance_to_stair_m > travel.value + LENGTH_TOLERANCE_M:
                self.add_by_rule("circulation", "max_travel_distance_m", "unit.travel_distance",
                                 lvl.level, u.unit_id,
                                 f"Travel distance to the nearest stair is "
                                 f"{u.travel_distance_to_stair_m:g} m; the maximum is {travel.value:g} m.",
                                 measured=u.travel_distance_to_stair_m)
            if dmax is not None and u.depth_from_facade_m > dmax.value + LENGTH_TOLERANCE_M:
                self.add_by_rule("unit_placement", "unit_max_depth_m", "unit.depth_max", lvl.level,
                                 u.unit_id,
                                 f"Unit depth from the facade is {u.depth_from_facade_m:g} m; the "
                                 f"maximum is {dmax.value:g} m.", measured=u.depth_from_facade_m)
            if dmin is not None and u.depth_from_facade_m < dmin.value - LENGTH_TOLERANCE_M:
                self.add_by_rule("unit_placement", "unit_min_depth_m", "unit.depth_min", lvl.level,
                                 u.unit_id,
                                 f"Unit depth from the facade is {u.depth_from_facade_m:g} m; the "
                                 f"minimum is {dmin.value:g} m.", measured=u.depth_from_facade_m)

            module = modules.get(u.typology_id)
            if module is not None:
                rng = module.net_area_range_m2
                if not (rng.min - AREA_TOLERANCE_M2 <= u.net_area_m2 <= rng.max + AREA_TOLERANCE_M2):
                    # the size range comes from the unit-mix table; its readiness decides
                    sev = "warning" if module.readiness == "estimated" else "fail"
                    self.add(sev, "unit.area_range", lvl.level, u.unit_id,
                             f"{u.typology_id} drawn at {u.net_area_m2:g} m²; its size range is "
                             f"{rng.min:g}-{rng.max:g} m² (unit-mix data: {module.readiness}).",
                             measured=u.net_area_m2, required=[rng.min, rng.max])

            if not u.rooms and module is not None and module.room_program is not None:
                self.findings.append(QCFinding(
                    severity=_severity_for(module.room_program.status), check="unit.required_rooms",
                    level=lvl.level, subject=u.unit_id,
                    message=f"{u.typology_id} has no rooms drawn; its room list requires "
                            f"{sum(r.count for r in module.room_program.rooms)} rooms.",
                    measured={}, required={r.room_type: r.count for r in module.room_program.rooms},
                    rule=f"unit_room_programs.{u.typology_id}",
                    rule_status=module.room_program.status, rule_source=module.room_program.source,
                ))
            if not u.rooms:
                without_rooms += 1
            elif module is None or module.room_program is None:
                self.not_checked.append(
                    f"Level {lvl.level} {u.unit_id}: no room list for '{u.typology_id}' in the "
                    f"brief -- required rooms not checked."
                )
            else:
                # the unit must contain the rooms its type's room list requires
                program = module.room_program
                drawn_types: dict[str, int] = {}
                for room in u.rooms:
                    drawn_types[room.room_type] = drawn_types.get(room.room_type, 0) + 1
                missing = []
                for req in program.rooms:
                    have = sum(drawn_types.get(t, 0) for t in _drawn_room_type(req.room_type, req.enclosed))
                    if have < req.count:
                        form = {True: " (separate)", False: " (open)"}.get(req.enclosed, "")
                        missing.append(f"{req.count} x {req.room_type}{form}, {have} drawn")
                if missing:
                    self.findings.append(QCFinding(
                        severity=_severity_for(program.status), check="unit.required_rooms",
                        level=lvl.level, subject=u.unit_id,
                        message=f"{u.typology_id} is missing rooms its room list requires: "
                                f"{'; '.join(missing)}.",
                        measured=drawn_types,
                        required={r.room_type: r.count for r in program.rooms},
                        rule=f"unit_room_programs.{u.typology_id}",
                        rule_status=program.status, rule_source=program.source,
                    ))
            counters: dict[str, int] = {}
            for room in u.rooms:
                counters[room.room_type] = counters.get(room.room_type, 0) + 1
                subject = f"{u.unit_id}/{room.room_type}#{counters[room.room_type]}"
                for rule_name, attr, check in _ROOM_MINIMUMS.get(room.room_type, []):
                    r = self.rule("room_rules", rule_name)
                    tol = AREA_TOLERANCE_M2 if attr == "area_m2" else LENGTH_TOLERANCE_M
                    measured = getattr(room, attr)
                    if r is not None and measured < r.value - tol:
                        unit = "m²" if attr == "area_m2" else "m"
                        what = "area" if attr == "area_m2" else "narrowest width"
                        self.add_by_rule("room_rules", rule_name, check, lvl.level, subject,
                                         f"{room.room_type} {what} is {measured:g} {unit}; the "
                                         f"minimum is {r.value:g} {unit}.", measured=measured)
                if room.room_type in ("kitchen", "kitchen_open") and room.has_facade_opening \
                        and kit_win is not None \
                        and room.window_area_m2 + AREA_TOLERANCE_M2 < kit_win.value:
                    self.add_by_rule("daylight_openings", "kitchen_min_window_area_m2",
                                     "room.kitchen_window", lvl.level, subject,
                                     f"kitchen window is {room.window_area_m2:g} m²; the minimum is "
                                     f"{kit_win.value:g} m².", measured=room.window_area_m2)
                if room.room_type in _WET and wet_vent is not None and wet_vent.value:
                    if room.opens_onto is None:
                        vent_unknown += 1
                    elif room.opens_onto == "none":
                        self.add_by_rule("daylight_openings", "wet_rooms_require_ventilation",
                                         "room.ventilation", lvl.level, subject,
                                         f"{room.room_type} has no window and no ventilation shaft.",
                                         measured="none")
                    elif room.opens_onto == "shaft" and not u.ventilation_shafts:
                        self.add_by_rule("daylight_openings", "wet_rooms_require_ventilation",
                                         "room.ventilation", lvl.level, subject,
                                         f"{room.room_type} is reported as ventilated by a shaft, "
                                         f"but the unit reports no shaft.", measured="shaft")
                if room.room_type in _HABITABLE and room.depth_from_window_m is not None \
                        and None not in (depth_ratio, sill, win_h):
                    limit = depth_ratio.value * (sill.value + win_h.value)
                    if room.depth_from_window_m > limit + LENGTH_TOLERANCE_M:
                        self.add_by_rule("room_rules", "habitable_room_max_depth_ratio",
                                         "room.depth_to_window", lvl.level, subject,
                                         f"{room.room_type} is {room.depth_from_window_m:g} m deep "
                                         f"from its window wall; the maximum is {limit:g} m "
                                         f"({depth_ratio.value:g} x the {sill.value + win_h.value:g} m "
                                         f"height to the top of the window).",
                                         measured=room.depth_from_window_m)
                if room.room_type in lit:
                    if not room.has_facade_opening:
                        self.add_by_rule("daylight_openings", "rooms_requiring_facade_opening",
                                         "room.facade_opening", lvl.level, subject,
                                         f"{room.room_type} has no facade opening; one is required.",
                                         measured=False)
                    elif ratio is not None and \
                            room.window_area_m2 + AREA_TOLERANCE_M2 < ratio.value * room.area_m2:
                        actual = room.window_area_m2 / room.area_m2 if room.area_m2 else 0.0
                        self.add_by_rule("daylight_openings", "min_window_to_floor_area_ratio",
                                         "room.window_ratio", lvl.level, subject,
                                         f"{room.room_type} window area {room.window_area_m2:g} m² "
                                         f"on {room.area_m2:g} m² floor = {actual:.3f}; the minimum "
                                         f"ratio is {ratio.value:g}.", measured=round(actual, 4))
        if vent_unknown:
            self.not_checked.append(
                f"Level {lvl.level}: {vent_unknown} bathroom(s)/WC(s) do not report how they are "
                f"ventilated (opens_onto) -- ventilation not checked for them."
            )
        if without_rooms:
            self.not_checked.append(
                f"Level {lvl.level}: {without_rooms} unit(s) reported no rooms -- room and "
                f"daylight checks not run for them."
            )

    def _overlaps(self, lvl: ResultLevel) -> None:
        for o in lvl.overlaps:
            if o.area_m2 > AREA_TOLERANCE_M2:
                self.add("fail", "overlap", lvl.level, f"{o.a} & {o.b}",
                         f"{o.a} and {o.b} overlap by {o.area_m2:g} m².",
                         measured=o.area_m2, required=0)

    def _area_budget(self, lvl: ResultLevel) -> None:
        units_area = sum(u.net_area_m2 for u in lvl.units)
        core_area = lvl.core.width_m * lvl.core.depth_m
        if units_area + core_area > lvl.footprint.area_m2 + AREA_TOLERANCE_M2:
            self.add("fail", "area_budget", lvl.level, "level",
                     f"Units ({units_area:g} m²) + core ({core_area:g} m²) = "
                     f"{units_area + core_area:g} m² exceed the drawn floor plate "
                     f"({lvl.footprint.area_m2:g} m²), before walls and circulation.",
                     measured=round(units_area + core_area, 2), required=lvl.footprint.area_m2)


def run_floorplan_qc(result: GeometryResult, brief: DesignBrief) -> QCReport:
    """QC Layer 2. `result` must already be loaded against `brief`
    (load_geometry_result / parse_geometry_result), which guarantees it is
    well-formed and belongs to this brief."""
    if result.brief_id != brief.brief_id:
        raise ValueError(
            f"result is for brief '{result.brief_id}', not '{brief.brief_id}' -- load it with "
            f"load_geometry_result(path, brief) first"
        )
    checker = _Checker(brief)
    for lvl in result.levels:
        checker.check_level(lvl)

    checked = [lvl.level for lvl in result.levels]
    missing = [l.level for l in brief.levels if l.level not in checked]
    not_checked = list(checker.not_checked)
    if missing:
        not_checked.append(f"Brief level(s) {missing} are not in this result -- not checked.")
    not_checked += [
        "Doors inside units, whether every room can be reached and where WC doors open: not in "
        "the return contract (enforced by the generator and its tests, not by these checks).",
        "Wet-area adjacency and stacking floor to floor: not in the return contract.",
        "Measurements are taken as reported by the generator; outlines are not re-measured.",
    ]

    generator_warnings = [f"Level {lvl.level}: {w}" for lvl in result.levels for w in lvl.warnings]
    fails = sum(1 for f in checker.findings if f.severity == "fail")
    warnings = len(checker.findings) - fails

    reasons: list[str] = []
    if result.is_illustrative_sample:
        reasons.append("Result is an ILLUSTRATIVE SAMPLE, not generator output -- this report "
                       "only demonstrates the format and is not evidence about a design.")
    if fails:
        reasons.append(f"{fails} check(s) FAILED -- the plan does not match the program/rules.")
    if warnings:
        reasons.append(f"{warnings} warning(s) against estimated rules or brief deviations.")
    if generator_warnings:
        reasons.append(f"The generator reported {len(generator_warnings)} warning(s).")
    if brief.review.requires_architect_review:
        reasons.append("The Design Brief itself is flagged for architect review.")

    return QCReport(
        schema_version=FLOORPLAN_QC_SCHEMA_VERSION,
        brief_id=brief.brief_id,
        brief_schema_version=brief.schema_version,
        result_schema_version=result.schema_version,
        generator=f"{result.generator.name} (version {result.generator.version})",
        is_illustrative_sample=result.is_illustrative_sample,
        levels_checked=checked,
        findings=checker.findings,
        generator_warnings=generator_warnings,
        not_checked=not_checked,
        fail_count=fails,
        warning_count=warnings,
        passed=fails == 0,
        requires_architect_review=bool(reasons),
        review_reasons=reasons,
    )


def qc_report_to_dict(report: QCReport) -> dict:
    return asdict(report)
