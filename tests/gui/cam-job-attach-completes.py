"""A CAM Job's view provider attaches whole, made and reopened.

Job.py's attach() built the origin's axis display from
SoFCPlacementIndicatorKit, upstream's kit, which this fork does not have:
createInstance() gave None, attach raised ("'NoneType' object has no
attribute 'axisLength'") on every Job made or opened, the rest of attach
never ran, and updateData then raised too (no self.obj). Where the kit is
not registered the axis display is the fork's own SoAxisCrossKit, as
CAM's ViewProviderPath draws its arrow; the kit is used where it exists.

Claims, for a Job made through the GUI's Create and again after the
document is saved and reopened:
  - the view provider's attach completed: it holds the Job (obj), its
    axis switch is in the Job's root node and shows the axes;
  - nothing in the Report view says an error or a traceback.
"""
import os
import tempfile
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "CamJobAttach"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(s):
    end = time.monotonic() + s
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def report():
    w = FreeCADGui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")
    return w.toPlainText() if w is not None else ""


def errors_since(mark):
    text = report()[mark:]
    return [line for line in text.splitlines()
            if "Traceback" in line or "Error" in line or "axisLength" in line
            or "has no attribute" in line]


def attached(how, job):
    proxy = job.ViewObject.Proxy
    obj = getattr(proxy, "obj", None)
    switch = getattr(proxy, "switch", None)
    root = job.ViewObject.RootNode
    in_root = switch is not None and root.findChild(switch) >= 0
    check("%s: the view provider's attach completed -- it holds the Job" % how,
          obj is not None and obj.Name == job.Name, getattr(obj, "Name", None))
    check("%s: its axis switch is in the Job's root node, showing the axes" % how,
          in_root and switch.getNumChildren() > 0 and switch.whichChild.getValue() != -1,
          (in_root, switch.getNumChildren() if switch is not None else None,
           switch.whichChild.getValue() if switch is not None else None))


def run():
    try:
        assert FreeCAD.getUserConfigDir().startswith(os.environ["FREECAD_USER_HOME"])
        FreeCADGui.activateWorkbench("CAMWorkbench")
        pump(1.0)
        doc = FreeCAD.newDocument(DOC)
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        from Path.Main.Gui import Job as PathJobGui

        mark = len(report())
        job = PathJobGui.Create([box], openTaskPanel=False)
        doc.recompute()
        pump(1.0)
        attached("made", job)
        bad = errors_since(mark)
        check("made: nothing in the Report view says an error", not bad, bad[:4])

        folder = tempfile.mkdtemp(prefix="fc-camjob-")
        path = os.path.join(folder, DOC + ".FCStd")
        doc.saveAs(path)
        name = job.Name
        FreeCAD.closeDocument(doc.Name)
        pump(0.5)
        mark = len(report())
        doc = FreeCAD.openDocument(path)
        pump(1.5)
        attached("reopened", doc.getObject(name))
        bad = errors_since(mark)
        check("reopened: nothing in the Report view says an error", not bad, bad[:4])
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
