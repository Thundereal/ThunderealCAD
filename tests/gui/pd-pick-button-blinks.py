# SPDX-License-Identifier: LGPL-2.1-or-later
"""A PartDesign pick button blinks while it waits for a selection, and a second press ends it.

The guard for moving PartDesign's blinking into Gui::WidgetBlinker (register
369, where TechDraw's Reattach blinks the same): the Pad's "Face" button, the
pad up to a face. Claims, the same before and after the move:
  - pressed, it is down, and within 1.6 s its text has been "Selecting" and
    "Face";
  - its width never drops while it blinks;
  - a second press ends it: up, "Face", the text steady for 1.2 s, and its
    minimum width its own again.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "PickButtonBlinks"
V = FreeCAD.Vector

state = {"done": False}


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
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def watch(button, seconds):
    """the button's texts over a while, in order, repeats dropped, and its
    widths seen"""
    texts, widths = [], []
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        t = button.text()
        if not texts or texts[-1] != t:
            texts.append(t)
        widths.append(button.width())
        time.sleep(0.05)
    return texts, widths


def rect(body, name, x0, y0, x1, y1, z):
    sketch = body.newObject("Sketcher::SketchObject", name)
    sketch.MapMode = "Deactivated"
    sketch.Placement = FreeCAD.Placement(V(0, 0, z), FreeCAD.Rotation())
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        sketch.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    return sketch


def run():
    try:
        doc = FreeCAD.newDocument(DOC)
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        doc.recompute()
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = rect(body, "Square", 5, 5, 15, 15, 30)
        pad.Reversed = True
        pad.Type = "UpToFace"
        top = next("Face%d" % (i + 1) for i, f in enumerate(box.Shape.Faces)
                   if f.Surface.TypeId == "Part::GeomPlane"
                   and abs(f.CenterOfMass.z - 10) < 1e-7)
        pad.UpToFace = (box, [top])
        doc.recompute()
        settle(2)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.getDocument(doc.Name).setEdit(pad.Name)
        settle(3)
        buttons = [b for b in mw().findChildren(QtWidgets.QPushButton)
                   if b.isVisible() and b.isCheckable() and b.text() == "Face"]
        if not check("the Pad's Face button shown", len(buttons) == 1,
                     [b.text() for b in mw().findChildren(QtWidgets.QPushButton)
                      if b.isVisible() and b.isCheckable()]):
            return
        button = buttons[0]
        own_min = button.minimumWidth()
        button.click()
        settle(0.2)
        texts, widths = watch(button, 1.6)
        check("pressed, it is down", button.isChecked())
        check("pressed, its text has been 'Selecting' and 'Face' within 1.6 s",
              "Selecting" in texts and "Face" in texts, texts)
        check("its width never drops while it blinks",
              all(b >= a for a, b in zip(widths, widths[1:])), sorted(set(widths)))
        button.click()
        settle(0.2)
        texts, widths = watch(button, 1.2)
        check("a second press ends it: up", not button.isChecked())
        check("ended, its text 'Face', steady", texts == ["Face"], texts)
        check("ended, its minimum width its own again", button.minimumWidth() == own_min,
              (own_min, button.minimumWidth()))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
