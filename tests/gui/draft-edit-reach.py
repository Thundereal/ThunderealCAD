"""Draft's edit finds a node as far off on every screen (1339).

DraftEditPickRadius was taken as the view's own pixels, and so reached half as
far on a screen of 2x. With it 20, a line's end is found 16 points off the
pointer, and not 24 points off.

Registered twice, the second time with QT_SCALE_FACTOR=2.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import view_ratio  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("ShowNaviCube", False)
DRAFT = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Draft")
DOC = "DraftEditReach"
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def view():
    return FreeCADGui.getDocument(DOC).ActiveView


def scale(points_per_mm, centre):
    """The view from the top, so many points of it to the millimetre"""
    view().viewTop()
    view().setCameraType("Orthographic")
    FreeCADGui.SendMsgToActiveView("ViewFit")
    pump(60)
    cam = view().getCameraNode()
    cam.height.setValue(view().getSize()[1] / view_ratio(view()) / points_per_mm)
    cam.position.setValue(centre.x, centre.y, cam.position.getValue()[2])
    pump(40)


def draft_edit():
    import Draft

    DRAFT.SetInt("DraftEditPickRadius", 20)
    FreeCAD.newDocument(DOC)
    FreeCADGui.activateWorkbench("DraftWorkbench")
    pump(60)
    line = Draft.make_wire([V(0, 0, 0), V(20, 0, 0)])
    FreeCAD.ActiveDocument.recompute()
    scale(12.0, V(20, 0, 0))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(line)
    FreeCADGui.runCommand("Draft_Edit")
    pump(100)
    tool = FreeCAD.activeDraftCommand
    if not check("Draft's edit is on", tool is not None and hasattr(tool, "getEditNode"), tool):
        return
    x, y = view().getPointOnViewport(V(20, 0, 0))
    found = [tool.getEditNode((int(x + off * view_ratio(view())), int(y))) for off in (16, 24)]
    check("Draft's edit: a line's end is found 16 points off, and not 24 points off",
          found[0] is not None and found[1] is None, found)
    tool.finish()
    pump(30)
    FreeCAD.closeDocument(DOC)


def run():
    try:
        FreeCADGui.getMainWindow().showNormal()
        FreeCADGui.getMainWindow().resize(1280, 800)
        pump(50)
        draft_edit()
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc().replace("\n", " | "))
    DRAFT.RemInt("DraftEditPickRadius")
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
