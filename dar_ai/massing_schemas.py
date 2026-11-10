"""
Dar.AI — Architectural Proposal Agent
Phase B schemas: dataclasses for the unit-mix convention table (input) and
the massing program (output) — Step 3 of the pipeline.

Kept separate from schemas.py on purpose: that file's docstring scopes it
to Phase A (the zoning envelope calculator), and Stage 3 must only ever
READ a BuildableEnvelope, never redefine or recompute it. Splitting files
keeps that stage boundary visible in the repo layout, not just in prose.

DataReadiness is imported (not redefined) from schemas.py — it's the same
readiness scale used throughout this repo's data, not a Stage-3-specific
concept.
"""

from dataclasses import dataclass, field
from typing import Literal

from .schemas import DataReadiness

LevelRole = Literal["underground", "ground_floor", "typical_floor", "top_floor"]


# --- Unit-mix convention table (input side) ---------------------------------


@dataclass(frozen=True)
class NetAreaRange:
    min: float
    typical: float
    max: float


@dataclass(frozen=True)
class Typology:
    typology_id: str
    label: str
    net_area_m2: NetAreaRange
    efficiency_ratio: float
    market_segment: Literal["affordable", "mid", "premium"]
    readiness: DataReadiness
    source: str
    last_updated: str
    notes: str | None = None


@dataclass(frozen=True)
class LevelTypologyShare:
    typology_id: str
    share_of_level_units: float


@dataclass(frozen=True)
class LevelUseConvention:
    level_role: LevelRole
    default_use: str
    typology_allocation: list[LevelTypologyShare]
    gfa_m2: float | None = None  # only populated in sale.json (real seed-project GFA);
    # informational/traceability only — never consumed by compute_massing_program's
    # math, since it's a fixed absolute tied to one specific parcel and would not
    # generalize to a different plot using the same city's convention table.
    readiness: DataReadiness = "estimated"
    source: str = ""
    last_updated: str = ""
    notes: str | None = None


@dataclass(frozen=True)
class RatioTargetShare:
    typology_id: str
    target_share: float


@dataclass(frozen=True)
class UnitMixRatioTarget:
    project_intention: str
    mix: list[RatioTargetShare]
    readiness: DataReadiness
    source: str
    last_updated: str
    notes: str | None = None


@dataclass(frozen=True)
class CirculationAllowance:
    footprint_min_m2: float
    footprint_max_m2: float | None  # None = open-ended upper band
    circulation_allowance_pct: float | None  # None when readiness == "missing"
    readiness: DataReadiness
    source: str
    last_updated: str
    notes: str | None = None


@dataclass(frozen=True)
class ParkingConvention:
    parking_ratio_per_unit: float | None
    parking_gfa_per_space_m2: float | None
    underground_efficiency_ratio: float | None
    readiness: DataReadiness
    source: str
    last_updated: str
    notes: str | None = None


@dataclass(frozen=True)
class UnitMixConvention:
    """Loaded contents of one data/unit_mix/morocco/<city>.json file."""

    city: str
    schema_ref: str
    typologies: list[Typology]
    level_use_conventions: list[LevelUseConvention]
    unit_mix_ratio_targets: list[UnitMixRatioTarget]
    circulation_allowances: list[CirculationAllowance]
    parking_convention: ParkingConvention


# --- MassingProgram (output side) --------------------------------------------
# Matches the tech spec's MassingProgram JSON contract (Arch_proposal_Agent_Tech_Spec.md
# §4.4), plus overall_readiness/limitations — two fields the spec doesn't name but
# which Stage 3 needs to propagate "this program used estimated/missing inputs",
# the same discipline the unit-mix table's own governance section demands.


@dataclass(frozen=True)
class UnitAllocation:
    typology: str
    count: int
    avg_area_m2: float


@dataclass(frozen=True)
class LevelProgram:
    level: int  # -1 underground, 0 ground, 1..N-2 typical, N-1 top
    use: str
    gfa_m2: float
    units: list[UnitAllocation] | None = None  # None for the parking level
    level_role: LevelRole | None = None
    net_sellable_area_m2: float | None = None
    unallocated_area_m2: float | None = None
    # Set only on a fully commercial ground floor (floor >= 300 m2 where the
    # city's table marks the ground floor commercial): the whole floor area,
    # GROSS -- it includes the stair core and the entrance serving the flats
    # above. Such a level has no units and gfa_m2 = 0.
    commercial_area_m2: float | None = None


@dataclass(frozen=True)
class MassingProgram:
    levels: list[LevelProgram]
    total_units: int
    total_gfa_m2: float
    typology_mix_source: Literal["city_unit_mix_conventions", "project_intention_adjusted"]
    penthouse_strategy: Literal["roof_terrace_green_pv", "none"]
    overall_readiness: DataReadiness = "available_structured"
    limitations: list[str] = field(default_factory=list)
