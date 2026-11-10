"""
Dar.AI -- QC Layer 2: check a Geometry Result (what Grasshopper drew) against
a plot's Design Brief.

Loads the result (structure check first), runs the floor-plan checks in
dar_ai/floorplan_qc.py, prints the findings and writes
output/<plot_id>.qc.json. An illustrative sample is checked and printed but
NOT written to output/ (output/ is for real results only).

Exit code: 0 = no failed check, 1 = at least one failed check,
2 = the file is malformed or does not belong to this plot's brief.

Usage:
    python3 scripts/run_floorplan_qc.py <result.json> <plot_id>
"""

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import (
    GeometryResultError,
    build_design_brief,
    load_arch_rules,
    load_geometry_result,
    qc_report_to_dict,
    run_floorplan_qc,
)

ARCH_RULES_PATH = ROOT / "data" / "arch_rules" / "affordable_midrise.json"
OUTPUT_DIR = ROOT / "output"


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    result_path, plot_id = Path(sys.argv[1]), sys.argv[2]

    spec = importlib.util.spec_from_file_location(
        "generate_plot_report", ROOT / "scripts" / "generate_plot_report.py"
    )
    report_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(report_mod)
    _, program = report_mod.build_report(plot_id)
    brief = build_design_brief(program, load_arch_rules(ARCH_RULES_PATH))

    try:
        result = load_geometry_result(result_path, brief)
    except GeometryResultError as e:
        print(f"REJECTED (malformed, not checked): {e}")
        return 2

    report = run_floorplan_qc(result, brief)

    print(f"Floor-plan QC for brief '{report.brief_id}' -- level(s) {report.levels_checked}")
    if report.is_illustrative_sample:
        print("NOTE: illustrative sample -- format demonstration only, not evidence about a design.")
    print(f"Result: {'PASSED' if report.passed else 'FAILED'} "
          f"({report.fail_count} fail, {report.warning_count} warning)")
    for f in report.findings:
        rule = f" [{f.rule}, {f.rule_status}]" if f.rule else ""
        print(f"  {f.severity.upper():7s} level {f.level} {f.subject}: {f.message}{rule}")
    for w in report.generator_warnings:
        print(f"  GENERATOR WARNING {w}")
    print("Not checked:")
    for n in report.not_checked:
        print(f"  - {n}")
    if report.requires_architect_review:
        print("Architect review required:")
        for r in report.review_reasons:
            print(f"  - {r}")

    if not report.is_illustrative_sample:
        OUTPUT_DIR.mkdir(exist_ok=True)
        out = OUTPUT_DIR / f"{plot_id}.qc.json"
        out.write_text(json.dumps(qc_report_to_dict(report), indent=2, ensure_ascii=False),
                       encoding="utf-8")
        print(f"Written: {out}")
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
