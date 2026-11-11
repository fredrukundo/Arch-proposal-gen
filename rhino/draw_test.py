# -*- coding: utf-8 -*-
"""
Dar.AI -- Rhino connection test (Bucket 8). RUNS INSIDE RHINO, not in the
project's normal Python. Started by scripts/rhino_smoke_test.py.

Reads a job file (path in the DARAI_RHINO_JOB environment variable):
    {"brief_path": ..., "out_dir": ..., "exit_when_done": true}
Draws the brief's buildable floor outline (street frontage x front-to-back,
copied from the brief -- nothing is computed here), adds a label, saves a
.3dm, exports a PDF and a DXF, writes rhino_report.json, and closes Rhino.

This only tests the connection. It contains no layout logic.

Written to run under both of Rhino's Python engines (IronPython 2 and
Python 3): no f-strings, no type hints.
"""

import json
import os
import sys
import traceback

import Rhino
import rhinoscriptsyntax as rs
import scriptcontext as sc
import System


def _write_report(out_dir, report):
    path = os.path.join(out_dir, "rhino_report.json")
    with open(path, "w") as f:
        json.dump(report, f, indent=2)


def _step(report, name, fn):
    """Run one step; record success or the error text, never raise."""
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

    report = {
        "rhino_version": str(Rhino.RhinoApp.Version),
        "python": sys.version,
        "brief_path": job["brief_path"],
        "steps": [],
    }

    state = {}

    def read_brief():
        with open(job["brief_path"], "r") as f:
            brief = json.load(f)
        site = brief["site"]
        state["plot_id"] = site["plot_id"]
        state["frontage"] = float(site["buildable_street_frontage_m"])
        state["depth"] = float(site["buildable_front_to_back_m"])
        state["area"] = float(site["footprint_area_m2"])
        return {"plot_id": state["plot_id"], "frontage_m": state["frontage"],
                "front_to_back_m": state["depth"]}

    def draw():
        sc.doc.ModelUnitSystem = Rhino.UnitSystem.Meters
        w, d = state["frontage"], state["depth"]
        outline = rs.AddPolyline([(0, 0, 0), (w, 0, 0), (w, d, 0), (0, d, 0), (0, 0, 0)])
        label = "%s  buildable floor  %.2f m x %.2f m  (%.2f m2)  --  Dar.AI Rhino connection test" % (
            state["plot_id"], w, d, state["area"])
        rs.AddText(label, (0, -1.5, 0), height=0.6)
        rs.AddText("street side", (w / 2.0 - 2.0, -3.0, 0), height=0.5)
        bbox = rs.BoundingBox([outline])
        measured_w = bbox[1][0] - bbox[0][0]
        measured_d = bbox[3][1] - bbox[0][1]
        return {"objects": sc.doc.Objects.Count, "outline_width_m": measured_w,
                "outline_depth_m": measured_d,
                "outline_area_m2": rs.CurveArea(outline)[0]}

    def top_view():
        rs.CurrentView("Top")
        rs.ZoomExtents(all=True)
        return str(sc.doc.Views.ActiveView.ActiveViewport.Name)

    def save_3dm():
        path = os.path.join(out_dir, "connection_test.3dm")
        ok = sc.doc.WriteFile(path, Rhino.FileIO.FileWriteOptions())
        if not ok or not os.path.exists(path):
            raise RuntimeError("WriteFile returned %s" % ok)
        return path

    def export_pdf():
        path = os.path.join(out_dir, "connection_test.pdf")
        view = sc.doc.Views.ActiveView
        dpi = 150
        size = System.Drawing.Size(int(11.69 * dpi), int(8.27 * dpi))  # A4 landscape
        settings = Rhino.Display.ViewCaptureSettings(view, size, dpi)
        pdf = Rhino.FileIO.FilePdf.Create()
        pdf.AddPage(settings)
        pdf.Write(path)
        if not os.path.exists(path):
            raise RuntimeError("PDF file was not written")
        return path

    def export_dxf():
        path = os.path.join(out_dir, "connection_test.dxf")
        rs.AllObjects(select=True)
        rs.Command('-_Export "%s" _Enter' % path, False)
        rs.UnselectAllObjects()
        if not os.path.exists(path):
            raise RuntimeError("DXF file was not written")
        return path

    if _step(report, "read_brief", read_brief) and _step(report, "draw_outline", draw):
        _step(report, "set_top_view", top_view)
        _step(report, "save_3dm", save_3dm)
        _step(report, "export_pdf", export_pdf)
        _step(report, "export_dxf", export_dxf)

    report["all_ok"] = all(s["ok"] for s in report["steps"])
    _write_report(out_dir, report)

    if job.get("exit_when_done", True):
        sc.doc.Modified = False  # so closing does not ask to save
        rs.Exit()


main()
