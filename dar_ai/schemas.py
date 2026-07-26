"""
Dar.AI — Architectural Proposal Agent
Phase A schemas: dataclasses for zoning config, parcel input, and the
buildable envelope output. No external dependencies on purpose — Phase A.1
covers the rectangular/fallback-parcel case and should run anywhere.

These field names intentionally mirror the JSON contracts defined in
DarAI_Architectural_Proposal_Agent_Technical_Spec.md (Section 4), so a
future move to Pydantic (for real request/response validation in the API
layer) is a drop-in swap, not a redesign.
"""

from dataclasses import dataclass, field
from typing import Literal

DataReadiness = Literal[
    "available_structured", "available_unstructured", "estimated", "missing"
]


@dataclass(frozen=True)
class Setbacks:
    front_m: float
    rear_m: float
    side_m: float  # applied on both sides


@dataclass(frozen=True)
class ZoningConfig:
    """
    City-level zoning configuration for one zone category.
    Loaded from the structured JSON/YAML/CSV files the data team maintains
    — see data/zones/morocco/<city>.csv for the real digitized shape.

    Field names use the Moroccan planning terms directly (COS/CES) since
    that's what the source data speaks and what a reviewer will
    cross-check against the Agence Urbaine note de renseignements.
    """
    city: str
    zone_category: str
    setbacks: Setbacks              # NOW used to derive footprint alongside CES -- see envelope.py
    cos_calc: float                 # Coefficient d'Occupation du Sol = FAR (GFA / parcel area)
    ces_calc: float                 # Coefficient d'Emprise au Sol = max ground coverage ratio (footprint / parcel area)
    max_height_m: float
    max_levels: int | None = None   # explicit zone level cap. When set, floor_to_floor_m is
                                     # DERIVED as max_height_m / max_levels (confirmed against a
                                     # second independent implementation) rather than assumed.
    floor_to_floor_m: float | None = None  # only used as a fallback when max_levels is NOT set
    min_unit_size_sqm: float | None = None  # NOT used by the envelope calculator; belongs to Step 3 (massing engine)
    data_readiness: DataReadiness = "available_structured"


@dataclass(frozen=True)
class RectangularParcel:
    """
    A parcel represented as width x depth (matches the field names used
    in data/plots/morocco/<city>/*.csv). Both the nominal dimensions AND
    the stated area_sqm are kept, deliberately not assumed equal --  real
    plots are often slightly irregular (e.g. a 12m x 16m nominal rectangle
    stated as 188 sqm, not 192), and the two feed DIFFERENT parts of the
    envelope calculation: area_sqm drives the CES/COS-based footprint and
    GFA, width_m/depth_m drive the setback-eroded footprint.
    """
    width_m: float
    depth_m: float
    area_sqm: float
    geometry_source: Literal[
        "extracted", "user_provided", "estimated_rectangle"
    ] = "user_provided"


@dataclass(frozen=True)
class BuildableEnvelope:
    """
    Output of the zoning envelope calculator. This is the contract handed
    to the massing & unit-mix engine (Phase B) — nothing downstream should
    ever recompute COS/CES/setbacks or floor counts; it should only read
    this.

    CONFIRMED (cross-checked against an independently-built second
    implementation, resolving what was previously "Known Discrepancy #1"):
    footprint is the MINIMUM of two independently-derived numbers --
    ces_footprint_m2 (= ces_calc x parcel area) and setback_footprint_m2
    (= setback-eroded width x depth). Small/narrow plots are often
    setback-bound; larger plots are often CES-bound. Always floor()
    floor counts; always take the strictest of GFA-derived and
    height-derived floor limits -- no exception for large plots.
    """
    footprint_area_m2: float         # = min(ces_footprint_m2, setback_footprint_m2) -- the GOVERNING footprint
    ces_footprint_m2: float          # = ces_calc x parcel_area_m2 (reported for transparency)
    setback_footprint_m2: float      # = buildable_width_m x buildable_depth_m
    footprint_source: Literal["ces", "setback"]  # which one was governing
    buildable_width_m: float
    buildable_depth_m: float
    max_gfa_m2: float                 # = cos_calc x parcel_area_m2
    max_levels: int                   # = min(max_floors_by_gfa, max_floors_by_height)
    max_floors_by_gfa: int            # = floor(max_gfa_m2 / footprint_area_m2), using the GOVERNING footprint
    max_floors_by_height: int         # = zoning.max_levels if set, else floor(max_height_m / floor_to_floor_m)
    max_height_m: float                # the ZONE's height cap (not necessarily what max_levels uses)
    realized_height_m: float            # = max_levels x effective_floor_to_floor_m (height actually used)
    effective_floor_to_floor_m: float
    constraints_applied: list[str] = field(default_factory=list)
    confidence: Literal["high", "estimated"] = "high"
    binding_constraint: Literal["gfa", "height"] = "gfa"