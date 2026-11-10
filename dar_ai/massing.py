"""
Dar.AI — Architectural Proposal Agent
Phase B.1: the massing & unit-mix engine (Step 3 of the pipeline).

Takes a BuildableEnvelope (Step 2's output — never recomputed here) plus a
city's UnitMixConvention (data/unit_mix/morocco/<city>.json) and a
project_intention string, and produces a MassingProgram: how many units of
which typology sit on each level.

CORE FORMULA — net sellable area per level (REVISED 2026-11-10):

    net_sellable = gross x weighted_efficiency_ratio x (1 - circulation_allowance_pct)

where circulation_allowance_pct is the value of the city's footprint-size
band, and the last factor is OMITTED when the city's table has no number for
that band (e.g. sale.json -- so the Dar Sala regression below is unchanged).

WHY IT CHANGED. Until 2026-11-10 only efficiency_ratio was applied (history
below). The user's review of CASA-MAA-001 showed that on small floors this
leaves too little non-sellable area: 128 m2 x 0.81 left 24 m2 per floor for
stair, landing and ALL walls, less than the core alone. The user decided to
apply BOTH factors ("Apply both") knowing the two fields overlap in
definition; it is the conservative choice for a go/no-go report. Do not
revert to efficiency-only, or switch to another combination, without the
user. All non-Sale tables are company estimates, so this is an estimate
stacked on an estimate -- unit counts stay "indicative".

AFTER THE BASE COUNT (also 2026-11-10): leftover net area is used up by
_fill_and_enlarge -- add the largest unit of the level's mix that still
fits, repeat, then enlarge units up to their max. Small plots (floor <
SMALL_PLOT_NO_COMMERCIAL_MAX_FOOTPRINT_M2) get a residential ground floor
with the typical-floor mix instead of the commercial-ground mix. At or
above that size, where the city's table marks the ground floor commercial,
the WHOLE ground floor is commercial with no flats (user decision
2026-11-10) and is reported as LevelProgram.commercial_area_m2 = the full
floor area (GROSS: it still contains the stair core and the entrance to the
flats above -- no deduction is invented). The table's ground-floor unit mix
is then unused. Sale's table marks its ground floor residential, so Dar
Sala is unaffected. Neither
step changes Dar Sala's typical/top floors (leftover 0.25 m2 / 27 m2, unit
sizes fixed).

HISTORY — the original "efficiency_ratio only" derivation, still the reason
the Dar Sala numbers reconcile:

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

# Floors smaller than this have no commercial ground floor (user decision
# 2026-11-10; the value is the existing 300 m2 boundary of the unit-mix
# tables' smallest circulation band, chosen by the user, not a regulation).
SMALL_PLOT_NO_COMMERCIAL_MAX_FOOTPRINT_M2 = 300.0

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


def _fill_and_enlarge(
    counts: dict[str, int],
    net_sellable_m2: float,
    typology_ids: list[str],
    typologies_by_id: dict,
) -> tuple[list[UnitAllocation], float]:
    """Uses up net area the base apportionment left over (user decision
    2026-11-10: "add units that fit, enlarge units within their range").

    1. FILL: while a unit of this level's mix still fits the leftover at its
       typical area, add the LARGEST one that fits.
    2. ENLARGE: spread what is still left across all units, growing each
       typology from its typical area toward (never beyond) its max, in
       proportion to each typology's headroom.

    3. SHRINK -- LAST RESORT ONLY (user decision 2026-11-10, "allow
       shrinking", prompted by CASA-MAA-001's one-flat floors). Tried only
       when area is STILL left after every unit is at its max, i.e. when
       enlarging cannot absorb the leftover. One attempt, never repeated:
       add one unit of the mix's smallest typology with all units shrunk
       toward (never below) their min; if that does not fit, retry once
       with the largest unit swapped for the next smaller typology of the
       mix. Accepted only if the units fit at their minimum sizes. Units
       are then sized evenly between min and typical to use the net area.
       It is deliberately NOT applied when enlarging already uses the
       area: otherwise every floor would be repacked with minimum-size
       units. Dar Sala is untouched (its sizes are fixed; nothing fits).

    Never adds a typology that is not in the level's mix. Returns
    (units, allocated_area_m2).
    """
    area_range = {tid: typologies_by_id[tid].net_area_m2 for tid in typology_ids}

    def total(cs: dict[str, int], attr: str) -> float:
        return sum(c * getattr(area_range[tid], attr) for tid, c in cs.items())

    counts = {tid: c for tid, c in counts.items() if c > 0}

    # 1. FILL
    while True:
        spare = net_sellable_m2 - total(counts, "typical")
        fits = [tid for tid in typology_ids if area_range[tid].typical <= spare + 1e-9]
        if not fits:
            break
        tid = max(fits, key=lambda t: (area_range[t].typical, t))
        counts[tid] = counts.get(tid, 0) + 1

    # 3. SHRINK (decided before sizing; see docstring for why it is last resort)
    leftover = net_sellable_m2 - total(counts, "typical")
    total_headroom = total(counts, "max") - total(counts, "typical")
    if counts and leftover > total_headroom + 1e-9:
        squeezed = _squeeze_one_more_unit(counts, net_sellable_m2, typology_ids, area_range)
        if squeezed is not None:
            counts = squeezed

    # 2. ENLARGE (or, after a successful shrink, size between min and typical)
    typical_total = total(counts, "typical")
    min_total = total(counts, "min")
    if typical_total > net_sellable_m2 + 1e-9 and min_total <= net_sellable_m2 + 1e-9 \
            and typical_total > min_total:
        f = (net_sellable_m2 - min_total) / (typical_total - min_total)
        size = lambda r: r.min + (r.typical - r.min) * f  # noqa: E731
    elif typical_total > net_sellable_m2 + 1e-9:
        # Base apportionment overshot the net area and the units cannot shrink
        # enough (pre-existing behaviour, e.g. Dar Sala's ground floor with
        # fixed unit sizes): keep typical sizes; unallocated goes negative.
        size = lambda r: r.typical  # noqa: E731
    else:
        headroom = total(counts, "max") - typical_total
        spare = net_sellable_m2 - typical_total
        g = min(1.0, spare / headroom) if headroom > 0 and spare > 0 else 0.0
        size = lambda r: r.typical + (r.max - r.typical) * g  # noqa: E731

    units: list[UnitAllocation] = []
    allocated = 0.0
    for tid in sorted(counts):
        r = area_range[tid]
        # floor to 2 decimals so the units can never exceed the net area
        area = max(r.min, math.floor(size(r) * 100 + 1e-6) / 100)
        if area == int(area) and isinstance(r.typical, int):
            area = int(area)
        units.append(UnitAllocation(typology=tid, count=counts[tid], avg_area_m2=area))
        allocated += counts[tid] * area
    return units, allocated


def _squeeze_one_more_unit(
    counts: dict[str, int], net_sellable_m2: float, typology_ids: list[str], area_range: dict
) -> dict[str, int] | None:
    """One more unit at minimum sizes, with at most one swap. See _fill_and_enlarge."""
    def fits(cs: dict[str, int]) -> bool:
        return sum(c * area_range[t].min for t, c in cs.items()) <= net_sellable_m2 + 1e-9

    smallest = min(typology_ids, key=lambda t: (area_range[t].min, t))

    def plus_smallest(cs: dict[str, int]) -> dict[str, int]:
        return {**cs, smallest: cs.get(smallest, 0) + 1}

    candidate = plus_smallest(counts)
    if fits(candidate):
        return candidate

    by_size = sorted(typology_ids, key=lambda t: (area_range[t].typical, t))
    largest = max(counts, key=lambda t: (area_range[t].typical, t))
    position = by_size.index(largest)
    if position == 0:
        return None
    smaller = by_size[position - 1]
    swapped = dict(counts)
    swapped[largest] -= 1
    if swapped[largest] == 0:
        del swapped[largest]
    swapped[smaller] = swapped.get(smaller, 0) + 1
    candidate = plus_smallest(swapped)
    return candidate if fits(candidate) else None


def _compute_level_units(
    gross_gfa_m2: float,
    shares: list[tuple[str, float]],
    typologies_by_id: dict,
    circulation_allowance_pct: float | None = None,
) -> tuple[list[UnitAllocation], float, float]:
    total_share = sum(s for _, s in shares)
    if total_share <= 0:
        return [], 0.0, 0.0
    normalized = [(tid, s / total_share) for tid, s in shares]

    weighted_efficiency = sum(
        s * typologies_by_id[tid].efficiency_ratio for tid, s in normalized
    )
    net_sellable_m2 = gross_gfa_m2 * weighted_efficiency
    if circulation_allowance_pct is not None:
        net_sellable_m2 *= 1 - circulation_allowance_pct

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
    units, allocated_gfa_m2 = _fill_and_enlarge(
        counts, net_sellable_m2, [tid for tid, _ in normalized], typologies_by_id
    )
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

    # Circulation allowance for this footprint's size band (None when the
    # city's table has no band or no number -- then nothing is deducted).
    circ_band = _circulation_band_for_footprint(
        unit_mix.circulation_allowances, envelope.footprint_area_m2
    )
    circulation_pct = circ_band.circulation_allowance_pct if circ_band is not None else None

    # Small plots have no commercial ground floor (user decision 2026-11-10):
    # the ground floor is residential and takes the typical-floor mix.
    ground_conv = level_use_by_role.get("ground_floor")
    ground_is_commercial = ground_conv is not None and "commercial" in ground_conv.default_use.lower()
    small_plot_residential_ground = (
        ground_is_commercial
        and envelope.footprint_area_m2 < SMALL_PLOT_NO_COMMERCIAL_MAX_FOOTPRINT_M2
    )

    if has_typical or small_plot_residential_ground:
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

    if small_plot_residential_ground:
        limitations.append(
            f"Small plot (floor {envelope.footprint_area_m2:g} m2 < "
            f"{SMALL_PLOT_NO_COMMERCIAL_MAX_FOOTPRINT_M2:g} m2): no commercial ground floor "
            f"-- ground floor is residential with the typical-floor unit mix"
        )
    # Larger plots: the WHOLE ground floor is commercial, no flats (user
    # decision 2026-11-10), reported as its own gross area.
    commercial_ground = ground_is_commercial and not small_plot_residential_ground

    levels: list[LevelProgram] = []
    total_above_ground_units = 0

    for level_index, role in roles:
        if role == "ground_floor" and commercial_ground:
            readiness_seen.append(ground_conv.readiness)
            levels.append(
                LevelProgram(
                    level=level_index,
                    use="commercial",
                    gfa_m2=0.0,  # allocated UNIT area (see development_program.py) -- no flats here
                    units=None,
                    level_role=role,
                    net_sellable_area_m2=None,
                    unallocated_area_m2=None,
                    commercial_area_m2=round(envelope.footprint_area_m2, 2),
                )
            )
            continue
        if role == "typical_floor":
            shares = typical_shares
            conv = level_use_by_role.get(role)
        elif role == "ground_floor" and small_plot_residential_ground:
            shares = typical_shares
            conv = None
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
            gross_gfa_m2, shares, typologies_by_id, circulation_pct
        )

        if role == "ground_floor" and small_plot_residential_ground:
            use_str = "residential"
        else:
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
        reason = (
            "the only level is a fully commercial ground floor, so there is no residential program"
            if commercial_ground and len(roles) == 1
            else "footprint too small for any available typology"
        )
        raise MassingInfeasibleError(
            f"Computed 0 units across all above-ground levels for city='{unit_mix.city}', "
            f"project_intention='{project_intention}' -- {reason}."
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

    if circ_band is None:
        limitations.append(
            f"No circulation_allowance band covers footprint_area_m2="
            f"{envelope.footprint_area_m2} for city='{unit_mix.city}' -- no circulation "
            f"deduction applied (efficiency ratio only)"
        )
    else:
        readiness_seen.append(circ_band.readiness)
        if circ_band.circulation_allowance_pct is None:
            limitations.append(
                f"circulation_allowance_pct missing for the matching footprint band in "
                f"city='{unit_mix.city}' -- no circulation deduction applied (efficiency "
                f"ratio only; see module docstring)"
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
