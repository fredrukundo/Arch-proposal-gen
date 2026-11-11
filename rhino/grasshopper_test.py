# -*- coding: utf-8 -*-
"""
Dar.AI -- Grasshopper connection test (Bucket 8, second part). RUNS INSIDE
RHINO. Started by scripts/rhino_smoke_test.py --test grasshopper.

Question answered: can a script, with nobody clicking, (1) load Grasshopper,
(2) open a .gh definition, (3) feed it numbers from a Design Brief, (4) run
it and (5) read the result back?

To have a definition to open, the script first builds a trivial one in code
(two number inputs -> Multiplication) with placeholder inputs 1 x 1 and saves
it as connection_test.gh. It then RE-OPENS that file, sets the two inputs to
the brief's buildable frontage and front-to-back depth, solves, and reads
the product. The product must equal the frontage x depth it was given.

This is a connection test only. The definition is not a design tool and
holds no layout logic.

Runs under IronPython 2 and Python 3: no f-strings, no type hints.
"""

import json
import os
import sys
import traceback

import Rhino
import rhinoscriptsyntax as rs
import scriptcontext as sc


def _step(report, name, fn):
    try:
        detail = fn()
        report["steps"].append({"step": name, "ok": True, "detail": detail})
        return True
    except Exception:  # noqa: BLE001 -- the report must say what failed
        report["steps"].append({"step": name, "ok": False, "detail": traceback.format_exc()})
        return False


def main():
    job_path = os.environ.get("DARAI_RHINO_JOB")
    if not job_path or not os.path.exists(job_path):
        print("DARAI_RHINO_JOB is not set or the job file is missing; nothing done.")
        return
    with open(job_path, "r") as f:
        job = json.load(f)
    out_dir = job["out_dir"]
    gh_path = os.path.join(out_dir, "connection_test.gh")

    report = {
        "rhino_version": str(Rhino.RhinoApp.Version),
        "python": sys.version,
        "brief_path": job["brief_path"],
        "steps": [],
    }
    state = {}

    def read_brief():
        with open(job["brief_path"], "r") as f:
            site = json.load(f)["site"]
        state["frontage"] = float(site["buildable_street_frontage_m"])
        state["depth"] = float(site["buildable_front_to_back_m"])
        return {"frontage_m": state["frontage"], "front_to_back_m": state["depth"]}

    def load_grasshopper():
        gh = Rhino.RhinoApp.GetPlugInObject("Grasshopper")
        if gh is None:
            raise RuntimeError("Grasshopper plug-in object not available")
        gh.DisableBanner()
        gh.LoadEditor()
        import clr
        clr.AddReference("Grasshopper")
        import Grasshopper
        state["gh"] = Grasshopper
        return str(Grasshopper.Versioning.Version)

    def _number_param(nick, value):
        from Grasshopper.Kernel.Parameters import Param_Number
        from Grasshopper.Kernel.Types import GH_Number
        p = Param_Number()
        p.CreateAttributes()
        p.NickName = nick
        p.PersistentData.Append(GH_Number(value))
        return p

    def _solve_and_read(doc, nick):
        doc.Enabled = True
        doc.NewSolution(True)
        for obj in doc.Objects:
            if obj.NickName == nick:
                values = [float(v.Value) for v in obj.VolatileData.AllData(True)]
                if len(values) != 1:
                    raise RuntimeError("expected 1 value on '%s', got %r" % (nick, values))
                return values[0]
        raise RuntimeError("no object named '%s' in the definition" % nick)

    def build_and_save_definition():
        Grasshopper = state["gh"]
        from Grasshopper.Kernel import GH_Document, GH_DocumentIO
        from Grasshopper.Kernel.Parameters import Param_Number
        doc = GH_Document()
        a = _number_param("frontage", 1.0)
        b = _number_param("depth", 1.0)
        proxy = Grasshopper.Instances.ComponentServer.FindObjectByName("Multiplication", True, True)
        if proxy is None:
            raise RuntimeError("Multiplication component not found")
        mul = proxy.CreateInstance()
        mul.CreateAttributes()
        out = Param_Number()
        out.CreateAttributes()
        out.NickName = "area"
        for obj in (a, b, mul, out):
            doc.AddObject(obj, False)
        mul.Params.Input[0].AddSource(a)
        mul.Params.Input[1].AddSource(b)
        out.AddSource(mul.Params.Output[0])
        placeholder = _solve_and_read(doc, "area")
        if not GH_DocumentIO(doc).SaveQuiet(gh_path) or not os.path.exists(gh_path):
            raise RuntimeError("definition was not saved")
        return {"saved": gh_path, "result_with_placeholder_inputs": placeholder}

    def open_feed_solve_read():
        from Grasshopper.Kernel import GH_DocumentIO
        from Grasshopper.Kernel.Types import GH_Number
        io = GH_DocumentIO()
        if not io.Open(gh_path):
            raise RuntimeError("could not open %s" % gh_path)
        doc = io.Document
        fed = {"frontage": state["frontage"], "depth": state["depth"]}
        found = []
        for obj in doc.Objects:
            if obj.NickName in fed:
                obj.PersistentData.Clear()
                obj.PersistentData.Append(GH_Number(fed[obj.NickName]))
                obj.ExpireSolution(False)
                found.append(obj.NickName)
        if sorted(found) != ["depth", "frontage"]:
            raise RuntimeError("inputs found: %r" % found)
        area = _solve_and_read(doc, "area")
        expected = state["frontage"] * state["depth"]
        if abs(area - expected) > 1e-9:
            raise RuntimeError("definition returned %r, expected %r" % (area, expected))
        return {"inputs_fed": fed, "result_read_back": area, "expected": expected}

    if _step(report, "read_brief", read_brief) and _step(report, "load_grasshopper", load_grasshopper):
        if _step(report, "build_and_save_definition", build_and_save_definition):
            _step(report, "open_feed_solve_read", open_feed_solve_read)

    report["all_ok"] = len(report["steps"]) == 4 and all(s["ok"] for s in report["steps"])
    with open(os.path.join(out_dir, "rhino_report.json"), "w") as f:
        json.dump(report, f, indent=2)

    if job.get("exit_when_done", True):
        sc.doc.Modified = False
        rs.Exit()


main()
