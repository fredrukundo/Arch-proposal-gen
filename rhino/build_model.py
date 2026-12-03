# -*- coding: utf-8 -*-
"""
Dar.AI -- builds the 3D massing model in Rhino. RUNS INSIDE RHINO.
Started by scripts/generate_building_model.py --rhino (via dar_ai/rhino_runner.py).

The job file (path in the DARAI_RHINO_JOB environment variable) is built by
dar_ai/building_model.build_rhino_model_job(): one box per level, one recess
per window, the plot outline and a camera direction. This script ONLY BUILDS
what the job lists -- it designs nothing and holds no layout logic.

Each level becomes a solid on a layer named after its kind (designed /
commercial / plain). Window recesses are cut one wall thick, with a glass
panel at the back; if a cut fails, the glass panel is placed on the wall
face instead and the report says so. It then saves a .3dm, captures a shaded
picture of the isometric view, writes rhino_report.json and closes Rhino.

Coordinates: x along the street, y from the street to the rear, z up.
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
    "designed": (245, 245, 240),
    "commercial": (170, 195, 178),
    "plain": (240, 230, 190),
    "glass": (120, 170, 215),
    "site": (215, 222, 216),
}


def _step(report, name, fn):
    try:
        detail = fn()
        report["steps"].append({"step": name, "ok": True, "detail": detail})
        return True
    except Exception:  # noqa: BLE001 -- the report must say what failed
        report["steps"].append({"step": name, "ok": False, "detail": traceback.format_exc()})
        return False


def _box(lo, hi):
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    return rs.AddBox([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                      (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)])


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

    def build():
        sc.doc.ModelUnitSystem = Rhino.UnitSystem.Meters
        for name, colour in LAYER_COLOURS.items():
            rs.AddLayer(name, colour)
        site = [(p[0], p[1], -0.02) for p in job["site"]]
        ground = rs.AddSrfPt(site)
        rs.ObjectLayer(ground, "site")

        cut, on_face = 0, 0
        for level in job["levels"]:
            solid = _box(level["min"], level["max"])
            for window in [w for w in job["windows"] if w["level"] == int(level["name"].split()[-1])]:
                lo, hi = window["min"], window["max"]
                street = window["facade"] == "street"
                # the cutter pokes out of the wall face so the cut is clean
                c_lo = [lo[0], lo[1] - (0.5 if street else 0.0), lo[2]]
                c_hi = [hi[0], hi[1] + (0.0 if street else 0.5), hi[2]]
                cutter = _box(c_lo, c_hi)
                result = rs.BooleanDifference([solid], [cutter], True)
                glass_y = hi[1] if street else lo[1]          # back of the recess
                if result:
                    solid = result[0]
                    cut += 1
                else:
                    if rs.IsObject(cutter):
                        rs.DeleteObject(cutter)
                    glass_y = (lo[1] - 0.01) if street else (hi[1] + 0.01)   # on the wall face
                    on_face += 1
                glass = rs.AddSrfPt([(lo[0], glass_y, lo[2]), (hi[0], glass_y, lo[2]),
                                     (hi[0], glass_y, hi[2]), (lo[0], glass_y, hi[2])])
                rs.ObjectLayer(glass, "glass")
            for well in job.get("light_wells", []):          # open to the sky
                if well["max"][2] <= level["min"][2] or well["min"][2] >= level["max"][2]:
                    continue
                lo = [well["min"][0], well["min"][1], max(well["min"][2], level["min"][2]) - 0.01]
                hi = [well["max"][0], well["max"][1], min(well["max"][2], level["max"][2]) + 0.01]
                result = rs.BooleanDifference([solid], [_box(lo, hi)], True)
                if result:
                    solid = result[0]
            rs.ObjectLayer(solid, level["kind"])
            rs.ObjectName(solid, level["name"])
        return {"levels": len(job["levels"]), "windows_cut": cut, "windows_on_face": on_face,
                "objects": sc.doc.Objects.Count}

    def aim(direction):
        """Point the parallel Perspective view at the building from `direction`."""
        cx, cy, cz = job["centre"]
        dx, dy, dz = direction
        reach = 200.0
        rs.ViewCameraTarget("Perspective", (cx + dx * reach, cy + dy * reach, cz + dz * reach),
                            (cx, cy, cz))
        rs.ZoomExtents("Perspective")

    def set_view():
        view = rs.CurrentView("Perspective")
        rs.ViewProjection("Perspective", 1)                      # parallel = axonometric
        rs.ViewDisplayMode("Perspective", "Shaded")
        aim(job["camera_direction"])
        return str(view)

    def save_3dm():
        path = base + ".3dm"
        if not sc.doc.WriteFile(path, Rhino.FileIO.FileWriteOptions()) or not os.path.exists(path):
            raise RuntimeError("3dm was not written")
        return path

    def capture_png(path=None):
        path = path or (base + ".png")
        view = sc.doc.Views.Find("Perspective", False)
        capture = Rhino.Display.ViewCapture()
        capture.Width, capture.Height = 1600, 1100
        capture.ScaleScreenItems = False
        capture.DrawAxes = False
        capture.DrawGrid = False
        capture.DrawGridAxes = False
        capture.TransparentBackground = True      # so the picture sits on a white page
        bitmap = capture.CaptureToBitmap(view)
        if bitmap is None:
            raise RuntimeError("the view could not be captured")
        bitmap.Save(path, System.Drawing.Imaging.ImageFormat.Png)
        if not os.path.exists(path):
            raise RuntimeError("PNG was not written")
        return path

    def capture_elevations():
        written = []
        for view in job.get("elevation_views", []):
            aim(view["direction"])
            written.append(capture_png(base + "." + view["name"] + ".png"))
        aim(job["camera_direction"])                       # leave the file on the isometric view
        return written

    if _step(report, "build_solids", build):
        _step(report, "set_isometric_view", set_view)
        _step(report, "save_3dm", save_3dm)
        _step(report, "capture_png", capture_png)
        _step(report, "capture_elevations", capture_elevations)

    report["all_ok"] = all(s["ok"] for s in report["steps"])
    with open(os.path.join(out_dir, "rhino_report.json"), "w") as f:
        json.dump(report, f, indent=2)

    if job.get("exit_when_done", True):
        sc.doc.Modified = False
        rs.Exit()


main()
