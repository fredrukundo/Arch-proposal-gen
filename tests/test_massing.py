"""
Dar.AI — Architectural Proposal Agent
Phase B.1 tests: the massing & unit-mix engine (Step 3).

The Dar Sala regression test is deliberately decoupled from Stage 2's
zoning envelope calculator: compute_buildable_envelope() on the real
Tabriquet/Sale zoning data currently produces max_floors=4 for this
509 m2 plot (see output/SALE-TAB-001.json), while the real building
reached ~R+6 -- envelope.py's documented, open "Known Discrepancy #2".
This test does NOT call compute_buildable_envelope() at all; it hand-
builds a BuildableEnvelope fixture representing the real built outcome,
so Stage 3's own logic can be validated against real numbers without
touching or working around Stage 2's still-unresolved gap.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dar_ai import (
    BuildableEnvelope,
    MassingInfeasibleError,
    UnitMixConventionError,
    compute_massing_program,
    load_unit_mix_convention,
)

UNIT_MIX_DIR = Path(__file__).resolve().parent.parent / "data" / "unit_mix" / "morocco"

# -- Colored output helpers (same style as tests/test_envelope.py) -----------
_USE_COLOR = sys.stdout.isatty()
_GREEN = "\033[92m" if _USE_COLOR else ""
_RED = "\033[91m" if _USE_COLOR else ""
_BOLD = "\033[1m" if _USE_COLOR else ""
_RESET = "\033[0m" if _USE_COLOR else ""


def _pass(name: str, detail=None) -> None:
    line = f"{_GREEN}{_BOLD}PASS{_RESET}  {name}"
    if detail is not None:
        line += f"\n      -> {detail}"
    print(line)


def _fail(name: str, error: Exception) -> None:
    print(f"{_RED}{_BOLD}FAIL{_RESET}  {name}\n      -> {error}")


def approx(a: float, b: float, rel: float = 0.01) -> bool:
    return math.isclose(a, b, rel_tol=rel)


# HAND-BUILT, NOT derived from compute_buildable_envelope(). Represents the
# REAL Dar Sala outcome (Underground+G+4+Penthouse -> 6 above-ground levels)
# so Stage 3's massing logic can be regression-tested independently of Stage
# 2's open Discrepancy #2. footprint_area_m2=440.50 is the real typical-floor
# GFA from the source PDF (p.3, "Levels 1-4, repeated identically 4x") --
# real, source-derived data reused per Stage 3's MVP simplification of one
# representative footprint value per level, not an invented number.
DAR_SALA_FIXTURE_ENVELOPE = BuildableEnvelope(
    footprint_area_m2=440.50,
    ces_footprint_m2=440.50,
    setback_footprint_m2=440.50,
    footprint_source="setback",
    buildable_width_m=20.0,
    buildable_depth_m=25.4,
    max_gfa_m2=440.50 * 6,
    max_levels=6,
    max_floors_by_gfa=6,
    max_floors_by_height=6,
    max_height_m=6 * 3.3,
    realized_height_m=6 * 3.3,
    effective_floor_to_floor_m=3.3,
    constraints_applied=[
        "HAND_BUILT_FIXTURE_not_from_compute_buildable_envelope",
        "represents_real_Dar_Sala_built_outcome_R+6_not_baseline_Tabriquet_zoning_output",
    ],
    confidence="estimated",
    binding_constraint="gfa",
)


def test_dar_sala_regression_typical_and_top_floors_match_real():
    """
    Reconciles exactly against the real per-floor unit counts embedded in
    sale.json (from the actual Dar Sala project): every typical floor is
    1x apartment_A + 1x apartment_B + 2x studio (4 units), the top floor
    is 1x penthouse. The ground floor is NOT asserted to match the real
    building exactly -- sale.json's own notes already document a source
    conflict there (itemized table vs. financial page's "commercial
    ground floor" description) that this schema has no field to resolve.

    sale.json's parking_convention now carries a company-estimate
    placeholder (0.5 spaces/unit, 25 m2/space, readiness="estimated") --
    no longer null/"missing" as when this test was first written -- so an
    underground level IS expected here now. circulation_allowance_pct is
    still null (readiness="estimated" but no number given), so it's still
    not applied to the math (see massing.py's module docstring).
    """
    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, "sale")
    program = compute_massing_program(
        DAR_SALA_FIXTURE_ENVELOPE, unit_mix, "residential_mid_market"
    )

    typical_levels = [l for l in program.levels if l.level_role == "typical_floor"]
    assert len(typical_levels) == 4, len(typical_levels)
    for level in typical_levels:
        counts = {u.typology: u.count for u in level.units}
        assert counts == {"apartment_A": 1, "apartment_B": 1, "studio": 2}, counts
        assert sum(counts.values()) == 4, counts

    top_levels = [l for l in program.levels if l.level_role == "top_floor"]
    assert len(top_levels) == 1, len(top_levels)
    top_counts = {u.typology: u.count for u in top_levels[0].units}
    assert top_counts == {"penthouse": 1}, top_counts

    assert program.penthouse_strategy == "roof_terrace_green_pv", program.penthouse_strategy
    assert program.typology_mix_source == "city_unit_mix_conventions", program.typology_mix_source

    # Hand-verified total: ground(5) + typical(4 x 4 levels = 16) + top(1) = 22
    # above-ground units. Parking spaces are never counted as units.
    assert program.total_units == 22, program.total_units

    # Underground: spaces = ceil(22 * 0.5) = 11; gross = 11 * 25 = 275;
    # / underground_efficiency_ratio (0.616) = 446.43.
    underground_levels = [l for l in program.levels if l.level_role == "underground"]
    assert len(underground_levels) == 1, underground_levels
    assert approx(underground_levels[0].gfa_m2, 446.43), underground_levels[0].gfa_m2

    assert any("circulation_allowance_pct" in note for note in program.limitations), (
        program.limitations
    )
    assert program.overall_readiness == "estimated", program.overall_readiness

    # The source PDF's own headline figure is 24 total units and its
    # itemized table sums to 20 -- these don't need to (and don't) agree
    # with this engine's 22; the tech spec itself flags the itemized
    # table as "OCR-extracted... some internal inconsistency". The engine
    # reproduces the fully-specified floors (typical + top, asserted
    # exactly above) -- that's the real anchor.
    assert approx(program.total_gfa_m2, sum(l.gfa_m2 for l in program.levels))
    _pass("test_dar_sala_regression_typical_and_top_floors_match_real", program)


def test_sale_missing_circulation_pct_does_not_crash():
    """circulation_allowance_pct is null for sale.json's one footprint band
    (readiness="estimated" but no number was ever given in the source) --
    confirms this doesn't crash the loader or the engine, and that no
    circulation deduction is silently invented in its place."""
    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, "sale")
    band = unit_mix.circulation_allowances[0]
    assert band.circulation_allowance_pct is None

    program = compute_massing_program(
        DAR_SALA_FIXTURE_ENVELOPE, unit_mix, "residential_mid_market"
    )
    assert program.total_units > 0
    _pass("test_sale_missing_circulation_pct_does_not_crash")


def test_rabat_affordable_loader_and_massing_no_crash():
    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, "rabat")
    envelope = BuildableEnvelope(
        footprint_area_m2=250.0, ces_footprint_m2=250.0, setback_footprint_m2=250.0,
        footprint_source="setback", buildable_width_m=15.0, buildable_depth_m=16.7,
        max_gfa_m2=1000.0, max_levels=4, max_floors_by_gfa=4, max_floors_by_height=4,
        max_height_m=13.2, realized_height_m=13.2, effective_floor_to_floor_m=3.3,
        confidence="high", binding_constraint="gfa",
    )
    program = compute_massing_program(envelope, unit_mix, "residential_affordable")

    assert program.typology_mix_source == "city_unit_mix_conventions", program.typology_mix_source
    assert program.total_units > 0, program.total_units
    assert program.overall_readiness == "estimated", program.overall_readiness

    typical_level = next(l for l in program.levels if l.level_role == "typical_floor")
    assert sum(u.count for u in typical_level.units) > 0
    _pass("test_rabat_affordable_loader_and_massing_no_crash", program)


def test_max_levels_1_edge_case():
    # 250 m2 (< 300): a residential ground floor. At 300 m2 or more a single
    # level would be commercial-only -- covered by
    # test_one_level_commercial_building_has_no_residential_program.
    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, "rabat")
    envelope = BuildableEnvelope(
        footprint_area_m2=250.0, ces_footprint_m2=250.0, setback_footprint_m2=250.0,
        footprint_source="setback", buildable_width_m=15.0, buildable_depth_m=16.7,
        max_gfa_m2=250.0, max_levels=1, max_floors_by_gfa=1, max_floors_by_height=1,
        max_height_m=3.3, realized_height_m=3.3, effective_floor_to_floor_m=3.3,
        confidence="high", binding_constraint="gfa",
    )
    program = compute_massing_program(envelope, unit_mix, "residential_affordable")
    roles = {l.level_role for l in program.levels}
    assert "ground_floor" in roles, roles
    assert "typical_floor" not in roles, roles
    assert "top_floor" not in roles, roles
    assert program.penthouse_strategy == "none", program.penthouse_strategy
    _pass("test_max_levels_1_edge_case", program)


def test_max_levels_2_edge_case():
    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, "rabat")
    envelope = BuildableEnvelope(
        footprint_area_m2=300.0, ces_footprint_m2=300.0, setback_footprint_m2=300.0,
        footprint_source="setback", buildable_width_m=15.0, buildable_depth_m=20.0,
        max_gfa_m2=600.0, max_levels=2, max_floors_by_gfa=2, max_floors_by_height=2,
        max_height_m=6.6, realized_height_m=6.6, effective_floor_to_floor_m=3.3,
        confidence="high", binding_constraint="gfa",
    )
    program = compute_massing_program(envelope, unit_mix, "residential_affordable")
    roles = [l.level_role for l in program.levels if l.level_role != "underground"]
    assert set(roles) == {"ground_floor", "top_floor"}, roles
    _pass("test_max_levels_2_edge_case", program)


def test_project_intention_no_ratio_target_falls_back():
    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, "rabat")
    envelope = BuildableEnvelope(
        footprint_area_m2=250.0, ces_footprint_m2=250.0, setback_footprint_m2=250.0,
        footprint_source="setback", buildable_width_m=15.0, buildable_depth_m=16.7,
        max_gfa_m2=1000.0, max_levels=4, max_floors_by_gfa=4, max_floors_by_height=4,
        max_height_m=13.2, realized_height_m=13.2, effective_floor_to_floor_m=3.3,
        confidence="high", binding_constraint="gfa",
    )
    program = compute_massing_program(envelope, unit_mix, "residential_luxury")
    assert program.typology_mix_source == "project_intention_adjusted", program.typology_mix_source
    typical_level = next(l for l in program.levels if l.level_role == "typical_floor")
    assert sum(u.count for u in typical_level.units) > 0
    _pass("test_project_intention_no_ratio_target_falls_back", program)


def test_unknown_city_raises_clear_error():
    try:
        load_unit_mix_convention(UNIT_MIX_DIR, "atlantis")
        raise AssertionError("Expected UnitMixConventionError, none was raised")
    except UnitMixConventionError as e:
        assert "sale" in str(e) and "agadir" in str(e), str(e)
        _pass("test_unknown_city_raises_clear_error")


def test_massing_infeasible_error_on_tiny_footprint():
    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, "rabat")
    envelope = BuildableEnvelope(
        footprint_area_m2=5.0, ces_footprint_m2=5.0, setback_footprint_m2=5.0,
        footprint_source="setback", buildable_width_m=2.0, buildable_depth_m=2.5,
        max_gfa_m2=5.0, max_levels=1, max_floors_by_gfa=1, max_floors_by_height=1,
        max_height_m=3.3, realized_height_m=3.3, effective_floor_to_floor_m=3.3,
        confidence="high", binding_constraint="gfa",
    )
    try:
        compute_massing_program(envelope, unit_mix, "residential_affordable")
        raise AssertionError("Expected MassingInfeasibleError, none was raised")
    except MassingInfeasibleError:
        _pass("test_massing_infeasible_error_on_tiny_footprint")


def _casa_envelope(footprint_m2: float, max_levels: int) -> BuildableEnvelope:
    """Hand-built envelope with the footprint/levels Phase A gives the
    Casablanca Maarif benchmark plots (128/4, 336/3, 960/3)."""
    return BuildableEnvelope(
        footprint_area_m2=footprint_m2, ces_footprint_m2=footprint_m2,
        setback_footprint_m2=footprint_m2, footprint_source="setback",
        buildable_width_m=1.0, buildable_depth_m=footprint_m2,
        max_gfa_m2=footprint_m2 * max_levels, max_levels=max_levels,
        max_floors_by_gfa=max_levels, max_floors_by_height=max_levels,
        max_height_m=3.6 * max_levels, realized_height_m=3.6 * max_levels,
        effective_floor_to_floor_m=3.6, confidence="high", binding_constraint="gfa",
    )


def _level(program, role):
    return next(l for l in program.levels if l.level_role == role)


def test_circulation_allowance_is_applied_with_efficiency():
    """User decision 2026-11-10 ("Apply both"): net = gross x efficiency x
    (1 - circulation allowance). Casablanca, 128 m2 floor (band <300 m2,
    allowance 0.20), typical mix efficiency 0.35x0.80 + 0.35x0.82 + 0.30x0.82
    = 0.813 -> 128 x 0.813 x 0.80 = 83.25 m2. 336 m2 floor (band 300-600,
    0.16) -> 336 x 0.813 x 0.84 = 229.46 m2."""
    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, "casablanca")
    small = compute_massing_program(_casa_envelope(128.0, 4), unit_mix, "residential_affordable")
    assert approx(_level(small, "typical_floor").net_sellable_area_m2, 83.25, rel=1e-4)
    mid = compute_massing_program(_casa_envelope(336.0, 3), unit_mix, "residential_affordable")
    assert approx(_level(mid, "typical_floor").net_sellable_area_m2, 229.46, rel=1e-4)
    _pass("test_circulation_allowance_is_applied_with_efficiency",
          "128 m2 -> 83.25 net; 336 m2 -> 229.46 net")


def test_leftover_area_adds_units_then_enlarges_within_range():
    """User decision 2026-11-10: "add units that fit, enlarge units within
    their range". 336 m2 Casablanca typical floor, net 229.46: base count
    floor(229.46 / 57.5) = 3 -> 1 studio + 1x1BR + 1x2BR = 175 m2; leftover
    54.46 -> the largest unit that fits is a studio (42; a 1BR needs 58) ->
    4 units, 217 m2; the last 12.46 m2 enlarges the units toward their max,
    never beyond, and never past the net area."""
    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, "casablanca")
    program = compute_massing_program(_casa_envelope(336.0, 3), unit_mix, "residential_affordable")
    level = _level(program, "typical_floor")
    counts = {u.typology: u.count for u in level.units}
    assert counts == {"apartment_1BR": 1, "apartment_2BR": 1, "studio": 2}, counts

    ranges = {t.typology_id: t.net_area_m2 for t in unit_mix.typologies}
    for u in level.units:
        r = ranges[u.typology]
        assert r.typical < u.avg_area_m2 <= r.max, (u, r)
    allocated = sum(u.count * u.avg_area_m2 for u in level.units)
    assert allocated <= level.net_sellable_area_m2 + 1e-6, (allocated, level.net_sellable_area_m2)
    assert 0 <= level.unallocated_area_m2 < 0.1, level.unallocated_area_m2
    _pass("test_leftover_area_adds_units_then_enlarges_within_range",
          [(u.typology, u.count, u.avg_area_m2) for u in level.units])


def test_last_resort_shrinking_fits_two_studios_on_a_small_floor():
    """User decision 2026-11-10 ("allow shrinking"). 128 m2 Casablanca
    floor, net 83.25: base = one 1BR (58); no unit fits the 25.25 left;
    enlarging the 1BR to its max (65) would still leave 18.25 m2 unused, so
    the last-resort shrink runs: 1BR(min 50) + studio(min 35) = 85 does not
    fit; with the 1BR swapped for a studio, 2 x 35 = 70 fits. The two
    studios are sized between min 35 and typical 42 to use the net area:
    35 + 7 x (83.25 - 70) / (84 - 70) = 41.62 m2 each. 4 levels -> 8 units."""
    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, "casablanca")
    program = compute_massing_program(_casa_envelope(128.0, 4), unit_mix, "residential_affordable")
    level = _level(program, "typical_floor")
    assert [(u.typology, u.count, u.avg_area_m2) for u in level.units] == [("studio", 2, 41.62)], level.units
    studio = next(t for t in unit_mix.typologies if t.typology_id == "studio").net_area_m2
    assert studio.min <= 41.62 <= studio.typical
    assert 0 <= level.unallocated_area_m2 < 0.1, level.unallocated_area_m2
    assert program.total_units == 8, program.total_units
    _pass("test_last_resort_shrinking_fits_two_studios_on_a_small_floor",
          "2 x studio at 41.62 m2 per floor, 8 units")


def test_shrinking_is_not_used_when_enlarging_absorbs_the_area():
    """Shrinking is a LAST resort. On the 336 m2 floor the 4 units absorb
    the leftover by enlarging, so no fifth minimum-size unit is squeezed in
    (it would fit: 50 + 65 + 3 x 35 = 220 <= 229.46) and every unit stays
    at or above its typical size."""
    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, "casablanca")
    program = compute_massing_program(_casa_envelope(336.0, 3), unit_mix, "residential_affordable")
    level = _level(program, "typical_floor")
    assert sum(u.count for u in level.units) == 4, level.units
    ranges = {t.typology_id: t.net_area_m2 for t in unit_mix.typologies}
    assert all(u.avg_area_m2 >= ranges[u.typology].typical for u in level.units), level.units
    _pass("test_shrinking_is_not_used_when_enlarging_absorbs_the_area")


def test_small_plot_ground_floor_is_residential_with_typical_mix():
    """User decision 2026-11-10: small plots (floor < 300 m2) have no
    commercial ground floor; it is residential with the typical-floor mix.
    At 300 m2 and above the WHOLE ground floor is commercial: no flats, and
    the full floor area is reported as its own (gross) commercial area.
    336 m2 Casablanca floor, 3 levels: ground commercial + 2 residential
    floors x 4 units = 8 units; parking = ceil(8 x 0.5) = 4 spaces x 25 m2
    / 0.85 = 117.65 m2."""
    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, "casablanca")
    small = compute_massing_program(_casa_envelope(128.0, 4), unit_mix, "residential_affordable")
    ground, typical = _level(small, "ground_floor"), _level(small, "typical_floor")
    assert ground.use == "residential", ground.use
    assert ground.units == typical.units, (ground.units, typical.units)
    assert any("no commercial ground floor" in l for l in small.limitations), small.limitations

    assert all(l.commercial_area_m2 is None for l in small.levels)

    larger = compute_massing_program(_casa_envelope(336.0, 3), unit_mix, "residential_affordable")
    ground = _level(larger, "ground_floor")
    assert ground.use == "commercial", ground.use
    assert ground.units is None and ground.gfa_m2 == 0.0, ground
    assert ground.commercial_area_m2 == 336.0, ground.commercial_area_m2
    assert larger.total_units == 8, larger.total_units
    assert approx(_level(larger, "underground").gfa_m2, 117.65), _level(larger, "underground")

    # exactly 300 m2 is NOT small: commercial ground floor
    at_300 = compute_massing_program(_casa_envelope(300.0, 3), unit_mix, "residential_affordable")
    assert _level(at_300, "ground_floor").commercial_area_m2 == 300.0
    _pass("test_small_plot_ground_floor_is_residential_with_typical_mix",
          "128 m2 -> residential ground; 336 m2 -> commercial ground, 8 units")


def test_one_level_commercial_building_has_no_residential_program():
    """A single-level building on a floor >= 300 m2 is only a commercial
    ground floor: there is no residential program, reported as a clear error
    (same mechanism as a footprint too small for any unit)."""
    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, "casablanca")
    try:
        compute_massing_program(_casa_envelope(336.0, 1), unit_mix, "residential_affordable")
        raise AssertionError("Expected MassingInfeasibleError, none was raised")
    except MassingInfeasibleError as e:
        assert "fully commercial ground floor" in str(e), str(e)
        _pass("test_one_level_commercial_building_has_no_residential_program", e)


if __name__ == "__main__":
    tests = [
        test_circulation_allowance_is_applied_with_efficiency,
        test_leftover_area_adds_units_then_enlarges_within_range,
        test_last_resort_shrinking_fits_two_studios_on_a_small_floor,
        test_shrinking_is_not_used_when_enlarging_absorbs_the_area,
        test_small_plot_ground_floor_is_residential_with_typical_mix,
        test_one_level_commercial_building_has_no_residential_program,
        test_dar_sala_regression_typical_and_top_floors_match_real,
        test_sale_missing_circulation_pct_does_not_crash,
        test_rabat_affordable_loader_and_massing_no_crash,
        test_max_levels_1_edge_case,
        test_max_levels_2_edge_case,
        test_project_intention_no_ratio_target_falls_back,
        test_unknown_city_raises_clear_error,
        test_massing_infeasible_error_on_tiny_footprint,
    ]

    failures = []
    for test_fn in tests:
        try:
            test_fn()
        except AssertionError as e:
            _fail(test_fn.__name__, e)
            failures.append(test_fn.__name__)
        except Exception as e:  # noqa: BLE001 -- surface any unexpected error too, don't hide it
            _fail(test_fn.__name__, e)
            failures.append(test_fn.__name__)

    print()
    if failures:
        print(f"{_RED}{_BOLD}{len(failures)} of {len(tests)} tests FAILED{_RESET}: "
              f"{', '.join(failures)}")
        sys.exit(1)
    else:
        print(f"{_GREEN}{_BOLD}All {len(tests)} tests passed{_RESET} "
              f"-- Stage 3 massing engine validated against Dar Sala's real "
              f"typical/top floor unit counts.")
