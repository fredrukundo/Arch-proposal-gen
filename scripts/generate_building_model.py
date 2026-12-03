"""
Dar.AI -- the 3D massing model of one plot's building, and its isometric view.

Runs the chain for the plot (zoning envelope, unit program, design brief,
floor plan), stacks the above-ground levels into a model (window openings
come from the generated floor plan) and draws the isometric view in Python.
With --rhino, Rhino also builds the solids, saves a 3D file and captures a
shaded picture (opens a Rhino window for about 15 s).

Writes into output/:
  <plot_id>.model.svg        the isometric view, drawn by Python
  <plot_id>.elevations.svg   the street and rear elevations, drawn by Python
  <plot_id>.model.json       the model: every level, its height and windows
  <plot_id>.model.3dm        the 3D model, built by Rhino               (--rhino)
  <plot_id>.model.png        a shaded isometric picture from Rhino      (--rhino)
  <plot_id>.model.street.png / .model.rear.png   straight-on pictures   (--rhino)

Exit code: 0 = model built, 1 = no model could be built for this plot,
2 = --rhino was asked and Rhino did not complete.

Usage:
    python3 scripts/generate_building_model.py <PLOT_ID> [--rhino] [--keep-job]
"""

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import build_design_brief, load_arch_rules
from dar_ai.building_model import (
    build_building_model,
    build_rhino_model_job,
    building_model_to_dict,
    render_elevations_svg,
    render_isometric_svg,
)
from dar_ai.floorplan_generator import generate_geometry_result
from dar_ai.rhino_runner import RhinoRunError, run_rhino_script

ARCH_RULES_PATH = ROOT / "data" / "arch_rules" / "affordable_midrise.json"
OUTPUT_DIR = ROOT / "output"
RHINO_SCRIPT = ROOT / "rhino" / "build_model.py"


def build_model(plot_id: str):
    """Returns (BuildingModel, DesignBrief, FloorLayout) for one plot."""
    spec = importlib.util.spec_from_file_location(
        "generate_plot_report", ROOT / "scripts" / "generate_plot_report.py"
    )
    report_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(report_mod)
    _, program = report_mod.build_report(plot_id)
    from dar_ai.plan_adjustment import run_design
    run = run_design(program, load_arch_rules(ARCH_RULES_PATH))
    return build_building_model(run.brief, run.layouts[0]), run.brief, run.layouts[0]


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    use_rhino = "--rhino" in sys.argv[1:]
    if len(args) != 1:
        print(__doc__)
        return 1
    plot_id = args[0]

    model, brief, _ = build_model(plot_id)
    OUTPUT_DIR.mkdir(exist_ok=True)
    svg_path = OUTPUT_DIR / f"{plot_id}.model.svg"
    svg_path.write_text(
        render_isometric_svg(model, brief, f"{plot_id} — isometric view (massing model)"),
        encoding="utf-8",
    )
    elevations_path = OUTPUT_DIR / f"{plot_id}.elevations.svg"
    elevations_path.write_text(
        render_elevations_svg(model, brief, f"{plot_id} — street and rear elevations (massing model)"),
        encoding="utf-8",
    )
    json_path = OUTPUT_DIR / f"{plot_id}.model.json"
    json_path.write_text(json.dumps(building_model_to_dict(model), indent=2, ensure_ascii=False),
                         encoding="utf-8")

    if model.built:
        print(f"{plot_id}: {model.width_m:g} m along the street x {model.depth_m:g} m deep x "
              f"{model.height_m:g} m high, {len(model.levels)} levels")
        for lvl in model.levels:
            print(f"  Level {lvl.level}: {lvl.kind:10s} {lvl.z0:5.2f} to {lvl.z1:5.2f} m, "
                  f"{len(lvl.windows)} window(s)")
        for note in model.notes:
            print(f"  NOTE {note}")
    else:
        print(f"{plot_id}: 3D model NOT built:")
        for reason in model.reasons:
            print(f"  - {reason}")
    print(f"Written: {svg_path}")
    print(f"Written: {elevations_path}")
    print(f"Written: {json_path}")
    if not model.built:
        return 1

    if use_rhino:
        job = build_rhino_model_job(model, brief)
        job["file_stem"] = f"{plot_id}.model"
        try:
            run = run_rhino_script(RHINO_SCRIPT, job, OUTPUT_DIR)
        except RhinoRunError as e:
            print(f"Rhino: {e}")
            return 2
        # The job file is what was handed to Rhino. It is temporary; --keep-job
        # keeps a copy so you can read exactly what Rhino was told to build.
        job_file = OUTPUT_DIR / "rhino_job.json"
        if "--keep-job" in sys.argv[1:] and job_file.exists():
            kept = OUTPUT_DIR / f"{plot_id}.model.rhino_job.json"
            kept.unlink(missing_ok=True)
            job_file.rename(kept)
            print(f"Kept the Rhino job file: {kept}")
        job_file.unlink(missing_ok=True)
        inside = run["inside_rhino"]
        ok = bool(inside and inside.get("all_ok"))
        print(f"Rhino: closed by itself={run['rhino_closed_by_itself']} after {run['seconds']}s, "
              f"all steps ok={ok}")
        if inside:
            for s in inside["steps"]:
                print(f"  {'OK  ' if s['ok'] else 'FAIL'} {s['step']}: {s['detail']}")
        if not ok:
            if not run["rhino_closed_by_itself"]:
                print("Rhino did not close in time. If it shows a licence or sign-in window, "
                      "complete it and run again. Rhino was left open.")
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
