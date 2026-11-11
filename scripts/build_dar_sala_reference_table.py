"""
Dar.AI -- LEVELS DETAILS table for the Dar Sala REFERENCE case, compared cell
by cell with the architect's table on page 3 of
MVP/DAR SALA - Residential Green Building - July 2026.pdf.

This is NOT a zoning result. Phase A does not reproduce Dar Sala's real
height (Known Discrepancy #2, open), so this uses the same hand-built
envelope fixture as tests/test_massing.py (the real built outcome: 6
above-ground levels, 440.50 m2 per floor) to run Phase B and the table
builder. It answers one question only: given the real building's size, does
our unit program + table match the architect's table?

Writes output/DAR-SALA-REFERENCE.levels_details.html (labelled as a
reference comparison) and prints every difference from page 3.

Usage:
    python3 scripts/build_dar_sala_reference_table.py
"""

import dataclasses
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import (
    RectangularParcel,
    build_levels_details,
    compute_massing_program,
    load_unit_mix_convention,
    render_levels_details_html,
    render_levels_details_text,
)
from dar_ai.config_loader import load_zoning_config_from_city_csv
from dar_ai.development_program import PlotInfo, build_development_program

REFERENCE_ID = "DAR-SALA-REFERENCE"
ZONE_CSV = ROOT / "data" / "zones" / "morocco" / "sale.csv"
UNIT_MIX_DIR = ROOT / "data" / "unit_mix" / "morocco"
OUTPUT_DIR = ROOT / "output"

# Transcribed from page 3 of the reference deck ("LEVELS DETAILS").
# (level label, [(space typology, units text, average, total)], gross floor area text)
PAGE_3_TABLE = [
    ("Level -1", [("Parking", "", None, None)], "538.40"),
    ("Level 0", [("Apart.A", "1", 72.80, 72.80), ("Studio", "2", 44.15, 88.30)], "411.02"),
    ("(Level 1)x4", [("Apart.A", "1x4", 72.80, 291.20), ("Apart.B", "1x4", 110.00, 440.00),
                     ("Studio", "2x4", 44.15, 353.20)], "(440.50)x4"),
    ("Level 5", [("Penthouse", "1", 180.10, 180.10)], "336.20"),
]

# The deck's short names for sale.json's typology ids (naming only).
PAGE_3_NAME_BY_TYPOLOGY = {
    "apartment_A": "Apart.A",
    "apartment_B": "Apart.B",
    "studio": "Studio",
    "penthouse": "Penthouse",
}


def _fixture_envelope():
    """The hand-built Dar Sala envelope, kept in ONE place: tests/test_massing.py."""
    spec = importlib.util.spec_from_file_location("test_massing", ROOT / "tests" / "test_massing.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.DAR_SALA_FIXTURE_ENVELOPE


def build_reference_table():
    """Returns (LevelsDetails, DevelopmentProgram) for the Dar Sala reference case."""
    envelope = _fixture_envelope()
    zoning = load_zoning_config_from_city_csv(ZONE_CSV, "Tabriquet")
    # Site figures from page 2 of the deck: L = 25.4 m, l = 20 m, 509 m2.
    parcel = RectangularParcel(width_m=20.0, depth_m=25.4, area_sqm=509.0)
    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, "sale")
    intention = "residential_mid_market"
    massing = compute_massing_program(envelope, unit_mix, intention)
    program = build_development_program(
        plot=PlotInfo(
            plot_id=REFERENCE_ID, city="Salé", neighbourhood="Tabriquet",
            zone_code="Sale-Tabriquet-TOD", area_m2=parcel.area_sqm,
            width_m=parcel.width_m, depth_m=parcel.depth_m,
        ),
        parcel=parcel, zoning=zoning,
        zoning_source=str(ZONE_CSV.relative_to(ROOT)),
        envelope=envelope, unit_mix=unit_mix,
        unit_mix_source=f"{UNIT_MIX_DIR.relative_to(ROOT)}/sale.json",
        project_intention=intention, massing=massing,
    )
    table = build_levels_details(program)
    table = dataclasses.replace(table, notes=[
        "REFERENCE COMPARISON, not a zoning result: the building size (6 levels, "
        "440.50 m2 per floor) is the real Dar Sala outcome entered by hand, because "
        "the zoning model does not reproduce Dar Sala's height.",
        *table.notes,
    ])
    return table, program


def compare_with_page_3(table) -> list[str]:
    """Every cell where our table differs from the architect's page-3 table."""
    diffs: list[str] = []
    ours = {row.level_label: row for row in table.rows}
    for label, ref_lines, ref_gross in PAGE_3_TABLE:
        row = ours.get(label)
        if row is None:
            diffs.append(f"{label}: row missing in ours (ours has {sorted(ours)})")
            continue
        if row.gross_floor_area_text != ref_gross:
            diffs.append(f"{label} / Total Gross Floor Area: page 3 = {ref_gross}, "
                         f"ours = {row.gross_floor_area_text}")
        our_lines = {
            PAGE_3_NAME_BY_TYPOLOGY.get(l.typology_id, l.space_typology): l for l in row.lines
        }
        for name, units, avg, total in ref_lines:
            line = our_lines.pop(name, None)
            if line is None:
                diffs.append(f"{label} / {name}: line missing in ours")
                continue
            if line.units_text != units:
                diffs.append(f"{label} / {name} / Units: page 3 = {units}, ours = {line.units_text}")
            if line.average_area_m2 != avg:
                diffs.append(f"{label} / {name} / Average: page 3 = {avg}, ours = {line.average_area_m2}")
            if line.total_area_m2 != total:
                diffs.append(f"{label} / {name} / Total: page 3 = {total}, ours = {line.total_area_m2}")
        for name, line in our_lines.items():
            diffs.append(f"{label} / {name}: in ours ({line.units_text} unit(s)), not on page 3")
    for label in ours:
        if label not in {r[0] for r in PAGE_3_TABLE}:
            diffs.append(f"{label}: row in ours, not on page 3")
    return diffs


def main() -> int:
    table, _ = build_reference_table()
    print(render_levels_details_text(table))
    diffs = compare_with_page_3(table)
    print(f"\nDifferences from page 3: {len(diffs)}")
    for d in diffs:
        print(f"  - {d}")
    OUTPUT_DIR.mkdir(exist_ok=True)
    out = OUTPUT_DIR / f"{REFERENCE_ID}.levels_details.html"
    out.write_text(
        render_levels_details_html(table, title="Dar Sala — reference comparison with page 3"),
        encoding="utf-8",
    )
    print(f"Written: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
