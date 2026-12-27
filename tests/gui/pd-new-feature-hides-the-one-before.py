"""A new feature hides the one before it in its solid (register 1259)

The user: "when there is solidbody, create a second feature does not hide the first
one in the solidbody group. they both show". So it was for each feature made on a
sketch, with solid bodies or without. A Body with two solids, a pad each. Checked:

  - a pocket made by its command on the second solid: that solid's pad is hidden,
    in the panel and after OK, and the first solid is seen as before;
  - Undo of it brings the pad back;
  - Cancel in its panel does too, and leaves no undo step.

  scripts/gui-test.sh tests/gui/pd-new-feature-hides-the-one-before.py /tmp/pd-hides
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
V = App.Vector
Box = QtWidgets.QDialogButtonBox


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def press(which):
    for box in Gui.getMainWindow().findChildren(Box):
        b = box.button(which)
        if b is not None and b.isVisible() and b.isEnabled():
            b.click()
            settle(0.8)
            return True
    return False


def square(doc, body, name, x, y, z, size):
    s = body.newObjectAt("Sketcher::SketchObject", name)
    p = [V(x, y), V(x + size, y), V(x + size, y + size), V(x, y + size)]
    for i in range(4):
        s.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]))
    s.Placement.Base = V(0, 0, z)
    return s


def pad(doc, body, name, x):
    s = square(doc, body, name + "Sketch", x, 0, 0, 20)
    p = body.newObjectAt("PartDesign::Pad", name, [s])
    p.Profile = s
    p.Length = 10
    return p


def pocket(doc, sketch):
    """The command on the sketch; the feature in its panel"""
    had = {o.Name for o in doc.Objects}
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(sketch)
    Gui.runCommand("PartDesign_Pocket", 0)
    settle(1.0)
    made = [o for o in doc.Objects if o.Name not in had and o.TypeId == "PartDesign::Pocket"]
    return made[0] if made else None


def run():
    try:
        doc = App.newDocument("PdHides")
        doc.UndoMode = 1
        body = doc.addObject("PartDesign::Body", "Body")
        Gui.activateWorkbench("PartDesignWorkbench")
        Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
        one = pad(doc, body, "One", 0)
        two = pad(doc, body, "Two", 50)
        two.NewSolid = True
        doc.recompute()
        sketch = square(doc, body, "Hole", 55, 5, 10, 5)
        doc.recompute()
        settle(0.5)
        check("two solids, each seen through its pad",
              len(body.SolidBodies) == 2 and one.Visibility and two.Visibility,
              (len(body.SolidBodies), one.Visibility, two.Visibility))
        doc.clearUndos()

        made = pocket(doc, sketch)
        if not check("the pocket is in its panel, on the second solid",
                     made is not None and made.BaseFeature == two
                     and Gui.Control.activeDialog(), made and made.BaseFeature):
            return
        check("the pad before it is hidden", made.Visibility and not two.Visibility,
              (made.Visibility, two.Visibility))
        check("the other solid is seen as before", one.Visibility)
        press(Box.Ok)
        check("so it is after OK",
              made.Visibility and not two.Visibility and one.Visibility and made.isValid(),
              (made.Visibility, two.Visibility, one.Visibility))
        for _ in range(doc.UndoCount):
            doc.undo()
        settle(0.3)
        check("undone, the pad is back", two.Visibility and one.Visibility
              and doc.getObject("Pocket") is None, (two.Visibility, one.Visibility))

        doc.clearUndos()
        made = pocket(doc, sketch)
        check("made again, the pad is hidden again", made is not None and not two.Visibility)
        press(Box.Cancel)
        check("Cancel brings the pad back, and leaves no step",
              two.Visibility and doc.getObject("Pocket") is None and doc.UndoCount == 0,
              (two.Visibility, doc.UndoCount, doc.UndoNames))
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    finally:
        for name in list(App.listDocuments().keys()):
            App.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
