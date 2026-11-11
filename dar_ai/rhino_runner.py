"""
Dar.AI — Architectural Proposal Agent
Runs a script inside Rhino from Python (connection proven in Bucket 8).

How it works (see CLAUDE.md, "Bucket 8 findings"): Rhino is started with
/runscript="-_RunPythonScript <script>"; the script reads its parameters
from a job JSON whose path is in the DARAI_RHINO_JOB environment variable,
writes rhino_report.json into the job's out_dir and closes Rhino.

NOT headless: a Rhino window opens for the run. This module never enters
licence credentials; if Rhino waits for a sign-in, the run times out and
Rhino is left open for the user (unless kill_on_timeout).
"""

import json
import os
import subprocess
import time
from pathlib import Path

RHINO_CANDIDATES = [
    Path(r"C:\Program Files\Rhino 9\System\Rhino.exe"),
    Path(r"C:\Program Files\Rhino 8\System\Rhino.exe"),
]


class RhinoRunError(RuntimeError):
    pass


def find_rhino() -> Path | None:
    override = os.environ.get("DARAI_RHINO_EXE")
    if override:
        return Path(override) if Path(override).exists() else None
    return next((p for p in RHINO_CANDIDATES if p.exists()), None)


def run_rhino_script(
    script: Path, job: dict, out_dir: Path, timeout_s: int = 180, kill_on_timeout: bool = False
) -> dict:
    """Run `script` inside Rhino with `job` (+ out_dir). Returns a report dict:
    {rhino_exe, rhino_closed_by_itself, seconds, script_ran, inside_rhino}."""
    rhino = find_rhino()
    if rhino is None:
        raise RhinoRunError("Rhino.exe not found (set DARAI_RHINO_EXE to its full path).")
    script = Path(script).resolve()
    if " " in str(script):
        # /runscript="..." cannot contain inner double quotes (Bucket 8 finding).
        raise RhinoRunError(f"Script path contains spaces, not supported: {script}")

    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "rhino_report.json"
    report_path.unlink(missing_ok=True)
    job_path = out_dir / "rhino_job.json"
    job_path.write_text(
        json.dumps(dict(job, out_dir=str(out_dir), exit_when_done=True), indent=2,
                   ensure_ascii=False),
        encoding="utf-8",
    )

    command = f'"{rhino}" /nosplash /notemplate /runscript="-_RunPythonScript {script}"'
    env = dict(os.environ, DARAI_RHINO_JOB=str(job_path))
    started = time.time()
    proc = subprocess.Popen(command, env=env)
    finished = True
    try:
        proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        finished = False
        if kill_on_timeout:
            proc.kill()

    inside = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else None
    report_path.unlink(missing_ok=True)
    return {
        "rhino_exe": str(rhino),
        "rhino_closed_by_itself": finished,
        "seconds": round(time.time() - started, 1),
        "script_ran": inside is not None,
        "inside_rhino": inside,
    }
