"""
Dar.AI — Architectural Proposal Agent
Clean & Readable report generator: takes one plot_id, finds it across
data/plots/morocco/<city>/*.csv, loads the matching zoning row from
data/zones/morocco/<city>.csv, runs the envelope calculator, and writes
a clean, readable JSON to output/<plot_id>.json.

Usage:
    python3 scripts/generate_plot_report.py CASA-MAA-001
"""

import csv
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import RectangularParcel, compute_buildable_envelope
from dar_ai.config_loader import load_zoning_config_from_city_csv

PLOTS_DIR = ROOT / "data" / "plots" / "morocco"
ZONES_DIR = ROOT / "data" / "zones" / "morocco"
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


def describe_binding_constraint(env, cos_calc: float, ces_calc: float) -> str:
    if env.binding_constraint == "gfa":
        return (
            f"COS {cos_calc} limits total floor area to {env.max_gfa_m2:g}m². "
            f"With a {env.footprint_area_m2:g}m² footprint ({env.footprint_source}-bound), "
            f"only R+{env.max_floors_by_gfa} is achievable. The zone technically "
            f"allows up to R+{env.max_floors_by_height}, but the floor-area limit "
            f"is reached first."
        )
    return (
        f"The zone's height/floor-count cap of R+{env.max_floors_by_height} is "
        f"reached before the COS {cos_calc} floor-area allowance ({env.max_gfa_m2:g}m²) "
        f"is used up (that would support up to R+{env.max_floors_by_gfa})."
    )


def build_report(plot_id: str) -> dict:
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

    current_floors = plot.get("current_floors") or None
    current_gfa = plot.get("current_gfa_sqm") or None
    current_utilization_pct = None
    if current_gfa:
        current_utilization_pct = round(100 * float(current_gfa) / env.max_gfa_m2, 1)

    return {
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
            "max_floors_label": f"R+{env.max_levels}",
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
    }


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 scripts/generate_plot_report.py <PLOT_ID>")
        sys.exit(1)

    plot_id = sys.argv[1]
    report = build_report(plot_id)

    OUTPUT_DIR.mkdir(exist_ok=True)
    out_path = OUTPUT_DIR / f"{plot_id}.json"
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    print(f"Written: {out_path}")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()