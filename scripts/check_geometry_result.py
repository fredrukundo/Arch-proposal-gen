"""
Dar.AI -- check that a Geometry Result file (what Grasshopper returns) is
well-formed for a plot's Design Brief.

STRUCTURE ONLY: schema version, brief id, required fields, types, levels that
exist in the brief. It does not judge the design (QC Layer 2 is a later step).

Usage:
    python3 scripts/check_geometry_result.py <result.json> <plot_id>
    python3 scripts/check_geometry_result.py handoff/c2_grasshopper/samples/CASA-MAA-002.result.sample.json CASA-MAA-002
"""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dar_ai import GeometryResultError, build_design_brief, load_arch_rules, load_geometry_result

ARCH_RULES_PATH = ROOT / "data" / "arch_rules" / "affordable_midrise.json"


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
        print(f"REJECTED: {e}")
        return 1

    print(f"OK: well-formed Geometry Result for brief '{result.brief_id}' "
          f"(schema {result.schema_version}).")
    for lvl in result.levels:
        print(f"  level {lvl.level} ({lvl.level_role}): {len(lvl.units)} unit(s), "
              f"{len(lvl.unplaced_units)} unplaced entr(ies), {len(lvl.warnings)} warning(s)")
    if result.is_illustrative_sample:
        print("  NOTE: flagged as an illustrative sample -- not real generator output.")
    print("  Structure only: the design itself has not been checked.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
