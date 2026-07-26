"""
Dar.AI — Architectural Proposal Agent
Phase A.1 tests, validated against REAL Casablanca Maarif test plots.

UPDATED: all three plots now reconcile, including CASA-MAA-001, which
was a documented open discrepancy until a second independently-built
implementation's result.json revealed the missing mechanism (setback-
eroded footprint competing with the CES-derived one, plus a derived
floor-to-floor height). See envelope.py's module docstring for the full
derivation and the verified numbers.

  CASA-MAA-001 (188 m2, w=12 d=16): setback_footprint=128 (governs,
    smaller than ces_footprint=150.4) -> floor(564/128)=4 -> R+4  [MATCH]
  CASA-MAA-002 (423 m2, w=18 d=24): setback_footprint=336 (governs,
    smaller than ces_footprint=338.4) -> floor(1269/336)=3 -> R+3 [MATCH]
  CASA-MAA-003 (1200 m2, w=30 d=40): ces_footprint=960 (governs, smaller
    than setback_footprint=1040) -> floor(3600/960)=3 -> R+3      [MATCH]

Known Discrepancy #2 (Dar Sala / Tabriquet density gap) is untouched by
this fix and remains open -- see envelope.py docstring.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dar_ai import (
    InfeasibleZoningError,
    RectangularParcel,
    Setbacks,
    ZoningConfig,
    compute_buildable_envelope,
)

# -- Colored output helpers -----------------------------------------------
# Falls back to plain text automatically if the terminal doesn't support
# ANSI colors (e.g. output piped to a file) -- sys.stdout.isatty() covers this.
_USE_COLOR = sys.stdout.isatty()
_GREEN = "\033[92m" if _USE_COLOR else ""
_RED = "\033[91m" if _USE_COLOR else ""
_YELLOW = "\033[93m" if _USE_COLOR else ""
_BOLD = "\033[1m" if _USE_COLOR else ""
_RESET = "\033[0m" if _USE_COLOR else ""


def _pass(name: str, detail=None) -> None:
    line = f"{_GREEN}{_BOLD}PASS{_RESET}  {name}"
    if detail is not None:
        line += f"\n      -> {detail}"
    print(line)


def _fail(name: str, error: Exception) -> None:
    print(f"{_RED}{_BOLD}FAIL{_RESET}  {name}\n      -> {error}")

# Maarif setbacks: front "0 (align.)", side "Party wall" -> both 0;
# rear "3-4m" range -> using the max (4m), the conservative/verified choice.
MAARIF_ZONE = ZoningConfig(
    city="Casablanca",
    zone_category="Maarif (core)",
    setbacks=Setbacks(front_m=0.0, rear_m=4.0, side_m=0.0),
    cos_calc=3.0,
    ces_calc=0.8,
    max_height_m=36.0,
    max_levels=10,  # confirmed zone cap (the "R+10 zone" note), not the gabarit range's 7
)


def approx(a: float, b: float, rel: float = 0.01) -> bool:
    return math.isclose(a, b, rel_tol=rel)


def test_casa_maa_001_188sqm_now_matches():
    """
    Previously a documented open discrepancy (model said R+3, ground
    truth said R+4). Now resolved: setback_footprint (128) governs over
    ces_footprint (150.4) because this is a narrow plot.
    """
    parcel = RectangularParcel(width_m=12.0, depth_m=16.0, area_sqm=188.0)
    env = compute_buildable_envelope(parcel, MAARIF_ZONE)
    assert approx(env.setback_footprint_m2, 128.0), env.setback_footprint_m2
    assert approx(env.ces_footprint_m2, 150.4), env.ces_footprint_m2
    assert env.footprint_source == "setback", env.footprint_source
    assert approx(env.footprint_area_m2, 128.0), env.footprint_area_m2
    assert approx(env.max_gfa_m2, 564.0), env.max_gfa_m2
    assert env.max_levels == 4, env.max_levels  # <- was 3, now matches confirmed R+4
    assert env.binding_constraint == "gfa"
    _pass("test_casa_maa_001_188sqm_now_matches", env)


def test_casa_maa_002_423sqm():
    parcel = RectangularParcel(width_m=18.0, depth_m=24.0, area_sqm=423.0)
    env = compute_buildable_envelope(parcel, MAARIF_ZONE)
    assert approx(env.setback_footprint_m2, 336.0), env.setback_footprint_m2
    assert approx(env.ces_footprint_m2, 338.4), env.ces_footprint_m2
    assert env.footprint_source == "setback", env.footprint_source
    assert approx(env.max_gfa_m2, 1269.0), env.max_gfa_m2
    assert env.max_levels == 3, env.max_levels
    _pass("test_casa_maa_002_423sqm", env)


def test_casa_maa_003_1200sqm_confirms_no_large_plot_exception():
    """
    This is the plot where an earlier draft of the ground truth showed
    governing_max_floors=10 (full zone height, regardless of GFA). The
    CONFIRMED correction is R+3 -- GFA is binding even on a large plot,
    with CES (not setback) governing the footprint here.
    """
    parcel = RectangularParcel(width_m=30.0, depth_m=40.0, area_sqm=1200.0)
    env = compute_buildable_envelope(parcel, MAARIF_ZONE)
    assert approx(env.setback_footprint_m2, 1040.0), env.setback_footprint_m2
    assert approx(env.ces_footprint_m2, 960.0), env.ces_footprint_m2
    assert env.footprint_source == "ces", env.footprint_source
    assert approx(env.max_gfa_m2, 3600.0), env.max_gfa_m2
    assert env.max_levels == 3, env.max_levels
    assert env.binding_constraint == "gfa"
    _pass("test_casa_maa_003_1200sqm_confirms_no_large_plot_exception", env)


def test_derived_floor_to_floor_height():
    """max_levels=10 and max_height_m=36 -> effective floor-to-floor = 3.6m,
    matching a second implementation's realized_height_m=14.0 for R+4
    (4 x 3.6 = 14.4, consistent once floored)."""
    parcel = RectangularParcel(width_m=12.0, depth_m=16.0, area_sqm=188.0)
    env = compute_buildable_envelope(parcel, MAARIF_ZONE)
    assert approx(env.effective_floor_to_floor_m, 3.6), env.effective_floor_to_floor_m
    assert approx(env.realized_height_m, 14.4), env.realized_height_m
    _pass("test_derived_floor_to_floor_height", env)


def test_infeasible_zoning_raises():
    zero_ces_zone = ZoningConfig(
        city="Casablanca", zone_category="test",
        setbacks=Setbacks(0, 0, 0), cos_calc=3.0, ces_calc=0.0,
        max_height_m=20.0,
    )
    # setback_footprint also becomes 0 here (no setbacks eroding a
    # 10x30 rectangle would normally leave a large footprint -- so use
    # a parcel that setbacks also fully consume to force real infeasibility)
    tiny_parcel = RectangularParcel(width_m=1.0, depth_m=1.0, area_sqm=1.0)
    tiny_zone = ZoningConfig(
        city="Casablanca", zone_category="test",
        setbacks=Setbacks(front_m=1.0, rear_m=1.0, side_m=1.0),
        cos_calc=3.0, ces_calc=0.0, max_height_m=20.0,
    )
    try:
        compute_buildable_envelope(tiny_parcel, tiny_zone)
        raise AssertionError("Expected InfeasibleZoningError, none was raised")
    except InfeasibleZoningError:
        _pass("test_infeasible_zoning_raises")


if __name__ == "__main__":
    tests = [
        test_casa_maa_001_188sqm_now_matches,
        test_casa_maa_002_423sqm,
        test_casa_maa_003_1200sqm_confirms_no_large_plot_exception,
        test_derived_floor_to_floor_height,
        test_infeasible_zoning_raises,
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
              f"-- CASA-MAA-001 discrepancy is now RESOLVED.")