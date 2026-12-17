# SPDX-License-Identifier: LGPL-2.1-or-later
"""Insert Landmark Dimension's refusal says plainly what to select.

Register 506. The box it showed for a wrong selection ended in a number, "(1)" or "(2)",
which told the developer which check refused and the user nothing; and its title,
"Wrong selection", was the only one of its kind among the dimension commands, whose
refusals say "Incorrect Selection".

A box with a page and a view of it, and a point object. Claims, for one point and the
view (not two points) and for two points and no view:
  - the box's title is "Incorrect Selection" (on macOS a message box has no
    title: Qt drops the one it is given, and windowTitle() reads ""; there the
    claim is that the title is empty, and Linux and Windows hold the title);
  - its text says what to select, and carries no number in brackets;
  - nothing is added.
"""
import os
import re
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"done": False, "boxes": []}
# QMessageBox::setWindowTitle does nothing on macOS
TITLE = "" if sys.platform == "darwin" else "Incorrect Selection"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def answer():
    """the box the command shows: its title and text kept, closed"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            STATE["boxes"].append((w.windowTitle(), w.text()))
            w.done(0)
            return
    QtCore.QTimer.singleShot(100, answer)


def refused(doc, objs, label):
    FreeCADGui.Selection.clearSelection()
    for o in objs:
        FreeCADGui.Selection.addSelection(doc.Name, o.Name)
    STATE["boxes"] = []
    before = len(doc.Objects)
    QtCore.QTimer.singleShot(100, answer)
    FreeCADGui.runCommand("TechDraw_LandmarkDimension", 0)
    settle(1.0)
    boxes = list(STATE["boxes"])
    note("INFO %s: %s" % (label, boxes))
    check("%s: one box, titled %s" % (label, TITLE or "nothing (macOS)"),
          len(boxes) == 1 and boxes[0][0] == TITLE, boxes)
    text = boxes[0][1] if boxes else ""
    check("%s: it says what to select, with no number in brackets" % label,
          "point" in text and "view" in text.lower() and not re.search(r"\(\d+\)", text), text)
    check("%s: nothing is added" % label, len(doc.Objects) == before, len(doc.Objects) - before)


def run():
    try:
        import TechDrawGui  # noqa: F401
        doc = FreeCAD.newDocument("LandmarkRefusal")
        src = doc.addObject("Part::Feature", "Shape")
        src.Shape = Part.makeBox(40, 20, 10)
        a = doc.addObject("Part::Vertex", "PointA")
        b = doc.addObject("Part::Vertex", "PointB")
        b.X = 40
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
        page.Template = tmpl
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [src]
        doc.recompute()
        settle(3)
        page.ViewObject.doubleClicked()
        settle(2)
        refused(doc, [a, view], "one point and the view")
        refused(doc, [a, b], "two points and no view")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
