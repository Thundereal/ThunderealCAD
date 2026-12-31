# SPDX-License-Identifier: LGPL-2.1-or-later
"""A view that has shown a task panel goes, and the program stays (register 1547).

With "task panel in the view" on, the panel stands in a cell of the view's tab. Its host stays
there once the panel is closed, hidden, and is deleted with the cell: the cell was told of
that while it was half gone itself, and the program ended with a crash as the document was
closed, or the view was taken out of its tab.

Claims, a panel shown in the view and closed, or open still: the document closed, the view
in a window of its own, one of two views side by side closed, the one with the panel, while
the other stays; and the program goes on. Last the program is ended with a panel shown: the
run says how it ended.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.6):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def shown(name, still_open, split=False):
    """A document whose view has shown a panel"""
    doc = FreeCAD.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    doc.recompute()
    settle()
    if split:
        FreeCADGui.runCommand("Std_ViewSplitRight")
        settle(1.0)
        views = FreeCADGui.getDocument(name).mdiViewsOfType("Gui::View3DInventor")
        check(name + ": two views are side by side", len(views) == 2, len(views))
    FreeCADGui.getDocument(name).setEdit(box)
    settle(1.0)
    check(name + ": a panel is open", FreeCADGui.Control.activeDialog())
    if not still_open:
        FreeCADGui.getDocument(name).resetEdit()
        FreeCADGui.Control.closeDialog()
        settle(1.0)
    return doc


def goes_on(what):
    settle(1.5)
    doc = FreeCAD.newDocument("After")
    settle()
    check(what + ": the program goes on", FreeCAD.ActiveDocument.Name == doc.Name)
    FreeCAD.closeDocument(doc.Name)
    settle()


def run():
    VIEW.SetBool("TaskPanelInView", True)
    try:
        for still_open, state in ((False, "closed"), (True, "open")):
            doc = shown("Closed" + state, still_open)
            FreeCAD.closeDocument(doc.Name)
            goes_on("the panel %s, the document closed" % state)

            doc = shown("Undocked" + state, still_open)
            FreeCADGui.runCommand("Std_ViewUndock")
            goes_on("the panel %s, the view in a window of its own" % state)
            FreeCAD.closeDocument(doc.Name)
            settle()

            doc = shown("Split" + state, still_open, split=True)
            FreeCADGui.runCommand("Std_ViewSplitClose")
            settle()
            left = FreeCADGui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")
            check("the panel %s, its view closed: the one beside it stays" % state,
                  len(left) == 1, len(left))
            goes_on("the panel %s, its view closed beside another" % state)
            FreeCAD.closeDocument(doc.Name)
            settle()
        shown("Ended", True)
        # saved, so that nothing is asked
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.getDocument(name).saveAs(os.path.join(OUT, name + ".FCStd"))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    FreeCADGui.getMainWindow().close()


QtCore.QTimer.singleShot(2000, run)
