"""A save while the level ladder meshes in helpers goes through (register 547).

With the level tolerance fine (Render/LevelTolerance 0.01) the view meshes every object
in the mesh service's helpers, and keeps meshing while a save runs, which starts helpers
then. On Windows a child process took every inheritable handle open in this one at the
moment it started -- the save's temporary file among them, which the C runtime opens
inheritable -- and held it while it lived: the save's rename of that file onto the
project file was refused, "Save interrupted: Cannot rename temporary file to project
file", on the first save of nearly every run.

Three documents of prisms (40, 80 and 20 of them, as tests/gui/hold-per-document.py
builds them) are made and saved in turn.

Claims:
  1. the instrument: the mesh service meshed in helpers while the documents were made
     and saved;
  2. each save goes through: no exception, the project file there, and no temporary
     file (<name>.FCStd.<uuid>) left beside it.
"""
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FILES = {"Old": ("A", 40), "New": ("B", 80), "Small": ("C", 20)}
RADIUS = {"A": 30.0, "B": 31.0, "C": 32.0}
state = {"done": False}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def prism(n, radius, height):
    points = [FreeCAD.Vector(radius * math.cos(2 * math.pi * k / n),
                             radius * math.sin(2 * math.pi * k / n), 0) for k in range(n)]
    points.append(points[0])
    return Part.Face(Part.makePolygon(points)).extrude(FreeCAD.Vector(0, 0, height))


def run():
    try:
        FreeCADGui.getMainWindow().showMaximized()
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        render = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
        render.SetBool("ProgressiveLoad", True)
        render.SetFloat("LevelTolerance", 0.01)
        meshed = Part.meshServiceInfo()["Worker"]
        for name, (letter, n) in FILES.items():
            doc = FreeCAD.newDocument(name)
            for i in range(n):
                obj = doc.addObject("Part::Feature", "%s%d" % (letter, i))
                obj.Shape = prism(990, RADIUS[letter] + 0.01 * i, 10)
                obj.Placement.Base = FreeCAD.Vector(90 * (i % 10), 90 * (i // 10), 0)
            doc.recompute()
            FreeCADGui.SendMsgToActiveView("ViewFit")
            QtCore.QCoreApplication.processEvents()
            target = os.path.join(OUT, name + ".FCStd")
            error = ""
            t = time.monotonic()
            try:
                doc.saveAs(target)
            except Exception as e:
                error = str(e)[:300]
            left = sorted(f for f in os.listdir(OUT) if f.startswith(name + ".FCStd."))
            check("2. %s saves: no exception, the file there, no temporary file left" % name,
                  not error and os.path.isfile(target) and not left,
                  "%.1f s; %s; left %s" % (time.monotonic() - t, error or "no exception", left))
            FreeCAD.closeDocument(doc.Name)
        served = Part.meshServiceInfo()["Worker"] - meshed
        check("1. the instrument: the mesh service meshed in helpers meanwhile", served > 0,
              "%d meshed in helpers" % served)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
