# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft View does not draw the page it goes on (1477).

A page selected with the object says where the view goes, as for the other tools. Draft
View took it for an object to draw as well. Claims, with a wire and a page selected: one
view, of the wire; with the page alone, the message that nothing is selected, and no view.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MESSAGES = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.6):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.01)


def answer():
    """Notes a message box and closes it"""
    box = QtWidgets.QApplication.activeModalWidget()
    if box:
        MESSAGES.append(getattr(box, "text", lambda: type(box).__name__)())
        box.close()


def add_page(doc):
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    return page


def claims():
    import Draft

    doc = FreeCAD.newDocument("OfAPage")
    wire = Draft.make_wire([FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(20, 10, 0)])
    page = add_page(doc)
    doc.recompute()
    settle()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, wire.Name)
    FreeCADGui.Selection.addSelection(doc.Name, page.Name)
    FreeCADGui.runCommand("TechDraw_DraftView")
    settle()
    check("a wire and the page selected: one view, of the wire",
          [v.Source for v in page.Views] == [wire], [v.Source for v in page.Views])
    for view in page.Views:
        doc.removeObject(view.Name)
    settle(0.2)
    del MESSAGES[:]
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, page.Name)
    FreeCADGui.runCommand("TechDraw_DraftView")
    settle()
    check("the page alone: the message, and no view", len(MESSAGES) == 1 and not page.Views,
          (MESSAGES, [v.Source for v in page.Views]))


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(100)
    try:
        claims()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        timer.stop()
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
