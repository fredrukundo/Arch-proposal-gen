"""
Dar.AI — Architectural Proposal Agent
Clean & Readable report generator: takes one plot_id, finds it across
data/plots/morocco/<city>/*.csv, loads the matching zoning row from
data/zones/morocco/<city>.csv, runs the envelope calculator (Step 2),
then loads that city's unit-mix convention table and runs the massing
engine (Step 3), writing a clean, readable JSON to output/<plot_id>.json.

Also writes the two machine-readable contracts built from the same run:
  output/<plot_id>.program.json -- Development Program (Phase A/B packaged,
                                   nothing recomputed; dar_ai/development_program.py)
  output/<plot_id>.brief.json   -- Architectural Design Brief (Phase C1: program +
                                   data/arch_rules/affordable_midrise.json rules;
                                   dar_ai/design_brief.py), QC Layer 1 checked

And the page-3 "LEVELS DETAILS" table arranged from the same program
(dar_ai/levels_details.py -- presentation only, nothing recomputed):
  output/<plot_id>.levels_details.html / .levels_details.json

Usage:
    python3 scripts/generate_plot_report.py CASA-MAA-001

Step 3 note: the project_intention used is whichever one the city's own
unit-mix convention table defines a ratio target for (each city currently
defines exactly one — "residential_mid_market" for Sale, seeded from the
real Dar Sala project; "residential_affordable" for the other 8, Daba.Dar's
company estimate). This is never hardcoded here — it's read from the data,
so a city's report always reflects whatever project_intention that city's
own convention table actually supports.
"""

import csv
import json
import re
import sys
import unicodedata
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import (
    RectangularParcel,
    compute_buildable_envelope,
    compute_massing_program,
    load_unit_mix_convention,
)
from dar_ai.config_loader import load_zoning_config_from_city_csv
from dar_ai.design_brief import (
    build_design_brief,
    design_brief_to_dict,
    load_arch_rules,
    validate_design_brief,
)
from dar_ai.development_program import (
    PlotInfo,
    build_development_program,
    development_program_to_dict,
)
from dar_ai.levels_details import (
    build_levels_details,
    levels_details_to_dict,
    render_levels_details_html,
)

PLOTS_DIR = ROOT / "data" / "plots" / "morocco"
ZONES_DIR = ROOT / "data" / "zones" / "morocco"
UNIT_MIX_DIR = ROOT / "data" / "unit_mix" / "morocco"
ARCH_RULES_PATH = ROOT / "data" / "arch_rules" / "affordable_midrise.json"
OUTPUT_DIR = ROOT / "output"


def slugify(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name)
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "_", ascii_name.lower()).strip("_")


def find_plot(plot_id: str) -> dict:
    """Scans every CSV under data/plots/morocco/*/*.csv for a matching plot_id."""
    for csv_path in sorted(PLOTS_DIR.glob("*/*.csv")):
        with csv_path.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row.get("plot_id") == plot_id:
                    return row
    raise ValueError(
        f"No plot found with plot_id='{plot_id}' under {PLOTS_DIR}/*/*.csv"
    )


def r_plus_label(levels_incl_ground: int) -> str:
    """Moroccan "R+N" label for a count of above-ground levels INCLUDING the
    ground floor: R+N = ground floor + N upper floors = N+1 levels (user
    confirmation 2026-11-10; same reading as Decree 2-14-499 §3.7.1.1 §2,
    "plus de 4 étages sur rez-de-chaussée (à partir de R+5)"). So 4 levels
    is R+3. Before 2026-11-10 this report mislabelled N levels as "R+N"."""
    return f"R+{levels_incl_ground - 1}"


def _levels_text(levels_incl_ground: int) -> str:
    return f"{levels_incl_ground} levels incl. ground ({r_plus_label(levels_incl_ground)})"


def describe_binding_constraint(env, cos_calc: float, ces_calc: float) -> str:
    if env.binding_constraint == "gfa":
        return (
            f"COS {cos_calc} limits total floor area to {env.max_gfa_m2:g}m². "
            f"With a {env.footprint_area_m2:g}m² footprint ({env.footprint_source}-bound), "
            f"only {_levels_text(env.max_floors_by_gfa)} are achievable. The zone's "
            f"height/floor-count cap as digitized ({env.max_floors_by_height} levels) is "
            f"higher, but the floor-area limit is reached first."
        )
    return (
        f"The zone's height/floor-count cap as digitized ({env.max_floors_by_height} "
        f"levels) is reached before the COS {cos_calc} floor-area allowance "
        f"({env.max_gfa_m2:g}m²) is used up (that would support "
        f"{_levels_text(env.max_floors_by_gfa)})."
    )


def _m2_keys_to_sqm(obj):
    """Recursively renames any dict key ending in '_m2' to end in '_sqm',
    matching this report's existing convention (env.footprint_area_m2 ->
    "footprint_sqm", etc.) — applied to the massing program's dataclasses so
    the added section reads consistently with the rest of the report."""
    if isinstance(obj, dict):
        return {
            (k[:-3] + "_sqm" if k.endswith("_m2") else k): _m2_keys_to_sqm(v)
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_m2_keys_to_sqm(v) for v in obj]
    return obj


def describe_massing_program(massing) -> str:
    parts = [
        f"{massing.total_units} units across {len(massing.levels)} levels "
        f"({massing.total_gfa_m2:g}m² total GFA)."
    ]
    commercial = [l for l in massing.levels if l.commercial_area_m2]
    if commercial:
        parts.append(
            f"The ground floor is fully commercial ({commercial[0].commercial_area_m2:g}m² "
            f"gross, including the stair core and entrance for the flats above) and has no flats."
        )
    if massing.penthouse_strategy != "none":
        parts.append("Top floor uses a penthouse / green-roof strategy.")
    if massing.overall_readiness != "available_structured":
        parts.append(
            f"Some inputs behind this unit mix are '{massing.overall_readiness}' "
            f"rather than fully validated market data — treat unit counts as indicative."
        )
    parts.extend(massing.limitations)
    return " ".join(parts)


def build_report(plot_id: str):
    """Returns (readable report dict, DevelopmentProgram) from one Phase A + B run."""
    plot = find_plot(plot_id)
    city = plot["city"]
    neighbourhood = plot["neighbourhood"]

    zone_csv = ZONES_DIR / f"{slugify(city)}.csv"
    zoning = load_zoning_config_from_city_csv(zone_csv, neighbourhood)

    parcel = RectangularParcel(
        width_m=float(plot["width_m"]),
        depth_m=float(plot["depth_m"]),
        area_sqm=float(plot["area_sqm"]),
    )
    env = compute_buildable_envelope(parcel, zoning)

    unit_mix = load_unit_mix_convention(UNIT_MIX_DIR, city)
    project_intention = (
        unit_mix.unit_mix_ratio_targets[0].project_intention
        if unit_mix.unit_mix_ratio_targets
        else "residential"
    )
    massing = compute_massing_program(env, unit_mix, project_intention)

    current_floors = plot.get("current_floors") or None
    current_gfa = plot.get("current_gfa_sqm") or None
    current_utilization_pct = None
    if current_gfa:
        current_utilization_pct = round(100 * float(current_gfa) / env.max_gfa_m2, 1)

    program = build_development_program(
        plot=PlotInfo(
            plot_id=plot_id,
            city=city,
            neighbourhood=neighbourhood,
            zone_code=plot.get("zone_code", ""),
            area_m2=parcel.area_sqm,
            width_m=parcel.width_m,
            depth_m=parcel.depth_m,
            lat=float(plot["lat"]),
            lng=float(plot["lng"]),
            geometry_source=parcel.geometry_source,
        ),
        parcel=parcel,
        zoning=zoning,
        zoning_source=str(zone_csv.relative_to(ROOT)),
        envelope=env,
        unit_mix=unit_mix,
        unit_mix_source=f"{UNIT_MIX_DIR.relative_to(ROOT)}/{slugify(city)}.json",
        project_intention=project_intention,
        massing=massing,
    )

    report = {
        "project": "Dar.AI — Feasibility Engine",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "plot": {
            "plot_id": plot_id,
            "city": city,
            "neighbourhood": neighbourhood,
            "zone_code": plot.get("zone_code", ""),
            "area_sqm": float(plot["area_sqm"]),
            "width_m": float(plot["width_m"]),
            "depth_m": float(plot["depth_m"]),
            "coordinates": {"lat": float(plot["lat"]), "lng": float(plot["lng"])},
            "current_floors": int(current_floors) if current_floors else None,
            "current_gfa_sqm": float(current_gfa) if current_gfa else None,
        },
        "zoning_used": {
            "cos_calc": zoning.cos_calc,
            "ces_calc": zoning.ces_calc,
            "max_height_m": zoning.max_height_m,
            "zone_max_levels": zoning.max_levels,
            "setbacks_m": {
                "front": zoning.setbacks.front_m,
                "rear": zoning.setbacks.rear_m,
                "side": zoning.setbacks.side_m,
            },
        },
        "what_you_can_build": {
            "governing_footprint_sqm": env.footprint_area_m2,
            "footprint_governed_by": env.footprint_source,
            "ces_footprint_sqm": env.ces_footprint_m2,
            "setback_footprint_sqm": env.setback_footprint_m2,
            "max_gfa_sqm": env.max_gfa_m2,
            "max_floors": env.max_levels,
            "max_floors_label": r_plus_label(env.max_levels),
            "max_floors_note": "max_floors counts above-ground levels INCLUDING the ground floor; R+N = N+1 levels.",
            "realized_height_m": env.realized_height_m,
            "zone_height_cap_m": env.max_height_m,
            "binding_constraint": env.binding_constraint,
            "explanation": describe_binding_constraint(env, zoning.cos_calc, zoning.ces_calc),
        },
        "current_state": {
            "current_floors": int(current_floors) if current_floors else None,
            "current_gfa_sqm": float(current_gfa) if current_gfa else None,
            "current_utilization_pct": current_utilization_pct,
        },
        "confidence": env.confidence,
        "massing_program": {
            "unit_mix_convention_used": {
                "city": unit_mix.city,
                "project_intention": project_intention,
            },
            **_m2_keys_to_sqm(asdict(massing)),
            "explanation": describe_massing_program(massing),
        },
    }
    return report, program


def write_json(path: Path, data: dict) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 scripts/generate_plot_report.py <PLOT_ID>")
        sys.exit(1)

    plot_id = sys.argv[1]
    report, calculated = build_report(plot_id)
    # the floor plan may add flats in leftover area (dar_ai/plan_adjustment.py):
    # the program, brief and Levels Details written below are the PLAN-ADJUSTED
    # ones; the report keeps the calculation's own count beside them
    from dar_ai.plan_adjustment import run_design
    run = run_design(calculated, load_arch_rules(ARCH_RULES_PATH))
    program, brief = run.program, run.brief
    report["plan_adjustment"] = {
        "calculated_total_units": calculated.total_units,
        "plan_total_units": program.total_units,
        "added_by_the_plan": [
            {"typology_id": t, "label": label, "flats": n, "net_area_m2_each": area}
            for t, label, n, area in run.added
        ],
        "explanation": ("Flats the drawn floor plan fits in floor area the unit calculation left "
                        "over (dar_ai/plan_adjustment.py). Estimated; for the architect to confirm."
                        if run.added else "The floor plan adds no flat."),
    }
    qc_errors = validate_design_brief(brief, program)
    if qc_errors:
        print("Design Brief failed QC Layer 1:\n  " + "\n  ".join(qc_errors))
        sys.exit(1)

    OUTPUT_DIR.mkdir(exist_ok=True)
    out_path = OUTPUT_DIR / f"{plot_id}.json"
    write_json(out_path, report)
    write_json(OUTPUT_DIR / f"{plot_id}.program.json", development_program_to_dict(program))
    write_json(OUTPUT_DIR / f"{plot_id}.brief.json", design_brief_to_dict(brief))
    levels_table = build_levels_details(program)
    write_json(OUTPUT_DIR / f"{plot_id}.levels_details.json", levels_details_to_dict(levels_table))
    (OUTPUT_DIR / f"{plot_id}.levels_details.html").write_text(
        render_levels_details_html(levels_table), encoding="utf-8"
    )

    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"Written: {out_path}")
    print(f"Written: {OUTPUT_DIR / f'{plot_id}.program.json'}")
    print(f"Written: {OUTPUT_DIR / f'{plot_id}.brief.json'}")
    print(f"Written: {OUTPUT_DIR / f'{plot_id}.levels_details.html'} (+ .json)")
    if brief.review.requires_architect_review:
        print("Design Brief flagged for architect review:\n  - "
              + "\n  - ".join(brief.review.reasons))


if __name__ == "__main__":
    main()