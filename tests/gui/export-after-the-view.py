"""An export and Mesh_FromGeometry give the same triangles before the view has
meshed the part and after (register 1218).

docs/WorkerProcess.md sec 128. The mesh the view shows is made at a wider angle
than an export asks for, and was kept where its deviation was fine enough: a ball
of 10 mm at 0.05 mm was written with 2554 triangles in place of 8000, 0.08 mm off.
Claims, for a ball and a block with rounded edges, exported in the program itself:
  - the file is the one of a part that has just been made;
  - what the view shows is not changed by it;
  - Mesh_FromGeometry at 0.05 mm gives as many triangles.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Mesh
import Part
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def settled(obj):
    """The mesh of the view's own that stands once no finer one comes"""
    end, since, had = time.time() + 40, time.time(), None
    while time.time() < end and time.time() - since < 3:
        pump(0.1)
        now = Part.meshDigest(obj.Shape)
        if now != had:
            had, since = now, time.time()
    return had


def fromGeometry(doc):
    """Mesh_FromGeometry on the selection, its question answered with 0.05"""
    def answer():
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QInputDialog) and w.isVisible():
                w.setDoubleValue(0.05)
                w.accept()
                return
        QtCore.QTimer.singleShot(100, answer)

    QtCore.QTimer.singleShot(300, answer)
    FreeCADGui.runCommand("Mesh_FromGeometry")
    pump(0.2)
    made = [o for o in doc.Objects if o.isDerivedFrom("Mesh::Feature")]
    return made[0].Mesh.CountFacets if made else 0


def block():
    box = Part.makeBox(30, 20, 10)
    return box.makeFillet(3, box.Edges)


def run():
    try:
        FreeCADGui.activateWorkbench("MeshWorkbench")
        for name, make in (("ball", lambda: Part.makeSphere(10)), ("block", block)):
            doc = FreeCAD.newDocument("After")
            obj = doc.addObject("Part::Feature", "F")
            obj.Shape = make()
            fresh, after = (os.path.join(OUT, "%s-%s.stl" % (name, n)) for n in ("new", "after"))
            other = doc.addObject("Part::Feature", "Fresh")
            other.Visibility = False
            other.Shape = make()
            Mesh.export([other], fresh, tolerance=0.05)
            doc.removeObject(other.Name)
            doc.recompute()
            FreeCADGui.ActiveDocument.ActiveView.viewIsometric()
            FreeCADGui.SendMsgToActiveView("ViewFit")
            shown = settled(obj)
            check(name + ": the view has a mesh of its own",
                  shown != Part.meshDigest(make()))
            Mesh.export([obj], after, tolerance=0.05)
            check("... it is the same after the export", Part.meshDigest(obj.Shape) == shown)
            files = [open(p, "rb").read() for p in (fresh, after)]
            counts = [Mesh.Mesh(p).CountFacets for p in (fresh, after)]
            check("... the file is that of a new part", files[0] == files[1], counts)
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(obj)
            made = fromGeometry(doc)
            check("... Mesh_FromGeometry makes as many triangles", made == counts[0],
                  (made, counts[0]))
            check("... and leaves the view's mesh", Part.meshDigest(obj.Shape) == shown)
            FreeCAD.closeDocument(doc.Name)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
