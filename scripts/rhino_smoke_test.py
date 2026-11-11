"""
Dar.AI -- Rhino connection test (Bucket 8): can ONE command make this PC's
Rhino draw and export, with nobody clicking inside Rhino?

Starts Rhino with rhino/draw_test.py, which draws a plot's buildable floor
outline (read from output/<plot_id>.brief.json), saves a .3dm, exports a PDF
and a DXF and closes Rhino. This script then checks the files and writes
output/rhino_test/report.json.

This tests the CONNECTION only -- no layout logic. A Rhino window opens for
the duration of the run. If Rhino asks for a licence / sign-in, do that
yourself; this script never enters credentials. On a timeout Rhino is left
open (it may be waiting for you) unless --kill-on-timeout is given.

Exit code: 0 = all steps worked, 1 = Rhino ran but a step failed,
2 = Rhino not found / did not finish.

Usage:
    python3 scripts/rhino_smoke_test.py [PLOT_ID] [--timeout SECONDS] [--kill-on-timeout]
        [--engine ironpython|python3] [--test draw|grasshopper]

--test draw (default): Rhino draws, saves and exports.
--test grasshopper: Rhino loads Grasshopper, opens a .gh definition, feeds it
the brief's numbers, runs it and reads the result back.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "output" / "rhino_test"
# test name -> (script run inside Rhino, files it must produce, report file name)
TESTS = {
    "draw": (ROOT / "rhino" / "draw_test.py",
             ("connection_test.3dm", "connection_test.pdf", "connection_test.dxf"),
             "report.json"),
    "grasshopper": (ROOT / "rhino" / "grasshopper_test.py",
                    ("connection_test.gh",),
                    "grasshopper_report.json"),
}
RHINO_CANDIDATES = [
    Path(r"C:\Program Files\Rhino 9\System\Rhino.exe"),
    Path(r"C:\Program Files\Rhino 8\System\Rhino.exe"),
]


def find_rhino() -> Path | None:
    override = os.environ.get("DARAI_RHINO_EXE")
    if override:
        return Path(override) if Path(override).exists() else None
    return next((p for p in RHINO_CANDIDATES if p.exists()), None)


def _runscript(engine: str, script: Path) -> str:
    # Rhino's /runscript="..." value cannot contain its own double quotes (the
    # first inner quote ends it and the script never runs -- seen 2026-11-11).
    # Parentheses quote a path for Rhino's command line instead.
    if " " in str(script) and engine != "python3":
        raise SystemExit(f"Script path contains spaces, not supported yet: {script}")
    if engine == "python3":
        return f"-_ScriptEditor _Run ({script})"
    return f"-_RunPythonScript {script}"


def main() -> int:
    args = sys.argv[1:]
    kill = "--kill-on-timeout" in args
    timeout = 240
    engine = "ironpython"
    plot_id = "CASA-MAA-002"
    test = "draw"
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--timeout":
            timeout = int(args[i + 1]); i += 1
        elif a == "--engine":
            engine = args[i + 1]; i += 1
        elif a == "--test":
            test = args[i + 1]; i += 1
        elif not a.startswith("--"):
            plot_id = a
        i += 1

    if test not in TESTS:
        print(f"Unknown --test '{test}' (choose from {sorted(TESTS)}).")
        return 2
    RHINO_SCRIPT, EXPECTED_FILES, report_name = TESTS[test]

    rhino = find_rhino()
    if rhino is None:
        print("Rhino.exe not found (set DARAI_RHINO_EXE to its full path).")
        return 2
    brief_path = ROOT / "output" / f"{plot_id}.brief.json"
    if not brief_path.exists():
        print(f"{brief_path} is missing -- run scripts/generate_plot_report.py {plot_id} first.")
        return 2

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name in (*EXPECTED_FILES, "rhino_report.json", report_name):
        (OUT_DIR / name).unlink(missing_ok=True)
    job_path = OUT_DIR / "job.json"
    job_path.write_text(json.dumps({
        "brief_path": str(brief_path), "out_dir": str(OUT_DIR), "exit_when_done": True,
    }, indent=2), encoding="utf-8")

    command = f'"{rhino}" /nosplash /notemplate /runscript="{_runscript(engine, RHINO_SCRIPT)}"'
    env = dict(os.environ, DARAI_RHINO_JOB=str(job_path))
    print(f"Starting Rhino ({engine}): {command}")
    started = time.time()
    proc = subprocess.Popen(command, env=env)
    finished = True
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        finished = False
        if kill:
            proc.kill()
    seconds = round(time.time() - started, 1)

    rhino_report_path = OUT_DIR / "rhino_report.json"
    rhino_report = (
        json.loads(rhino_report_path.read_text(encoding="utf-8"))
        if rhino_report_path.exists() else None
    )
    files = {name: (OUT_DIR / name).stat().st_size if (OUT_DIR / name).exists() else None
             for name in EXPECTED_FILES}
    rhino_report_path.unlink(missing_ok=True)  # folded into the report below
    report = {
        "test": test,
        "plot_id": plot_id,
        "rhino_exe": str(rhino),
        "engine": engine,
        "rhino_closed_by_itself": finished,
        "seconds": seconds,
        "exit_code": proc.returncode if finished else None,
        "script_ran": rhino_report is not None,
        "files_bytes": files,
        "inside_rhino": rhino_report,
    }
    (OUT_DIR / report_name).write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"Rhino closed by itself: {finished} after {seconds}s")
    print(f"Script ran inside Rhino: {rhino_report is not None}")
    if rhino_report:
        for s in rhino_report["steps"]:
            print(f"  {'OK  ' if s['ok'] else 'FAIL'} {s['step']}: {s['detail']}")
    for name, size in files.items():
        print(f"  file {name}: {'missing' if size is None else f'{size} bytes'}")
    print(f"Written: {OUT_DIR / report_name}")

    if not finished:
        print("Rhino did not close within the timeout. If it is showing a licence or "
              "sign-in window, complete it and run this again."
              + (" (Rhino was closed by --kill-on-timeout.)" if kill else " Rhino was left open."))
        return 2
    if rhino_report is None:
        return 2
    return 0 if rhino_report.get("all_ok") and all(files.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
