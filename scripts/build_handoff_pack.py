"""
Dar.AI -- Phase C2 hand-off pack for the Grasshopper designer.

Regenerates the Development Program + Design Brief for each plot (by running
scripts/generate_plot_report.py, so nothing is computed here), copies the
briefs into handoff/c2_grasshopper/briefs/, and writes
handoff/c2_grasshopper/program_summary.md -- a per-floor table of units and
unallocated area, READ from the generated program/brief JSON.

REPORTING ONLY. The one derived figure is "unallocated %" =
unallocated_net_area_m2 / net_sellable_area_m2, both copied from the
Development Program. No zoning, unit or rule value is calculated or changed.

Usage:
    python3 scripts/build_handoff_pack.py                 # the 3 Phase A benchmarks
    python3 scripts/build_handoff_pack.py CASA-MAA-002 ...
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "output"
PACK_DIR = ROOT / "handoff" / "c2_grasshopper"
DEFAULT_PLOTS = ["CASA-MAA-001", "CASA-MAA-002", "CASA-MAA-003"]


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _fmt(x) -> str:
    return "-" if x is None else f"{x:g}"


def _units_text(units: list[dict], key: str) -> str:
    if not units:
        return "-"
    return ", ".join(f"{u['count']} x {u[key]} ({u['avg_area_m2']:g} m2)" for u in units)


def plot_section(plot_id: str) -> str:
    program = _load(OUTPUT_DIR / f"{plot_id}.program.json")
    brief = _load(OUTPUT_DIR / f"{plot_id}.brief.json")
    site, bld, core = brief["site"], brief["building"], brief["rules"]["core"]
    prov = program["provenance"]

    lines = [
        f"## {plot_id}",
        "",
        f"- Plot: {_fmt(site['street_frontage_m'])} m street frontage x "
        f"{_fmt(site['front_to_back_m'])} m front to back, {_fmt(site['area_m2'])} m2 (stated area)",
        f"- Buildable rectangle (after setbacks): {_fmt(site['buildable_street_frontage_m'])} m "
        f"along the street x {_fmt(site['buildable_front_to_back_m'])} m front to back",
        f"- Footprint: {_fmt(site['footprint_area_m2'])} m2, governed by `{site['footprint_source']}`",
        f"- Above-ground levels (incl. ground): {bld['above_ground_levels']}, "
        f"floor-to-floor {_fmt(bld['floor_to_floor_m'])} m, underground: {bld['has_underground']}",
        f"- Core rules resolved for this height: stairs = {core['stair_count']['value']}, "
        f"elevator required = {core['elevator_required']['value']}, core "
        f"{_fmt(core['core_width_m']['value'])} x {_fmt(core['core_depth_m']['value'])} m "
        f"({core['core_width_m']['status']})",
        f"- Total units: {program['total_units']} ({_units_by_typology(program)})",
        f"- Phase A validation: `{prov['phase_a_validation']}`; unit-mix readiness: "
        f"`{prov['unit_mix_readiness']}`",
        "- Architect-review reasons:",
        *[f"  - {r}" for r in brief["review"]["reasons"]],
        "",
        "| Level | Role | Gross m2 | Net m2 | Units | Allocated m2 | Unallocated m2 | Unallocated % of net |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for lvl in program["levels"]:
        net, unalloc = lvl["net_sellable_area_m2"], lvl["unallocated_net_area_m2"]
        pct = "-" if not net or unalloc is None else f"{100 * unalloc / net:.0f}%"
        if lvl.get("commercial_gross_area_m2"):
            lines.append(
                f"| {lvl['level']} | {lvl['level_role']} | {_fmt(lvl['gross_floor_area_m2'])} | - | "
                f"none: fully commercial, {_fmt(lvl['commercial_gross_area_m2'])} m2 gross "
                f"(incl. stair core and entrance) | - | - | - |"
            )
            continue
        lines.append(
            f"| {lvl['level']} | {lvl['level_role']} | {_fmt(lvl['gross_floor_area_m2'])} | "
            f"{_fmt(net)} | {_units_text(lvl['units'], 'typology')} | "
            f"{_fmt(lvl['allocated_unit_area_m2'])} | {_fmt(unalloc)} | {pct} |"
        )
    lines.append("")
    return "\n".join(lines)


def _units_by_typology(program: dict) -> str:
    return ", ".join(f"{n} x {t}" for t, n in program["units_by_typology"].items())


# --- Illustrative Geometry Result sample --------------------------------------
# A hand-specified ILLUSTRATION of the return file's format, rebuilt from the
# brief so it can never drift from it. It is NOT Grasshopper output and NOT a
# design. Everything not copied from the brief is one of the placeholders
# below, which have no design meaning.
SAMPLE_PLOT = "CASA-MAA-002"
SAMPLE_PLACEHOLDER_TRAVEL_DISTANCE_M = 5.0
SAMPLE_PLACEHOLDER_UNIT_DEPTH_M = 7.0
# Which rooms each unit contains is copied from the brief's room lists
# (unit_modules[].room_program); each room is given the brief's MINIMUM size
# for its kind. An open kitchen zone ("kitchen_open") takes the studio
# kitchen's minimum area and the kitchen's minimum width. Since schema 1.1:
# kitchens and habitable rooms open onto the facade, bathrooms and WCs onto
# one ventilation shaft per unit of the minimum section; a room's depth from
# its window is a placeholder.
SAMPLE_PLACEHOLDER_ROOM_DEPTH_M = 4.0


def build_sample_result(plot_id: str) -> dict:
    brief = _load(OUTPUT_DIR / f"{plot_id}.brief.json")
    rules = {f: {k: v["value"] for k, v in fam.items()} for f, fam in brief["rules"].items()}
    room_rules = rules["room_rules"]
    window_ratio = rules["daylight_openings"]["min_window_to_floor_area_ratio"]

    room_programs = {
        m["typology_id"]: m["room_program"]["rooms"] for m in brief["unit_modules"]
    }

    def rooms_of(typology_id: str) -> list[str]:
        """Result room types for one unit, from the brief's room list."""
        names = []
        for entry in room_programs[typology_id]:
            name = entry["room_type"]
            if name == "kitchen" and entry.get("enclosed") is False:
                name = "kitchen_open"
            names.extend([name] * entry["count"])
        return names

    lit = set(rules["daylight_openings"]["rooms_requiring_facade_opening"]) | {"kitchen_open"}
    kitchen_window = rules["daylight_openings"]["kitchen_min_window_area_m2"]

    def room(room_type: str) -> dict:
        if room_type == "kitchen_open":
            area = room_rules["studio_kitchen_min_area_m2"]
            width = room_rules["kitchen_min_width_m"]
        else:
            area = room_rules[f"{room_type}_min_area_m2"]
            width = room_rules[f"{room_type}_min_width_m"]
        facade = room_type in lit
        window = round(area * window_ratio, 2) if facade else 0
        if room_type in ("kitchen", "kitchen_open"):
            window = max(window, kitchen_window)
        return {
            "room_type": room_type, "area_m2": area, "min_width_m": width,
            "has_facade_opening": facade,
            "window_area_m2": window,
            "opens_onto": "facade" if facade else "shaft",
            "depth_from_window_m": SAMPLE_PLACEHOLDER_ROOM_DEPTH_M if facade else None,
        }

    shaft = {"width_m": rules["daylight_openings"]["ventilation_shaft_min_width_m"],
             "depth_m": rules["daylight_openings"]["ventilation_shaft_min_depth_m"]}

    level = next(l for l in brief["levels"] if l["level_role"] == "typical_floor")
    units = []
    for req in level["units"]:
        for _ in range(req["count"]):
            units.append({
                "unit_id": f"L{level['level']}-U{len(units) + 1:02d}",
                "typology_id": req["typology_id"],
                "net_area_m2": req["target_net_area_m2"],
                "connected_to_circulation": True,
                "travel_distance_to_stair_m": SAMPLE_PLACEHOLDER_TRAVEL_DISTANCE_M,
                "depth_from_facade_m": SAMPLE_PLACEHOLDER_UNIT_DEPTH_M,
                "rooms": [room(t) for t in rooms_of(req["typology_id"])],
                "has_entrance_door": True,
                "ventilation_shafts": [shaft],
            })

    site = brief["site"]
    frontage, front_to_back = site["buildable_street_frontage_m"], site["buildable_front_to_back_m"]
    return {
        "_sample_notes": [
            "ILLUSTRATION of the Geometry Result format, built by scripts/build_handoff_pack.py. "
            "NOT Grasshopper output and NOT a design.",
            "It only shows the shape of the file the definition must return for one level.",
            f"Copied from the brief ({plot_id}, level {level['level']}): footprint size, unit "
            "count/types and target net areas, stair count, elevator flag, core size, corridor "
            "typology and minimum width, room areas/widths (set to the brief's rule MINIMUMS "
            "where a rule exists) and window areas (room area x the brief's window ratio).",
            "Which rooms each unit contains is copied from the brief's room lists "
            "(unit_modules[].room_program).",
            "PLACEHOLDERS with no design meaning: travel_distance_to_stair_m, "
            "depth_from_facade_m, depth_from_window_m, and the single example outline.",
            "Schema 1.1: every kitchen, living room, bedroom and main room opens onto the "
            "facade; bathrooms and WCs onto one ventilation shaft per unit of the brief's "
            "minimum section; every unit has an entrance door.",
            "Room areas therefore do NOT add up to the unit net area. A real result must "
            "report what was actually drawn.",
            "Outlines are optional; only the footprint outline is shown, as a format example "
            "(x along the street, y front to back). The coordinate origin is not fixed yet.",
        ],
        "schema_version": "1.1",
        "brief_id": brief["brief_id"],
        "brief_schema_version": brief["schema_version"],
        "is_illustrative_sample": True,
        "generator": {"name": "illustrative sample (no Grasshopper definition exists yet)", "version": "0"},
        "generated_at": "2026-11-10T00:00:00+00:00",
        "levels": [{
            "level": level["level"],
            "level_role": level["level_role"],
            "footprint": {
                "width_m": frontage, "depth_m": front_to_back, "area_m2": site["footprint_area_m2"],
                "outline": [[0, 0], [frontage, 0], [frontage, front_to_back], [0, front_to_back]],
            },
            "core": {
                "stair_count": rules["core"]["stair_count"],
                "elevator_present": rules["core"]["elevator_required"],
                "width_m": rules["core"]["core_width_m"],
                "depth_m": rules["core"]["core_depth_m"],
                "components_fit_inside_core": True,
            },
            "circulation": {
                "corridor_typology": rules["circulation"]["corridor_typology"],
                "min_clear_width_m": rules["circulation"]["corridor_min_clear_width_m"],
            },
            "units": units, "overlaps": [], "unplaced_units": [], "warnings": [],
        }],
    }


def main() -> int:
    plots = sys.argv[1:] or DEFAULT_PLOTS
    briefs_dir = PACK_DIR / "briefs"
    briefs_dir.mkdir(parents=True, exist_ok=True)

    for plot_id in plots:
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "generate_plot_report.py"), plot_id],
            capture_output=True, text=True, encoding="utf-8",
        )
        if result.returncode != 0:
            print(f"FAILED generating {plot_id}:\n{result.stdout}\n{result.stderr}")
            return 1
        shutil.copyfile(OUTPUT_DIR / f"{plot_id}.brief.json", briefs_dir / f"{plot_id}.brief.json")

    summary = [
        "# Program summary for the sample briefs",
        "",
        "GENERATED by `scripts/build_handoff_pack.py` from `output/<plot_id>.program.json` "
        "and `.brief.json` -- do not hand-edit. Every number is copied from the Development "
        "Program / Design Brief; only the last column (unallocated / net) is derived here.",
        "",
        "Net m2 = gross x efficiency ratio x (1 - circulation allowance) (Phase B). Units "
        "are listed with their target net area after enlarging within their range. "
        "Unallocated = net area Phase B could not use even after adding units that fit and "
        "enlarging units to their maximum.",
        "",
        *[plot_section(p) for p in plots],
    ]
    out = PACK_DIR / "program_summary.md"
    out.write_text("\n".join(summary), encoding="utf-8")
    print(f"Written: {out}")
    print(f"Briefs copied to: {briefs_dir}")

    if SAMPLE_PLOT in plots:
        samples_dir = PACK_DIR / "samples"
        samples_dir.mkdir(exist_ok=True)
        sample_path = samples_dir / f"{SAMPLE_PLOT}.result.sample.json"
        sample_path.write_text(
            json.dumps(build_sample_result(SAMPLE_PLOT), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"Written: {sample_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
