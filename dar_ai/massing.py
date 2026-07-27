"""
Dar.AI — Architectural Proposal Agent
Phase B.1: the massing & unit-mix engine (Step 3 of the pipeline).

Takes a BuildableEnvelope (Step 2's output — never recomputed here) plus a
city's UnitMixConvention (data/unit_mix/morocco/<city>.json) and a
project_intention string, and produces a MassingProgram: how many units of
which typology sit on each level.

CORE FORMULA DECISION — net sellable area per level:

    net_sellable_level_gfa_m2 = gross_level_gfa_m2 x weighted_efficiency_ratio

Two candidate deductions exist in the source docs and read almost
identically: `efficiency_ratio` (per typology) is defined as "net / gross,
where the rest is internal walls, shared circulation, shafts"; the unit-mix
table's `circulation_allowance_pct` (per footprint-size band) is defined as
"% of a level's GFA that never becomes sellable -- corridors, stairs,
elevator shafts, risers." Both describe the same categories of space.

Applying `efficiency_ratio` ALONE against the real numbers already embedded
in data/unit_mix/morocco/sale.json (the real Dar Sala project) reproduces
the real per-floor unit counts EXACTLY:
    typical floor: 440.50 gross x 0.616 = 271.35 net; /
                   weighted-avg typical unit size 67.775 = 4.003 -> 4 units
                   (real: 1x apartment_A + 1x apartment_B + 2x studio = 4)
    top floor:     336.20 gross x 0.616 = 207.10 net; / 180.10 (penthouse) =
                   1.15 -> 1 unit (real: 1x penthouse)
Stacking BOTH deductions together would double-count the same
shared-circulation space `efficiency_ratio` already accounts for, and is
unverifiable against real data (sale.json's own circulation_allowance_pct
is readiness="missing" -- there was nothing to stack against). Confirmed
with the user: use efficiency_ratio only. `circulation_allowance_pct` is
still loaded (see unit_mix_loader.py) and exposed via
UnitMixConvention.circulation_allowances so nothing is discarded, but it is
NOT multiplied into the math below -- it's a reserved/unused field pending
clarification from Daba.Dar on what it captures beyond efficiency_ratio.

NOTE ON DISCREPANCY #2 (see envelope.py): Stage 2's zoning model currently
underpredicts Dar Sala's real height (real ~R+6, model predicts less under
baseline Tabriquet zoning) -- an open, unresolved gap. This module must
never be used to paper over that gap: tests validate this engine's own
logic against a hand-built BuildableEnvelope fixture representing the real
built outcome, never against compute_buildable_envelope()'s current
(still-underpredicting) output for that plot.
"""

import math

from .massing_schemas import (
    LevelProgram,
    LevelRole,
    MassingProgram,
    UnitAllocation,
    UnitMixConvention,
)
from .schemas import BuildableEnvelope, DataReadiness

_READINESS_RANK: dict[DataReadiness, int] = {
    "missing": 0,
    "estimated": 1,
    "available_unstructured": 2,
    "available_structured": 3,
}


class MassingInfeasibleError(ValueError):
    """Raised when a BuildableEnvelope + UnitMixConvention + project_intention
    combination cannot produce any buildable units. Mirrors InfeasibleZoningError."""


def _worst_readiness(readiness_values: list[DataReadiness]) -> DataReadiness:
    if not readiness_values:
        return "available_structured"
    return min(readiness_values, key=lambda r: _READINESS_RANK[r])


def _assign_level_roles(max_levels: int) -> list[tuple[int, LevelRole]]:
    """0-indexed above-ground levels only. Underground/parking is never part
    of max_levels (confirmed: envelope.py's max_levels formula never
    references underground/parking at all) and is handled separately."""
    if max_levels < 1:
        raise MassingInfeasibleError(f"max_levels={max_levels} is not buildable")
    if max_levels == 1:
        return [(0, "ground_floor")]
    if max_levels == 2:
        return [(0, "ground_floor"), (1, "top_floor")]
    roles: list[tuple[int, LevelRole]] = [(0, "ground_floor")]
    for level in range(1, max_levels - 1):
        roles.append((level, "typical_floor"))
    roles.append((max_levels - 1, "top_floor"))
    return roles


def _typical_floor_shares(
    unit_mix: UnitMixConvention, project_intention: str
) -> tuple[list[tuple[str, float]], str, DataReadiness | None]:
    match = next(
        (r for r in unit_mix.unit_mix_ratio_targets if r.project_intention == project_intention),
        None,
    )
    if match is not None:
        shares = [(m.typology_id, m.target_share) for m in match.mix]
        return shares, "city_unit_mix_conventions", match.readiness

    conv = next(
        (l for l in unit_mix.level_use_conventions if l.level_role == "typical_floor"), None
    )
    if conv is None or not conv.typology_allocation:
        return [], "project_intention_adjusted", None
    shares = [(a.typology_id, a.share_of_level_units) for a in conv.typology_allocation]
    return shares, "project_intention_adjusted", conv.readiness


def _apportion_units(total_units: int, shares: list[tuple[str, float]]) -> dict[str, int]:
    """Largest-remainder (Hamilton) apportionment: guarantees sum(counts) ==
    total_units exactly. Ties on fractional remainder broken by typology_id
    for determinism."""
    raw = [(tid, total_units * share) for tid, share in shares]
    bases = {tid: math.floor(r) for tid, r in raw}
    leftover = total_units - sum(bases.values())
    remainders = sorted(((r - bases[tid], tid) for tid, r in raw), key=lambda x: (-x[0], x[1]))
    for i in range(leftover):
        bases[remainders[i][1]] += 1
    return bases


def _compute_level_units(
    gross_gfa_m2: float,
    shares: list[tuple[str, float]],
    typologies_by_id: dict,
) -> tuple[list[UnitAllocation], float, float]:
    total_share = sum(s for _, s in shares)
    if total_share <= 0:
        return [], 0.0, 0.0
    normalized = [(tid, s / total_share) for tid, s in shares]

    weighted_efficiency = sum(
        s * typologies_by_id[tid].efficiency_ratio for tid, s in normalized
    )
    net_sellable_m2 = gross_gfa_m2 * weighted_efficiency

    weighted_avg_typical = sum(
        s * typologies_by_id[tid].net_area_m2.typical for tid, s in normalized
    )
    if weighted_avg_typical <= 0:
        return [], net_sellable_m2, 0.0

    total_units = math.floor(net_sellable_m2 / weighted_avg_typical)

    if total_units == 0:
        smallest_min_tid = min(
            (tid for tid, _ in normalized),
            key=lambda tid: typologies_by_id[tid].net_area_m2.min,
        )
        if net_sellable_m2 >= typologies_by_id[smallest_min_tid].net_area_m2.min:
            typical = typologies_by_id[smallest_min_tid].net_area_m2.typical
            return (
                [UnitAllocation(typology=smallest_min_tid, count=1, avg_area_m2=typical)],
                net_sellable_m2,
                typical,
            )
        return [], net_sellable_m2, 0.0

    counts = _apportion_units(total_units, normalized)
    units = []
    allocated_gfa_m2 = 0.0
    for tid in sorted(counts):
        count = counts[tid]
        if count <= 0:
            continue
        typical = typologies_by_id[tid].net_area_m2.typical
        units.append(UnitAllocation(typology=tid, count=count, avg_area_m2=typical))
        allocated_gfa_m2 += count * typical
    return units, net_sellable_m2, allocated_gfa_m2


def _circulation_band_for_footprint(bands, footprint_m2: float):
    for b in bands:
        if b.footprint_min_m2 <= footprint_m2 and (
            b.footprint_max_m2 is None or footprint_m2 < b.footprint_max_m2
        ):
            return b
    return None


def _compute_underground_level(parking, total_above_ground_units: int) -> LevelProgram | None:
    """Returns None (no underground level at all) when the city's parking
    convention is missing -- NEVER substitutes a fixed historical GFA number
    (e.g. sale.json's real 538.4 m2) as a stand-in, since that absolute is
    tied to one specific parcel and would not generalize to a different plot
    using the same city's convention table."""
    if parking.parking_ratio_per_unit is None or parking.parking_gfa_per_space_m2 is None:
        return None
    spaces = math.ceil(total_above_ground_units * parking.parking_ratio_per_unit)
    gross_gfa_m2 = spaces * parking.parking_gfa_per_space_m2
    if parking.underground_efficiency_ratio:
        gross_gfa_m2 = gross_gfa_m2 / parking.underground_efficiency_ratio
    return LevelProgram(
        level=-1, use="parking", gfa_m2=round(gross_gfa_m2, 2), units=None, level_role="underground"
    )


def compute_massing_program(
    envelope: BuildableEnvelope, unit_mix: UnitMixConvention, project_intention: str
) -> MassingProgram:
    if envelope.max_levels < 1:
        raise MassingInfeasibleError(f"envelope.max_levels={envelope.max_levels} is not buildable")

    typologies_by_id = {t.typology_id: t for t in unit_mix.typologies}
    level_use_by_role = {l.level_role: l for l in unit_mix.level_use_conventions}

    roles = _assign_level_roles(envelope.max_levels)
    has_typical = any(role == "typical_floor" for _, role in roles)

    readiness_seen: list[DataReadiness] = []
    limitations: list[str] = []

    if has_typical:
        typical_shares, typology_mix_source, typical_readiness = _typical_floor_shares(
            unit_mix, project_intention
        )
        if not typical_shares:
            raise MassingInfeasibleError(
                f"No typology allocation available for typical_floor under "
                f"project_intention='{project_intention}' in city='{unit_mix.city}'"
            )
        if typical_readiness is not None:
            readiness_seen.append(typical_readiness)
    else:
        typical_shares, typology_mix_source = [], "city_unit_mix_conventions"

    levels: list[LevelProgram] = []
    total_above_ground_units = 0

    for level_index, role in roles:
        if role == "typical_floor":
            shares = typical_shares
            conv = level_use_by_role.get(role)
        else:
            conv = level_use_by_role.get(role)
            if conv is None:
                raise MassingInfeasibleError(
                    f"No level_use_convention entry for role '{role}' in city='{unit_mix.city}'"
                )
            if not conv.typology_allocation:
                raise MassingInfeasibleError(
                    f"level_use_convention for role '{role}' has no typology_allocation "
                    f"in city='{unit_mix.city}'"
                )
            shares = [(a.typology_id, a.share_of_level_units) for a in conv.typology_allocation]
            readiness_seen.append(conv.readiness)

        gross_gfa_m2 = envelope.footprint_area_m2
        units, net_sellable_m2, allocated_gfa_m2 = _compute_level_units(
            gross_gfa_m2, shares, typologies_by_id
        )

        use_str = conv.default_use if conv is not None else role
        levels.append(
            LevelProgram(
                level=level_index,
                use=use_str,
                gfa_m2=round(allocated_gfa_m2, 2),
                units=units if units else None,
                level_role=role,
                net_sellable_area_m2=round(net_sellable_m2, 2),
                unallocated_area_m2=round(net_sellable_m2 - allocated_gfa_m2, 2),
            )
        )
        total_above_ground_units += sum(u.count for u in units)

    if total_above_ground_units == 0:
        raise MassingInfeasibleError(
            f"Computed 0 units across all above-ground levels for city='{unit_mix.city}', "
            f"project_intention='{project_intention}' -- footprint too small for any "
            f"available typology."
        )

    underground = _compute_underground_level(unit_mix.parking_convention, total_above_ground_units)
    readiness_seen.append(unit_mix.parking_convention.readiness)
    if underground is None:
        limitations.append(
            f"parking_convention data unavailable/missing for city='{unit_mix.city}' "
            f"-- no underground/parking level added"
        )
    else:
        levels.append(underground)

    levels.sort(key=lambda l: l.level)

    circ_band = _circulation_band_for_footprint(
        unit_mix.circulation_allowances, envelope.footprint_area_m2
    )
    if circ_band is None:
        limitations.append(
            f"No circulation_allowance band covers footprint_area_m2="
            f"{envelope.footprint_area_m2} for city='{unit_mix.city}'"
        )
    else:
        readiness_seen.append(circ_band.readiness)
        if circ_band.circulation_allowance_pct is None:
            limitations.append(
                f"circulation_allowance_pct missing for the matching footprint band in "
                f"city='{unit_mix.city}' (not applied to unit-count math in this version "
                f"regardless -- see module docstring)"
            )

    top_floor_conv = level_use_by_role.get("top_floor")
    penthouse_strategy = "none"
    if top_floor_conv is not None and envelope.max_levels >= 2:
        du = top_floor_conv.default_use.lower()
        if "penthouse" in du or "green_roof" in du or "pv" in du:
            penthouse_strategy = "roof_terrace_green_pv"

    total_gfa_m2 = sum(l.gfa_m2 for l in levels)

    return MassingProgram(
        levels=levels,
        total_units=total_above_ground_units,
        total_gfa_m2=round(total_gfa_m2, 2),
        typology_mix_source=typology_mix_source,
        penthouse_strategy=penthouse_strategy,
        overall_readiness=_worst_readiness(readiness_seen),
        limitations=limitations,
    )
