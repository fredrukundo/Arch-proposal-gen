"""
Dar.AI -- the "Architectural Proposal" sheet for one plot (the equivalent of
page 3 of the reference deck).

Runs the whole chain for the plot (zoning envelope, unit program, design
brief, LEVELS DETAILS table, floor plan, floor-plan checks, 3D massing model)
and lays the results out on one landscape sheet: floor plan, LEVELS DETAILS,
isometric view, schematic section, site plan, key figures, room schedule and
a status panel.

Writes into output/:
  <plot_id>.proposal.svg   the sheet (open in a web browser)
  <plot_id>.proposal.pdf   the same sheet as a one-page PDF
  <plot_id>.proposal.png   a picture of the sheet

The PDF and PNG are made with the Edge or Chrome browser already on the PC,
running hidden (no window). If neither is found, only the SVG is written.

Exit code: 0 = sheet written and no failed floor-plan check, 1 = sheet
written but a check failed (including "floor plan could not be generated").

Usage:
    python3 scripts/generate_proposal_sheet.py <PLOT_ID> [--title "Project name"]
"""

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import (
    build_design_brief,
    build_levels_details,
    load_arch_rules,
    parse_geometry_result,
    run_floorplan_qc,
)
from dar_ai.building_model import build_building_model
from dar_ai.floorplan_generator import generate_geometry_result
from dar_ai.proposal_sheet import SHEET_H, SHEET_W, render_proposal_sheet_svg

ARCH_RULES_PATH = ROOT / "data" / "arch_rules" / "affordable_midrise.json"
OUTPUT_DIR = ROOT / "output"
BROWSERS = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
]


def build_sheet(plot_id: str, title: str | None = None):
    """Returns (svg text, QC report, floor layout) for one plot."""
    spec = importlib.util.spec_from_file_location(
        "generate_plot_report", ROOT / "scripts" / "generate_plot_report.py"
    )
    report_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(report_mod)
    _, calculated = report_mod.build_report(plot_id)
    from dar_ai.plan_adjustment import run_design
    run = run_design(calculated, load_arch_rules(ARCH_RULES_PATH))
    program, brief, result, layouts = run.program, run.brief, run.result, run.layouts
    levels = build_levels_details(program)
    qc = run_floorplan_qc(parse_geometry_result(result, brief), brief)
    model = build_building_model(brief, layouts[0])
    svg = render_proposal_sheet_svg(program, brief, levels, layouts[0], qc, title, model)
    return svg, qc, layouts[0]


def export_pdf_and_png(svg: str, stem: Path) -> list[Path]:
    """Print the sheet to PDF and PNG with a hidden browser. Returns the files written."""
    browser = next((b for b in BROWSERS if b.exists()), None)
    if browser is None:
        return []
    def named(extension: str) -> Path:        # "<plot>.proposal" already contains a dot
        return stem.with_name(stem.name + extension)

    wrapper = named(".print.html")
    wrapper.write_text(
        "<!doctype html><html><head><meta charset='utf-8'><style>"
        f"@page {{ size: {SHEET_W}px {SHEET_H}px; margin: 0 }} "
        "html, body { margin: 0; padding: 0 } svg { display: block }"
        f"</style></head><body>{svg}</body></html>",
        encoding="utf-8",
    )
    written = []
    jobs = [
        (named(".pdf"), [f"--print-to-pdf={named('.pdf')}", "--no-pdf-header-footer"]),
        (named(".png"), [f"--screenshot={named('.png')}",
                                    f"--window-size={SHEET_W},{SHEET_H}", "--hide-scrollbars"]),
    ]
    try:
        for target, flags in jobs:
            target.unlink(missing_ok=True)
            subprocess.run(
                [str(browser), "--headless", "--disable-gpu", *flags, wrapper.as_uri()],
                capture_output=True, timeout=90,
            )
            if target.exists():
                written.append(target)
    finally:
        wrapper.unlink(missing_ok=True)
    return written


def main() -> int:
    args = sys.argv[1:]
    title = None
    if "--title" in args:
        i = args.index("--title")
        title = args[i + 1]
        del args[i:i + 2]
    if len(args) != 1:
        print(__doc__)
        return 1
    plot_id = args[0]

    svg, qc, layout = build_sheet(plot_id, title)
    OUTPUT_DIR.mkdir(exist_ok=True)
    stem = OUTPUT_DIR / f"{plot_id}.proposal"
    svg_path = stem.with_name(stem.name + ".svg")
    svg_path.write_text(svg, encoding="utf-8")
    print(f"Written: {svg_path}")
    extra = export_pdf_and_png(svg, stem)
    for path in extra:
        print(f"Written: {path}")
    if not extra:
        print("No Edge or Chrome browser found: the PDF and PNG were not made (the SVG is complete).")
    print(f"Floor plan: {'generated' if layout.placed else 'NOT generated'}. "
          f"Checks: {'PASSED' if qc.passed else 'FAILED'} "
          f"({qc.fail_count} fail, {qc.warning_count} warning)")
    return 0 if qc.passed else 1


if __name__ == "__main__":
    sys.exit(main())
