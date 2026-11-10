"""
Dar.AI — Architectural Proposal Agent
Development Program: the stable, machine-readable output of the Development
Engine (Phase A envelope + Phase B unit program). Per
MVP/Architectural_Proposal_MVP_Updated.md §3 step 5 and §7, this is "the
source of truth for what is to be designed" -- the Design Brief (Phase C1),
Grasshopper, QC and the web application all read THIS, never the Phase A/B
internals and never output/<plot_id>.json (that file is a human-readable
report, not a contract).

PACKAGING ONLY -- NOTHING IS RECOMPUTED HERE. Every number is copied from a
BuildableEnvelope (compute_buildable_envelope) or a MassingProgram
(compute_massing_program). The only thing this module adds is explicit
labeling, because MassingProgram's per-level fields are easy to misread:

    LevelProgram.gfa_m2 (above-ground levels) is NOT the level's gross floor
    area -- massing.py sets it to the ALLOCATED unit area (sum of count x
    typical net area). The gross area Phase B actually used for every
    above-ground level is envelope.footprint_area_m2 (see
    compute_massing_program: `gross_gfa_m2 = envelope.footprint_area_m2`).
    So, for above-ground levels:
        gross_floor_area_m2    <- envelope.footprint_area_m2
        allocated_unit_area_m2 <- LevelProgram.gfa_m2
        net_sellable_area_m2   <- LevelProgram.net_sellable_area_m2
        unallocated_net_area_m2<- LevelProgram.unallocated_area_m2
    For the underground/parking level, LevelProgram.gfa_m2 IS a gross area
    (parking spaces x area per space / underground efficiency), so it maps to
    gross_floor_area_m2 and the unit-area fields stay None.

Provenance: Phase A validation status comes from two explicit registries
below (benchmark plots and known open discrepancies) rather than being
inferred, so a warning like Discrepancy #2 can never silently disappear
from the program a designer or reviewer sees.
"""

from dataclasses import asdict, dataclass, field
from typing import Literal

from .massing_schemas import (
    LevelRole,
    MassingProgram,
    NetAreaRange,
    UnitAllocation,
    UnitMixConvention,
)
from .schemas import BuildableEnvelope, DataReadiness, RectangularParcel, ZoningConfig

# 1.1 (2026-11-10): ProgramLevel.commercial_gross_area_m2 (fully commercial ground floors).
DEVELOPMENT_PROGRAM_SCHEMA_VERSION = "1.1"

# Plots whose Phase A result is verified against real ground truth -- see
# tests/test_envelope.py (CASA-MAA-001/002/003, all R+N matches).
PHASE_A_BENCHMARK_PLOTS = frozenset({"CASA-MAA-001", "CASA-MAA-002", "CASA-MAA-003"})

# Open, unresolved Phase A discrepancies, keyed by (city casefolded,
# neighbourhood exactly as in the zoning CSV). These are surfaced as
# warnings, never "fixed" here -- see envelope.py's module docstring.
KNOWN_OPEN_DISCREPANCIES: dict[tuple[str, str], str] = {
    ("salé", "Tabriquet"): (
        "Phase A Known Discrepancy #2 (OPEN): the real Dar Sala project in this "
        "zone reached ~R+6, above this model's baseline-zoning prediction. The "
        "zone's 'Densifying TOD near Salé-Ville stn' label suggests a possible "
        "TOD density/height bonus, but no mechanism is confirmed. Do not present "
        "this envelope as a confirmed legal result."
    ),
}

PhaseAValidation = Literal["validated_benchmark", "not_benchmarked", "known_open_discrepancy"]


@dataclass(frozen=True)
class PlotInfo:
    plot_id: str
    city: str
    neighbourhood: str
    zone_code: str
    area_m2: float
    width_m: float
    depth_m: float
    lat: float | None = None
    lng: float | None = None
    geometry_source: str = "user_provided"


@dataclass(frozen=True)
class ZoningUsed:
    zone_category: str
    cos_calc: float
    ces_calc: float
    max_height_m: float
    zone_max_levels: int | None
    front_setback_m: float
    rear_setback_m: float
    side_setback_m: float
    data_readiness: DataReadiness


@dataclass(frozen=True)
class BuildingProgram:
    above_ground_levels: int          # = envelope.max_levels
    floor_to_floor_m: float           # = envelope.effective_floor_to_floor_m
    realized_height_m: float          # = envelope.realized_height_m
    has_underground: bool
    typical_levels: list[int]         # levels whose role is typical_floor (identical repeats)
    top_floor_condition: str          # = MassingProgram.penthouse_strategy


@dataclass(frozen=True)
class ProgramLevel:
    level: int
    level_role: LevelRole
    use: str
    gross_floor_area_m2: float
    net_sellable_area_m2: float | None
    allocated_unit_area_m2: float | None
    unallocated_net_area_m2: float | None
    units: list[UnitAllocation] = field(default_factory=list)
    # Fully commercial ground floor only: the whole floor area, GROSS (it
    # includes the stair core and the entrance serving the flats above).
    commercial_gross_area_m2: float | None = None


@dataclass(frozen=True)
class ProgramTypology:
    typology_id: str
    label: str
    net_area_m2: NetAreaRange
    efficiency_ratio: float
    readiness: DataReadiness
    source: str


@dataclass(frozen=True)
class ProgramProvenance:
    zoning_source: str
    unit_mix_source: str
    project_intention: str
    typology_mix_source: str
    unit_mix_readiness: DataReadiness
    envelope_confidence: str
    phase_a_validation: PhaseAValidation
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DevelopmentProgram:
    schema_version: str
    plot: PlotInfo
    zoning: ZoningUsed
    envelope: BuildableEnvelope
    building: BuildingProgram
    levels: list[ProgramLevel]
    typologies: list[ProgramTypology]
    total_units: int
    units_by_typology: dict[str, int]
    provenance: ProgramProvenance


def _phase_a_validation(plot: PlotInfo, zoning: ZoningConfig) -> tuple[PhaseAValidation, str | None]:
    discrepancy = KNOWN_OPEN_DISCREPANCIES.get((zoning.city.casefold(), plot.neighbourhood))
    if discrepancy is not None:
        return "known_open_discrepancy", discrepancy
    if plot.plot_id in PHASE_A_BENCHMARK_PLOTS:
        return "validated_benchmark", None
    return "not_benchmarked", None


def build_development_program(
    *,
    plot: PlotInfo,
    parcel: RectangularParcel,
    zoning: ZoningConfig,
    zoning_source: str,
    envelope: BuildableEnvelope,
    unit_mix: UnitMixConvention,
    unit_mix_source: str,
    project_intention: str,
    massing: MassingProgram,
) -> DevelopmentProgram:
    levels: list[ProgramLevel] = []
    for lp in massing.levels:
        if lp.level_role == "underground":
            levels.append(ProgramLevel(
                level=lp.level, level_role=lp.level_role, use=lp.use,
                gross_floor_area_m2=lp.gfa_m2, net_sellable_area_m2=None,
                allocated_unit_area_m2=None, unallocated_net_area_m2=None,
            ))
        else:
            levels.append(ProgramLevel(
                level=lp.level, level_role=lp.level_role, use=lp.use,
                gross_floor_area_m2=envelope.footprint_area_m2,
                net_sellable_area_m2=lp.net_sellable_area_m2,
                allocated_unit_area_m2=lp.gfa_m2,
                unallocated_net_area_m2=lp.unallocated_area_m2,
                units=list(lp.units or []),
                commercial_gross_area_m2=lp.commercial_area_m2,
            ))

    units_by_typology: dict[str, int] = {}
    for lvl in levels:
        for u in lvl.units:
            units_by_typology[u.typology] = units_by_typology.get(u.typology, 0) + u.count

    typologies = [
        ProgramTypology(
            typology_id=t.typology_id, label=t.label, net_area_m2=t.net_area_m2,
            efficiency_ratio=t.efficiency_ratio, readiness=t.readiness, source=t.source,
        )
        for t in unit_mix.typologies
        if t.typology_id in units_by_typology
    ]

    validation, discrepancy = _phase_a_validation(plot, zoning)
    warnings: list[str] = []
    if discrepancy is not None:
        warnings.append(discrepancy)
    if validation == "not_benchmarked":
        warnings.append(
            "Phase A result for this plot is computed from digitized zoning data but "
            "not checked against a real benchmark."
        )
    if envelope.confidence != "high":
        warnings.append(f"Phase A envelope confidence is '{envelope.confidence}'.")
    if massing.overall_readiness != "available_structured":
        warnings.append(
            f"Phase B unit-mix inputs are '{massing.overall_readiness}', not fully "
            f"validated market data -- unit counts are indicative."
        )
    warnings.extend(f"Phase B: {lim}" for lim in massing.limitations)

    return DevelopmentProgram(
        schema_version=DEVELOPMENT_PROGRAM_SCHEMA_VERSION,
        plot=plot,
        zoning=ZoningUsed(
            zone_category=zoning.zone_category,
            cos_calc=zoning.cos_calc,
            ces_calc=zoning.ces_calc,
            max_height_m=zoning.max_height_m,
            zone_max_levels=zoning.max_levels,
            front_setback_m=zoning.setbacks.front_m,
            rear_setback_m=zoning.setbacks.rear_m,
            side_setback_m=zoning.setbacks.side_m,
            data_readiness=zoning.data_readiness,
        ),
        envelope=envelope,
        building=BuildingProgram(
            above_ground_levels=envelope.max_levels,
            floor_to_floor_m=envelope.effective_floor_to_floor_m,
            realized_height_m=envelope.realized_height_m,
            has_underground=any(l.level_role == "underground" for l in levels),
            typical_levels=[l.level for l in levels if l.level_role == "typical_floor"],
            top_floor_condition=massing.penthouse_strategy,
        ),
        levels=levels,
        typologies=typologies,
        total_units=massing.total_units,
        units_by_typology=units_by_typology,
        provenance=ProgramProvenance(
            zoning_source=zoning_source,
            unit_mix_source=unit_mix_source,
            project_intention=project_intention,
            typology_mix_source=massing.typology_mix_source,
            unit_mix_readiness=massing.overall_readiness,
            envelope_confidence=envelope.confidence,
            phase_a_validation=validation,
            warnings=warnings,
        ),
    )


def development_program_to_dict(program: DevelopmentProgram) -> dict:
    return asdict(program)
