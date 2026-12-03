# -*- coding: utf-8 -*-
"""
Dar.AI -- draws a generated block floor plan in Rhino. RUNS INSIDE RHINO.
Started by scripts/generate_floorplan.py --rhino (via dar_ai/rhino_runner.py).

The job file (path in the DARAI_RHINO_JOB environment variable) is built by
dar_ai/floorplan_drawing.build_rhino_job(): outlines, label texts and points.
This script ONLY DRAWS what the job lists -- it places nothing, measures
nothing for the design and holds no layout logic. Each kind of shape goes on
its own layer. It then saves a .3dm, exports a PDF and a DXF, writes
rhino_report.json and closes Rhino.

Plan coordinates: x along the street, y from the street (0) to the rear.
Runs under IronPython 2 and Python 3: no f-strings, no type hints.
"""

import io
import json
import os
import sys
import traceback

import Rhino
import rhinoscriptsyntax as rs
import scriptcontext as sc
import System

LAYER_COLOURS = {
    "plate": (12, 74, 44),
    "unit": (12, 74, 44),
    "unit_frame": (12, 74, 44),
    "room": (70, 110, 85),
    "shaft": (120, 120, 120),
    "windows": (47, 134, 208),
    "door_swings": (12, 74, 44),
    "dimensions": (85, 99, 91),
    "core": (90, 110, 98),
    "landing": (90, 110, 98),
    "unassigned": (190, 150, 40),
    "light_well": (47, 134, 208),
    "option": (140, 160, 60),
    "option_room": (140, 160, 60),
    "doors": (192, 57, 43),
    "text": (30, 42, 36),
}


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
    with io.open(job_path, "r", encoding="utf-8") as f:
        job = json.load(f)
    out_dir = job["out_dir"]
    base = os.path.join(out_dir, job["file_stem"])
    report = {"rhino_version": str(Rhino.RhinoApp.Version), "python": sys.version, "steps": []}

    def draw():
        sc.doc.ModelUnitSystem = Rhino.UnitSystem.Meters
        for name, colour in LAYER_COLOURS.items():
            rs.AddLayer(name, colour)
        depth = float(job["plate_depth_m"])
        width = float(job["plate_width_m"])
        counts = {}
        for shape in job["shapes"]:
            pts = [(p[0], p[1], 0) for p in shape["outline"]]
            pts.append(pts[0])
            curve = rs.AddPolyline(pts)
            rs.ObjectLayer(curve, shape["layer"])
            counts[shape["layer"]] = counts.get(shape["layer"], 0) + 1
            lines = shape["label_lines"]
            height = 0.32 if shape["layer"] == "unit" else 0.22
            if shape["layer"] in ("room", "option_room"):
                room_width = abs(shape["outline"][1][0] - shape["outline"][0][0])
                height = 0.14 if room_width < 1.5 else 0.2
            cx, cy = shape["label_point"]
            top = cy + (len(lines) - 1) * height * 0.8
            for i, line in enumerate(lines):
                if not line.strip():        # a blank spacer line in the label
                    continue
                text = rs.AddText(line, (cx, top - i * height * 1.6, 0), height=height,
                                  justification=2 + 131072)  # centre + middle
                rs.ObjectLayer(text, "text")
        for outline in job.get("windows", []):
            pts = [(p[0], p[1], 0) for p in outline]
            pts.append(pts[0])
            rs.ObjectLayer(rs.AddPolyline(pts), "windows")
        for points in job.get("door_lines", []):
            rs.ObjectLayer(rs.AddPolyline([(p[0], p[1], 0) for p in points]), "door_swings")
        for line in job.get("dimension_lines", []):
            rs.ObjectLayer(rs.AddLine((line[0], line[1], 0), (line[2], line[3], 0)), "dimensions")
        for label in job.get("dimension_labels", []):
            x, y = label["point"]
            if label["vertical"]:
                text = rs.AddText(label["text"], (x - 0.18, y, 0), height=0.15,
                                  justification=2 + 131072)
                rs.RotateObject(text, (x - 0.18, y, 0), 90)
            else:
                text = rs.AddText(label["text"], (x, y + 0.18, 0), height=0.15,
                                  justification=2 + 131072)
            rs.ObjectLayer(text, "dimensions")
        for door in job["doors"]:
            circle = rs.AddCircle((door["point"][0], door["point"][1], 0), 0.12)
            rs.ObjectLayer(circle, "doors")

        def note(text, x, y, height=0.3):
            obj = rs.AddText(text, (x, y, 0), height=height)
            rs.ObjectLayer(obj, "text")

        note("STREET", width / 2.0 - 1.0, -2.4, 0.4)
        note("REAR", width / 2.0 - 0.7, depth + 1.1, 0.3)
        y = depth + 4.2 + 0.5 * len(job["status_lines"])
        note(job["title"], 0, y, 0.5)
        y -= 0.5
        for line in job["status_lines"]:
            y -= 0.5
            note(line, 0, y, 0.25)
        y = -3.6
        for label, value in job["schedule"]:
            note("%s: %s m2" % (label, value), 0, y, 0.28)
            y -= 0.5
        for line in job["notes"]:
            note("- " + line, 0, y, 0.18)
            y -= 0.36
        return {"shapes_by_layer": counts, "objects": sc.doc.Objects.Count}

    def top_view():
        rs.CurrentView("Top")
        rs.ZoomExtents(all=True)
        return str(sc.doc.Views.ActiveView.ActiveViewport.Name)

    def save_3dm():
        path = base + ".3dm"
        if not sc.doc.WriteFile(path, Rhino.FileIO.FileWriteOptions()) or not os.path.exists(path):
            raise RuntimeError("3dm was not written")
        return path

    def export_pdf():
        path = base + ".pdf"
        dpi = 200
        size = System.Drawing.Size(int(16.54 * dpi), int(11.69 * dpi))  # A3 landscape
        settings = Rhino.Display.ViewCaptureSettings(sc.doc.Views.ActiveView, size, dpi)
        pdf = Rhino.FileIO.FilePdf.Create()
        pdf.AddPage(settings)
        pdf.Write(path)
        if not os.path.exists(path):
            raise RuntimeError("PDF was not written")
        return path

    def export_dxf():
        path = base + ".dxf"
        rs.AllObjects(select=True)
        rs.Command('-_Export "%s" _Enter' % path, False)
        rs.UnselectAllObjects()
        if not os.path.exists(path):
            raise RuntimeError("DXF was not written")
        return path

    if _step(report, "draw", draw):
        _step(report, "set_top_view", top_view)
        _step(report, "save_3dm", save_3dm)
        _step(report, "export_pdf", export_pdf)
        _step(report, "export_dxf", export_dxf)

    report["all_ok"] = all(s["ok"] for s in report["steps"])
    with open(os.path.join(out_dir, "rhino_report.json"), "w") as f:
        json.dump(report, f, indent=2)

    if job.get("exit_when_done", True):
        sc.doc.Modified = False
        rs.Exit()


main()
