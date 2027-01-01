"""A feature in error: its panel says so as it opens.

Register 1656. The panels of a fillet and of a pattern said the error the
feature was in only once something happened in them -- a pick, a value changed,
a recompute; those of a pad, a pocket, a hole, a loft, a primitive, a boolean
never did. Claims, each feature opened by a double click on its tree row:
  - the panel shows the error, as the object says it, without anything done;
  - opening does not recompute the feature, adds no undo step that stays after
    Cancel, and the error is the same after it;
  - a feature that is well has no such line;
  - a pad's line goes as its length is mended in the panel, is back with the bad
    length, and after an undo or a redo is there only if the pad is in error.

Run with QT_QPA_PLATFORM=offscreen: the clicks are sent to the tree's view.
"""

# gui-test: offscreen-only
import html
import os
import re
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
DOC = "AtOpen"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=200):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def mw():
    return FreeCADGui.getMainWindow()


def plain(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def tree_view():
    for w in QtWidgets.QApplication.allWidgets():
        try:
            if w.metaObject().className() == "Gui::TreeWidget" and w.isVisible():
                return w
        except RuntimeError:
            pass
    return None


def open_panel(obj):
    """A double click on the object's row in the tree"""
    tree = tree_view()
    tree.expandAll()
    tree.scrollToTop()
    index = tree.indexAt(QtCore.QPoint(4, 4))
    while index.isValid() and (index.data(QtCore.Qt.DisplayRole) or "") != obj.Label:
        index = tree.indexBelow(index)
    if not index.isValid():
        return False
    tree.scrollTo(index, QtWidgets.QAbstractItemView.PositionAtCenter)
    settle(100)
    rect = tree.visualRect(index)
    at = QtCore.QPoint(min(rect.left() + 40, tree.viewport().width() - 30), rect.center().y())
    QtTest.QTest.mouseClick(tree.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
    QtTest.QTest.mouseDClick(tree.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
    settle(900)
    return bool(FreeCADGui.Control.activeDialog())


def lines():
    """The texts of the labels in the task panels"""
    return [
        plain(w.text()) for w in mw().findChildren(QtWidgets.QLabel) if w.isVisible() and w.text()
    ]


def push(which):
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        button = box.button(which)
        if box.isVisible() and button is not None:
            button.click()
            settle(500)
            return True
    return False


class Recomputes:
    def __init__(self):
        self.names = []

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)


def at_open(obj, seen):
    kind = obj.TypeId.split("::")[1]
    error = obj.getStatusString()
    if not check(kind + ": in error before", "Invalid" in obj.State, error):
        return
    steps = obj.Document.UndoCount
    seen.names.clear()
    if not check(kind + ": its panel opens", open_panel(obj)):
        return
    said = [t for t in lines() if plain(error) in t]
    check(kind + ": the panel says the error at once", len(said) == 1, said or lines()[-8:])
    if kind != "Chamfer":  # made again on purpose: a lost first face is taken anew
        check(kind + ": not recomputed for it", obj.Name not in seen.names, seen.names)
    push(QtWidgets.QDialogButtonBox.Cancel)
    check(
        kind + ": Cancel leaves it as it was",
        not FreeCADGui.Control.activeDialog()
        and obj.getStatusString() == error
        and obj.Document.UndoCount == steps,
        (obj.getStatusString(), steps, obj.Document.UndoCount),
    )


def length_box(obj):
    for w in mw().findChildren(QtWidgets.QAbstractSpinBox):
        if w.isVisible() and w.objectName() == "lengthEdit":
            return w
    return None


def type_length(text):
    box = length_box(None)
    box.setFocus()
    box.selectAll()
    QtTest.QTest.keyClicks(box, text)
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_Tab)
    settle(1500)


def run(seen):
    doc = FreeCAD.newDocument(DOC)
    doc.UndoMode = 1
    vec = FreeCAD.Vector
    bad = []

    def body(name):
        return doc.addObject("PartDesign::Body", name)

    def circle(owner, x, r):
        sketch = owner.newObject("Sketcher::SketchObject", owner.Name + "Sketch")
        sketch.addGeometry(Part.Circle(vec(x, 0, 0), vec(0, 0, 1), r))
        return sketch

    for kind, edges in (
        ("Fillet", ["Edge1"]),
        ("Chamfer", ["Edge1"]),
        ("Thickness", ["Face6"]),
    ):
        owner = body("B" + kind)
        base = owner.newObject("PartDesign::AdditiveBox", "Box" + kind)
        doc.recompute()
        o = owner.newObject("PartDesign::" + kind, "Bad" + kind)
        o.Base = (base, edges)
        if kind == "Fillet":
            o.Radius = 0
        elif kind == "Chamfer":
            o.Size = 50
        else:
            o.Value = 50
        bad.append(o)
    for kind in ("LinearPattern", "PolarPattern"):
        owner = body("B" + kind)
        base = owner.newObject("PartDesign::AdditiveBox", "Box" + kind)
        o = owner.newObject("PartDesign::" + kind, "Bad" + kind)
        o.Originals = [base]
        if kind == "LinearPattern":
            o.Direction = (owner.Origin.OriginFeatures[0], [""])
            o.Length = 0
        else:
            o.Axis = (owner.Origin.OriginFeatures[2], [""])
            o.Angle = 0
        o.Occurrences = 3
        bad.append(o)
    owner = body("BHelix")
    helix = owner.newObject("PartDesign::AdditiveHelix", "BadHelix")
    helix.Profile = circle(owner, 20, 1)
    helix.ReferenceAxis = (helix.Profile[0], ["V_Axis"])
    helix.Mode = "pitch-height-angle"
    helix.Pitch = 0
    helix.HasBeenEdited = True  # else its first opening proposes values and recomputes
    bad.append(helix)
    owner = body("BPad")
    pad = owner.newObject("PartDesign::Pad", "BadPad")
    pad.Profile = circle(owner, 0, 5)
    pad.Length = 0
    bad.append(pad)
    owner = body("BPocket")
    owner.newObject("PartDesign::AdditiveBox", "BoxPocket")
    pocket = owner.newObject("PartDesign::Pocket", "BadPocket")
    pocket.Profile = circle(owner, 5, 2)
    pocket.Length = 0
    bad.append(pocket)
    owner = body("BRevolution")
    turned = owner.newObject("PartDesign::Revolution", "BadRevolution")
    turned.Profile = circle(owner, 0, 5)
    turned.ReferenceAxis = (turned.Profile[0], ["V_Axis"])
    bad.append(turned)
    owner = body("BLoft")
    loft = owner.newObject("PartDesign::AdditiveLoft", "BadLoft")
    loft.Profile = circle(owner, 0, 5)
    bad.append(loft)
    owner = body("BPrimitive")
    prim = owner.newObject("PartDesign::AdditiveWedge", "BadWedge")
    prim.Xmax = prim.Xmin
    bad.append(prim)
    owner = body("BBoolean")
    owner.newObject("PartDesign::AdditiveBox", "BoxBoolean")
    union = owner.newObject("PartDesign::Boolean", "BadBoolean")
    union.Type = "Cut"
    union.Group = [body("Empty")]
    bad.append(union)
    well = body("Well").newObject("PartDesign::Pad", "WellPad")
    well.Profile = circle(well.getParentGeoFeatureGroup(), 0, 5)
    doc.recompute()
    settle(600)

    for o in bad:
        at_open(o, seen)
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.getDocument(DOC).resetEdit()
            settle(300)

    if check("a pad that is well: its panel opens", open_panel(well)):
        found = [t for t in lines() if "Recompute failed" in t or "Valid" in t]
        check("a pad that is well: no such line", not found, found)
        push(QtWidgets.QDialogButtonBox.Cancel)

    # mended and broken in the panel
    error = plain(pad.getStatusString())

    def said():
        return [t for t in lines() if error in t]

    if check("the pad's panel opens again", open_panel(pad)):
        check("the pad's line is there", bool(said()), lines()[-8:])
        type_length("7")
        check("mended: the line is gone", pad.isValid() and not said(), (pad.Length, said()))
        type_length("0")
        check("broken: the line is back", not pad.isValid() and bool(said()), (pad.Length, said()))
        type_length("8")
        check("mended again: gone", pad.isValid() and not said(), (pad.Length, said()))
        for what in ("undo", "redo"):
            getattr(doc, what)()
            settle(800)
            detail = (pad.Length, pad.State, said(), bool(FreeCADGui.Control.activeDialog()))
            if FreeCADGui.Control.activeDialog():
                check(
                    what + ": the line says what the pad is", bool(said()) != pad.isValid(), detail
                )
            else:
                note("INFO " + what + ": the panel has closed %s" % (detail,))
        push(QtWidgets.QDialogButtonBox.Ok)
        check("OK: closed", not FreeCADGui.Control.activeDialog())


def start():
    platform = QtGui.QGuiApplication.platformName()
    seen = Recomputes()
    try:
        if platform != "offscreen":
            note("SKIP the platform is %r; needs QT_QPA_PLATFORM=offscreen" % platform)
        else:
            FreeCAD.addDocumentObserver(seen)
            settle(300)
            run(seen)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        FreeCAD.removeDocumentObserver(seen)
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, start)
