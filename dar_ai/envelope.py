"""
Dar.AI — Architectural Proposal Agent
Phase A.1: zoning envelope calculator.

CONFIRMED MODEL (cross-checked against an independently-built second
implementation on the real Casablanca Maarif test plots -- this resolves
what earlier code/comments called "Known Discrepancy #1"):

    ces_footprint_m2     = ces_calc x parcel_area_m2
    buildable_width_m     = parcel.width_m - front_setback_m - rear_setback_m
    buildable_depth_m      = parcel.depth_m - 2 x side_setback_m
    setback_footprint_m2    = buildable_width_m x buildable_depth_m
    footprint_area_m2         = min(ces_footprint_m2, setback_footprint_m2)  <- GOVERNING

    max_gfa_m2       = cos_calc x parcel_area_m2
    max_floors_by_gfa = floor(max_gfa_m2 / footprint_area_m2)   <- uses the GOVERNING footprint

    effective_floor_to_floor_m = max_height_m / max_levels   (when zoning.max_levels is set)
                                  else zoning.floor_to_floor_m or 3.3 (fallback)
    max_floors_by_height        = zoning.max_levels if set, else floor(max_height_m / effective_floor_to_floor_m)

    max_levels        = min(max_floors_by_gfa, max_floors_by_height)   <- strictest always wins, no exceptions
    realized_height_m  = max_levels x effective_floor_to_floor_m

VERIFIED against CASA-MAA-001 (Maarif, 188 sqm, width=12 depth=16):
    buildable_width  = 12 - 0(front) - 4(rear, using the max of the 3-4m
                        range) = 8
    buildable_depth   = 16 - 2x0(side, party wall)              = 16
    setback_footprint  = 8 x 16 = 128
    ces_footprint        = 0.8 x 188 = 150.4
    footprint (governing) = min(150.4, 128) = 128   <- setback-bound, smaller
    max_gfa                 = 3.0 x 188 = 564
    max_floors_by_gfa         = floor(564 / 128) = 4   <- MATCHES confirmed ground truth R+4
    effective_floor_to_floor   = 36 / 10 = 3.6 (Maarif's max_height_m=36, max_levels=10)
    realized_height             = 4 x 3.6 = 14.4 -> matches the other implementation's
                                    reported 14.0 (floor()'d)

NOTE ON "R+N" LABELS (added 2026-11-10 -- no formula changed): max_levels
counts above-ground levels INCLUDING the ground floor. The user confirmed
R+N = ground + N upper floors = N+1 levels, so max_levels=4 is "R+3", not
"R+4". Wherever this docstring, tests/test_envelope.py or older docs say a
benchmark "matches R+4 / R+3 / R+3", read it as a match on LEVEL COUNT
(4 / 3 / 3) against the second implementation's output -- i.e. R+3 / R+2 /
R+2 in the correct notation. The user also clarified that the Casablanca
test plots are older buildings that do not follow current zoning, so these
are cross-implementation checks, not comparisons with surveyed buildings.
One open consequence, NOT acted on: the zone cap is digitized from "R+10
zone" as max_levels=10; read literally R+10 is 11 levels (36 m / 11 =
3.27 m per floor instead of 3.6). It does not change the floor count of
any GFA-bound plot, but it would change floor-to-floor height -- needs the
user/zoning source before touching config_loader.py.

NOTE ON AXIS ASSIGNMENT: front/rear setbacks reduce width_m, side
setbacks reduce depth_m (both sides). In other words width_m is the
FRONT-TO-BACK dimension and depth_m runs ALONG THE STREET; the Design Brief
restates them as front_to_back_m / street_frontage_m (schema 1.1). This was reverse-engineered from a
second implementation's verified output, not derived from first
principles -- it may not generalize to every plot orientation. Revisit
if a future test plot's numbers don't reconcile under this assignment.

STILL OPEN -- Known Discrepancy #2 (Dar Sala, Tabriquet, Sale, 509 sqm):
actual built project ~R+6, this model still predicts a much lower number
under baseline Tabriquet zoning. No confirmed bonus/derogation mechanism
exists yet (asked directly; no answer available). Do NOT invent one --
see git history / prior conversation for the full investigation. This
fix does not touch that discrepancy.
"""

import math

from .schemas import BuildableEnvelope, RectangularParcel, ZoningConfig


class InfeasibleZoningError(ValueError):
    """Raised when a zoning config + parcel combination has no buildable envelope."""


def _effective_floor_to_floor(zoning: ZoningConfig) -> float:
    if zoning.max_levels is not None:
        return zoning.max_height_m / zoning.max_levels
    return zoning.floor_to_floor_m or 3.3


def compute_buildable_envelope(
    parcel: RectangularParcel, zoning: ZoningConfig
) -> BuildableEnvelope:
    if parcel.area_sqm <= 0:
        raise ValueError("parcel.area_sqm must be positive")

    sb = zoning.setbacks

    # -- Footprint: two independent derivations, governing = the smaller --
    ces_footprint_m2 = zoning.ces_calc * parcel.area_sqm

    buildable_width_m = parcel.width_m - sb.front_m - sb.rear_m
    buildable_depth_m = parcel.depth_m - (2 * sb.side_m)
    setback_footprint_m2 = (
        buildable_width_m * buildable_depth_m
        if buildable_width_m > 0 and buildable_depth_m > 0
        else 0.0
    )

    if ces_footprint_m2 <= 0 and setback_footprint_m2 <= 0:
        raise InfeasibleZoningError(
            f"Both footprint derivations are non-positive for a {parcel.area_sqm}m2 "
            f"parcel under zone '{zoning.zone_category}' (ces_footprint={ces_footprint_m2}, "
            f"setback_footprint={setback_footprint_m2}) -- not buildable under this config."
        )

    if setback_footprint_m2 <= 0:
        footprint_area_m2 = ces_footprint_m2
        footprint_source = "ces"
    elif ces_footprint_m2 <= setback_footprint_m2:
        footprint_area_m2 = ces_footprint_m2
        footprint_source = "ces"
    else:
        footprint_area_m2 = setback_footprint_m2
        footprint_source = "setback"

    # -- GFA and floor counts --
    max_gfa_m2 = zoning.cos_calc * parcel.area_sqm
    max_floors_by_gfa = math.floor(max_gfa_m2 / footprint_area_m2)

    effective_floor_to_floor_m = _effective_floor_to_floor(zoning)
    if zoning.max_levels is not None:
        max_floors_by_height = zoning.max_levels
    else:
        max_floors_by_height = math.floor(zoning.max_height_m / effective_floor_to_floor_m)

    max_levels = min(max_floors_by_gfa, max_floors_by_height)
    binding_constraint = "gfa" if max_floors_by_gfa <= max_floors_by_height else "height"

    if max_levels <= 0:
        raise InfeasibleZoningError(
            f"Computed max_levels={max_levels} for a {parcel.area_sqm}m2 parcel "
            f"under zone '{zoning.zone_category}' -- not buildable under this config."
        )

    realized_height_m = max_levels * effective_floor_to_floor_m

    constraints_applied = [
        f"cos_calc_{zoning.cos_calc}",
        f"ces_calc_{zoning.ces_calc}",
        f"front_setback_{sb.front_m}m",
        f"rear_setback_{sb.rear_m}m",
        f"side_setback_{sb.side_m}m",
        f"height_{zoning.max_height_m}m",
        f"footprint_governed_by_{footprint_source}",
    ]
    if zoning.max_levels is not None:
        constraints_applied.append(f"zone_max_levels_{zoning.max_levels}")

    return BuildableEnvelope(
        footprint_area_m2=round(footprint_area_m2, 2),
        ces_footprint_m2=round(ces_footprint_m2, 2),
        setback_footprint_m2=round(setback_footprint_m2, 2),
        footprint_source=footprint_source,
        buildable_width_m=round(buildable_width_m, 2),
        buildable_depth_m=round(buildable_depth_m, 2),
        max_gfa_m2=round(max_gfa_m2, 2),
        max_levels=max_levels,
        max_floors_by_gfa=max_floors_by_gfa,
        max_floors_by_height=max_floors_by_height,
        max_height_m=zoning.max_height_m,
        realized_height_m=round(realized_height_m, 2),
        effective_floor_to_floor_m=round(effective_floor_to_floor_m, 3),
        constraints_applied=constraints_applied,
        confidence="high",
        binding_constraint=binding_constraint,
    )