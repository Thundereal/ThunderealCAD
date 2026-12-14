# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Part::CustomFeature given a look is drawn in it (register 418).

A Part::CustomFeature does not draw its shape itself: its view provider
(ViewProviderCustom) makes a second one for the shape, attached to the same
object, and hands it the view properties by name. A red given through
ShapeColor or ShapeAppearance was drawn in the default colour all the same,
set before the shape or after, and ShapeAppearance read the default back:
only a save and reopen showed it red.

For a Part::CustomFeature and a plain Part::Feature, red given through
ShapeColor and, apart, through ShapeAppearance, each before the shape is set
and after, in a transaction of its own. Claims, each case:
  - drawn red (the middle of the view, rendered offscreen), and the
    property it was given through reads red;
  - undone, not drawn red; redone, drawn red and read red again;
  - saved and reopened, drawn red and read red.
The plain Part::Feature passes before the fix as after: it is the yardstick.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RED = (1.0, 0.0, 0.0)

state = {"done": False, "n": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    import time
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def drawn(doc):
    """the colour in the middle of the document's view, rendered offscreen
    on white"""
    FreeCADGui.setActiveDocument(doc.Name)
    view = FreeCADGui.getDocument(doc.Name).ActiveView
    view.viewIsometric()
    view.fitAll()
    pump(0.4)
    state["n"] += 1
    path = os.path.join(OUT, "view-%02d.png" % state["n"])
    view.saveImage(path, 200, 200, "White")
    c = QtGui.QImage(path).pixelColor(100, 100)
    return (c.red(), c.green(), c.blue())


def is_red(px):
    r, g, b = px
    return r > 80 and r > 3 * g + 30 and r > 3 * b + 30


def reads(obj, how):
    vo = obj.ViewObject
    if how == "ShapeColor":
        return tuple(round(x, 3) for x in vo.ShapeColor[:3])
    return tuple(round(x, 3) for x in vo.ShapeAppearance[0].DiffuseColor[:3])


def give(obj, how):
    if how == "ShapeColor":
        obj.ViewObject.ShapeColor = RED
    else:
        m = FreeCAD.Material()
        m.DiffuseColor = RED + (0.0,)
        obj.ViewObject.ShapeAppearance = [m]


def case(kind, how, first):
    name = "%s, red through %s %s the shape" % (kind, how, "before" if first else "after")
    doc = FreeCAD.newDocument("Look")
    doc.UndoMode = 1
    obj = doc.addObject(kind, "Thing")
    doc.recompute()
    pump(0.3)

    def red_step():
        doc.openTransaction("red")
        give(obj, how)
        doc.commitTransaction()

    if first:
        red_step()
    doc.openTransaction("shape")
    obj.Shape = Part.makeBox(10, 10, 10)
    doc.commitTransaction()
    doc.recompute()
    pump(0.3)
    if not first:
        red_step()
    doc.recompute()
    pump(0.4)
    px = drawn(doc)
    check("%s: drawn red, and %s reads red" % (name, how),
          is_red(px) and reads(obj, how) == RED, (px, reads(obj, how), obj.ViewObject.TypeId))

    # the step that gave the red: the last one when it came after the shape,
    # the one before the shape's otherwise
    steps = 1 if not first else 2
    for _ in range(steps):
        doc.undo()
    pump(0.4)
    px = drawn(doc)
    check("%s: undone, not drawn red" % name, not is_red(px), (px, reads(obj, how)))
    for _ in range(steps):
        doc.redo()
    doc.recompute()
    pump(0.4)
    px = drawn(doc)
    check("%s: redone, drawn red, and %s reads red" % (name, how),
          is_red(px) and reads(obj, how) == RED, (px, reads(obj, how)))

    path = os.path.join(OUT, "look-%d.FCStd" % state["n"])
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(path)
    pump(1.0)
    obj = doc.getObject("Thing")
    px = drawn(doc)
    check("%s: saved and reopened, drawn red, and %s reads red" % (name, how),
          is_red(px) and reads(obj, how) == RED, (px, reads(obj, how)))
    FreeCAD.closeDocument(doc.Name)


def run():
    try:
        view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        view.SetBool("ShowNaviCube", False)
        view.SetBool("UseNavigationAnimations", False)
        for kind in ("Part::CustomFeature", "Part::Feature"):
            for how in ("ShapeColor", "ShapeAppearance"):
                for first in (True, False):
                    case(kind, how, first)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
