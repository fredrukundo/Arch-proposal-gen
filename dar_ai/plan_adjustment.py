"""
Dar.AI — Architectural Proposal Agent
Plan-adjusted design run (user decision 2026-11-23): when the drawn floor
plan proves that ONE MORE flat of the mix fits in a leftover area
(dar_ai/extra_unit_options.py), that flat is ADDED to the building's
numbers -- the Development Program, the Design Brief, the LEVELS DETAILS
table, the Geometry Result and the checks.

  run_design(program, rules) -> DesignRun

is the one entry point every command uses, so the report, the plan, the 3D
model and the sheet always agree.

How the numbers change, and how it stays traceable:
  * the unit calculation (Phase B) is NOT changed. Its result is kept in
    DesignRun.calculated_program; the adjusted program adds the plan's flats
    to every level that shares the generated plan, and its provenance says
    "plan-adjusted: +N <type> added by the floor plan; the unit calculation
    alone gives M";
  * the adjusted brief keeps the calculated brief's rules. In particular the
    corridor typology is NOT re-resolved: circulation.max_units_per_landing
    chooses the LAYOUT from the calculated program; a flat the plan adds on a
    landing is accepted when it meets every brief rule (travel distance
    included), even if the landing then serves more units;
  * parking is re-sized for the new unit count with the calculation's own
    rule (massing._compute_underground_level, the city's parking ratio);
  * the generated floor is NOT regenerated from the adjusted brief (that
    could pick a different layout): the option's flat is promoted into the
    same plan, the leftover area it occupied is reduced to what remains.

Only flats whose fit was checked against every rule are added (see
extra_unit_options.py). All of this is labelled estimated and for the
architect to confirm.
"""

import dataclasses
from dataclasses import dataclass, field

from .design_brief import build_design_brief, validate_design_brief
from .design_brief_schemas import ArchRuleLibrary, BriefUnitRequirement, DesignBrief
from .development_program import DevelopmentProgram
from .floorplan_generator import (
    FloorLayout,
    Rect,
    _common_doors,
    _level_to_dict,
    generate_geometry_result,
)
from .massing_schemas import UnitAllocation


@dataclass(frozen=True)
class DesignRun:
    calculated_program: DevelopmentProgram
    program: DevelopmentProgram          # = calculated_program + the plan's added flats
    brief: DesignBrief
    layouts: list[FloorLayout]
    result: dict                          # Geometry Result for `brief`
    added: list[tuple[str, str, int, float]] = field(default_factory=list)
    # (typology_id, label, flats added in the building, area of each)

    @property
    def added_units(self) -> int:
        return sum(n for _, _, n, _ in self.added)


def _signature(level) -> tuple:
    units = getattr(level, "units", [])
    return tuple(sorted((u.typology_id if hasattr(u, "typology_id") else u.typology, u.count)
                        for u in units))


def _add_to_units(units, typology: str, area: float, cls):
    """One more unit of `typology` in a level's unit list (average area updated)."""
    out, done = [], False
    for u in units:
        tid = u.typology_id if hasattr(u, "typology_id") else u.typology
        if tid == typology and not done:
            done = True
            if cls is UnitAllocation:
                avg = round((u.avg_area_m2 * u.count + area) / (u.count + 1), 2)
                out.append(UnitAllocation(typology=tid, count=u.count + 1, avg_area_m2=avg))
            else:
                avg = round((u.target_net_area_m2 * u.count + area) / (u.count + 1), 2)
                out.append(dataclasses.replace(u, count=u.count + 1, target_net_area_m2=avg))
        else:
            out.append(u)
    if not done:
        raise ValueError(f"typology {typology} is not in this level's mix")
    return out


def _residual(host: Rect, flat: Rect, ts: float) -> list[Rect]:
    """The parts of `host` left over once `flat` (plus a wall around it) is taken."""
    cut = Rect(flat.x0 - ts, flat.y0 - ts, flat.x1 + ts, flat.y1 + ts)
    pieces = [
        Rect(host.x0, host.y0, min(host.x1, cut.x0), host.y1),
        Rect(max(host.x0, cut.x1), host.y0, host.x1, host.y1),
        Rect(max(host.x0, cut.x0), host.y0, min(host.x1, cut.x1), min(host.y1, cut.y0)),
        Rect(max(host.x0, cut.x0), max(host.y0, cut.y1), min(host.x1, cut.x1), host.y1),
    ]
    return [p for p in pieces if p.width > 0.3 and p.depth > 0.3]


def _promote(brief: DesignBrief, layout: FloorLayout) -> FloorLayout:
    """The layout with its option flats turned into real units."""
    if not layout.options:
        return layout
    from .floorplan_generator import _leftover_uses   # same module family
    ts = brief.rules["walls"]["unit_separating_wall_thickness_m"].value or 0.2
    units, rooms = list(layout.units), dict(layout.rooms)
    hosts = {o.host_index for o in layout.options}
    unassigned = [a for i, a in enumerate(layout.unassigned) if i not in hosts]
    notes = []
    for o in layout.options:
        new_id = f"L{layout.level}-U{len(units) + 1:02d}"
        unit = dataclasses.replace(o.unit, unit_id=new_id)
        units.append(unit)
        rooms[new_id] = dataclasses.replace(o.rooms, unit_id=new_id)
        unassigned += _residual(layout.unassigned[o.host_index], unit.rect, ts)
        notes.append(f"{new_id} ({o.label}, {o.area_m2:.2f} m²) is ADDED BY THE PLAN in the floor "
                     f"area the unit calculation left over; it is included in the unit counts.")
    plate = layout.plate
    sched = dict(layout.area_schedule)
    sched["units_net_m2"] = round(sum(u.rect.area for u in units), 2)
    sched["unassigned_common_area_m2"] = round(sum(a.area for a in unassigned), 2)
    sched["walls_m2"] = round(plate.area - sum(v for k, v in sched.items()
                                               if k not in ("floor_plate_m2", "walls_m2")), 2)
    warnings = [w for w in layout.warnings
                if not w.startswith("Option, not in the unit program")
                and "unassigned area" not in w and not w.startswith("Unassigned common area")]
    warnings.insert(0, f"Unassigned common area: {sched['unassigned_common_area_m2']:.2f} m² of "
                       f"the {plate.area:.2f} m² floor belongs to no unit, core or circulation.")
    promoted = dataclasses.replace(layout, units=units, rooms=rooms, unassigned=unassigned,
                                   area_schedule=sched, options=[], common_doors=[],
                                   leftover_uses=[], warnings=warnings + notes)
    doors, door_warnings = _common_doors(brief, promoted)
    uses = _leftover_uses(promoted, doors)
    return dataclasses.replace(promoted, common_doors=doors, leftover_uses=uses,
                               warnings=list(promoted.warnings) + door_warnings)


def _parking_gross_m2(program: DevelopmentProgram, total_units: int) -> float | None:
    """The underground parking area the unit calculation (dar_ai/massing.py)
    would give for `total_units`, from the same city table it used."""
    from pathlib import Path
    from .massing import _compute_underground_level
    from .unit_mix_loader import load_unit_mix_convention
    source = Path(__file__).resolve().parent.parent / program.provenance.unit_mix_source
    try:
        unit_mix = load_unit_mix_convention(source.parent, source.stem)
    except Exception:  # noqa: BLE001 -- no table, no re-sizing (the note says nothing changed)
        return None
    level = _compute_underground_level(unit_mix.parking_convention, total_units)
    return None if level is None else level.gfa_m2


def run_design(program: DevelopmentProgram, rules: ArchRuleLibrary,
               generated_at: str | None = None) -> DesignRun:
    """Brief, floor plan, plan-adjusted numbers, Geometry Result -- consistently."""
    brief = build_design_brief(program, rules)
    result, layouts = generate_geometry_result(brief, generated_at=generated_at)
    layout = layouts[0]
    if not layout.placed or not layout.options:
        return DesignRun(program, program, brief, layouts, result)

    generated = next(l for l in brief.levels if l.level == layout.level)
    same = [l.level for l in brief.levels if l.units and _signature(l) == _signature(generated)]
    added = []
    p_levels, b_levels = list(program.levels), list(brief.levels)
    for o in layout.options:
        for i, lvl in enumerate(p_levels):
            if lvl.level in same:
                p_levels[i] = dataclasses.replace(
                    lvl, units=_add_to_units(lvl.units, o.typology_id, o.area_m2, UnitAllocation),
                    allocated_unit_area_m2=round((lvl.allocated_unit_area_m2 or 0) + o.area_m2, 2),
                )
        for i, lvl in enumerate(b_levels):
            if lvl.level in same:
                b_levels[i] = dataclasses.replace(
                    lvl, units=_add_to_units(lvl.units, o.typology_id, o.area_m2,
                                             BriefUnitRequirement))
        added.append((o.typology_id, o.label, len(same), round(o.area_m2, 2)))

    n_added = sum(n for _, _, n, _ in added)
    # parking follows the unit count (the calculation's own formula, not a new rule)
    parking_note = ""
    new_parking = _parking_gross_m2(program, program.total_units + n_added)
    for i, lvl in enumerate(p_levels):
        if lvl.level_role == "underground" and new_parking is not None                 and abs(new_parking - lvl.gross_floor_area_m2) > 0.005:
            parking_note = (f" Parking re-sized with the calculation's own rule for "
                            f"{program.total_units + n_added} units: {lvl.gross_floor_area_m2:.2f} -> "
                            f"{new_parking:.2f} m².")
            p_levels[i] = dataclasses.replace(lvl, gross_floor_area_m2=new_parking)
    for i, lvl in enumerate(b_levels):
        if lvl.level_role == "underground" and new_parking is not None:
            b_levels[i] = dataclasses.replace(lvl, gross_floor_area_m2=new_parking)
    by_type = dict(program.units_by_typology)
    for tid, _, n, _ in added:
        by_type[tid] = by_type.get(tid, 0) + n
    what = ", ".join(f"+{n} {label} ({area:.2f} m² each)" for _, label, n, area in added)
    note = (f"Plan-adjusted: {what} added by the floor plan in floor area the unit calculation "
            f"left over; the unit calculation alone gives {program.total_units} units, the "
            f"plan {program.total_units + n_added}.{parking_note} Estimated; for the architect "
            f"to confirm.")
    adj_program = dataclasses.replace(
        program, levels=p_levels, total_units=program.total_units + n_added,
        units_by_typology=by_type,
        provenance=dataclasses.replace(program.provenance,
                                       warnings=list(program.provenance.warnings) + [note]),
    )
    adj_brief = dataclasses.replace(
        brief, levels=b_levels, total_units=adj_program.total_units,
        provenance=dataclasses.replace(brief.provenance,
                                       program_warnings=list(brief.provenance.program_warnings) + [note]),
        review=dataclasses.replace(brief.review, requires_architect_review=True,
                                   reasons=list(brief.review.reasons) + [note]),
    )
    errors = validate_design_brief(adj_brief, adj_program)
    if errors:                     # never ship numbers that do not reconcile
        raise ValueError("plan-adjusted brief does not reconcile: " + "; ".join(errors))

    promoted = [_promote(adj_brief, l) for l in layouts]
    adj_result = dict(result, brief_schema_version=adj_brief.schema_version,
                      levels=[_level_to_dict(adj_brief, l) for l in promoted])
    return DesignRun(program, adj_program, adj_brief, promoted, adj_result, added)
