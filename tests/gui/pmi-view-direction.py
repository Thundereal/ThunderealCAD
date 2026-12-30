"""A PMI view's direction set by angles (register 1497).

A plate with a pin on it and two PMI views of it. View Direction, from a PMI view's menu
in the tree:

  - makes the PMI view active and opens the View Direction panel for it, with OK and
    Cancel; at most 280 pixels wide;
  - OK writes where the 3D view looks from then, and its place, into the PMI view, as one
    undo step, and leaves nothing waiting for a recompute; the undo takes all of it back;
    with nothing turned OK makes no step;
  - Cancel puts back the 3D view as it was, in perspective too, and what was active in it,
    and leaves no step;
  - In Line with the Cut looks square at the plane the view cuts along; it is grey while
    the view has no cut;
  - let go of or deleted, or the document closed, the PMI view takes its panel along, and
    nothing is written; beside another panel the entry is grey.

  scripts/gui-test.sh tests/gui/pmi-view-direction.py /tmp/pmi-view-direction
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from pivy import coin
from PySide import QtCore, QtGui, QtWidgets
from PySide.QtCore import Qt

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
App.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("UseSpinningAnimations", False)
V = App.Vector
FRONT = App.Rotation(V(1, 0, 0), 90)
MIDDLE = V(30, 20, 13)
MOST = 280


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.4):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def main():
    return Gui.getMainWindow()


def panel():
    for w in main().findChildren(QtWidgets.QWidget, "ViewDirection"):
        if w.isVisible():
            return w
    return None


def field(name):
    return panel().findChild(QtWidgets.QWidget, name)


def values():
    return tuple(field(n).property("rawValue") for n in ("ViewAzimuth", "ViewElevation",
                                                         "ViewRoll"))


def type_in(name, text):
    box = field(name)
    box.setFocus()
    box.selectAll()
    QtTest.QTest.keyClicks(box, text)
    QtTest.QTest.keyClick(box, Qt.Key_Return)
    settle(0.2)


def button(which):
    for box in main().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            settle()
            return True
    return False


def tree():
    for t in main().findChildren(QtWidgets.QTreeWidget):
        if t.metaObject().className() == "Gui::TreeWidget" and t.isVisible():
            return t
    return None


def from_menu(obj):
    """View Direction, chosen from the menu of the PMI view's line in the tree: what it says,
    and whether it can be chosen"""
    t = tree()
    t.expandAll()
    settle(0.3)
    found = t.model().match(t.model().index(0, 0), Qt.DisplayRole, obj.Label, -1,
                            Qt.MatchExactly | Qt.MatchRecursive)
    item = QtCore.QPersistentModelIndex(found[0])
    t.scrollTo(QtCore.QModelIndex(item))
    t.setCurrentIndex(QtCore.QModelIndex(item))
    settle(0.2)
    where = t.visualRect(QtCore.QModelIndex(item)).center()
    got, said = [], []

    def look():
        menu = QtWidgets.QApplication.activePopupWidget()
        if not isinstance(menu, QtWidgets.QMenu):
            return
        got.extend(a for a in menu.actions() if a.objectName() == "PMIViewDirection")
        said.extend((a.text(), a.isEnabled(), a.toolTip()) for a in got)
        menu.close()
        if got and got[0].isEnabled():
            got[0].trigger()

    QtCore.QTimer.singleShot(500, look)
    QtWidgets.QApplication.sendEvent(
        t.viewport(), QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, where,
                                              t.viewport().mapToGlobal(where)))
    settle(0.9)
    return said[0] if said else None


def marked(doc):
    """What a recompute is wanted for"""
    return [o.Name for o in doc.Objects if "Touched" in o.State]


def camera(gview):
    c = gview.getCameraNode()
    size = c.height if c.isOfType(coin.SoOrthographicCamera.getClassTypeId()) else c.heightAngle
    return (tuple(c.position.getValue().getValue()) + tuple(c.orientation.getValue().getValue())
            + (size.getValue(), c.isOfType(coin.SoOrthographicCamera.getClassTypeId())))


def same(one, other, by=1e-3):
    return all(abs(a - b) < by for a, b in zip(one, other))


def state(pmi):
    return (tuple(pmi.Camera.Base) + pmi.Camera.Rotation.Q
            + (pmi.Height.Value, float(pmi.Perspective)))


def toward(gview):
    return gview.getCameraOrientation().multVec(V(0, 0, 1))


def active(gview):
    return gview.getActiveObject("pmiview")


def model():
    doc = App.newDocument("LookFrom")
    doc.UndoMode = 1
    plate = doc.addObject("Part::Box", "Plate")
    plate.Length, plate.Width, plate.Height = 60, 40, 10
    pin = doc.addObject("Part::Cylinder", "Pin")
    pin.Radius, pin.Height = 8, 16
    pin.Placement.Base = V(16, 13, 10)
    part = doc.addObject("Part::Fuse", "Part")
    part.Base, part.Tool = plate, pin
    pmi = doc.addObject("PMI::AnnotationSet", "PMI")
    pmi.Part = part
    front = doc.addObject("PMI::View", "Front")
    other = doc.addObject("PMI::View", "Other")
    for one in (front, other):
        pmi.addObject(one)
        one.Camera = App.Placement(MIDDLE, FRONT)
        one.Height = 80
    other.Camera = App.Placement(MIDDLE, App.Rotation())
    doc.recompute()
    doc.clearUndos()
    gview = Gui.ActiveDocument.ActiveView
    gview.setAnimationEnabled(False)
    gview.setCameraType("Orthographic")
    gview.viewIsometric()
    gview.fitAll()
    settle(0.5)
    return doc, front, other, gview


def run():
    main().resize(1300, 900)
    doc, front, other, gview = model()
    was, before = camera(gview), state(front)
    said = from_menu(front)
    if not check("the PMI view's menu has it", said and said[1], said) \
            or not check("the panel opens", panel() is not None):
        return
    wide = panel().minimumSizeHint().width()
    check("it is at most %d wide" % MOST, wide <= MOST, wide)
    check("the PMI view is active, and looked through", active(gview) == front
          and max(map(abs, values())) < 1e-3, values())
    field("ViewCenterOfSelected").click()
    settle(0.2)
    check("the PMI view, selected in the tree, is nothing to turn about",
          field("ViewCenterName").toolTip() == "nothing yet", field("ViewCenterName").toolTip())
    field("ViewCenterOfView").click()
    check("opened, no step and nothing waits", doc.UndoCount == 0 and not marked(doc),
          (doc.UndoCount, marked(doc)))
    line = field("PMILookAtCut")
    check("In Line with the Cut is grey without a cut", line and not line.isEnabled())

    # Cancel
    type_in("ViewAzimuth", "35")
    type_in("ViewElevation", "20")
    check("turned, nothing is written", state(front) == before and doc.UndoCount == 0)
    button(QtWidgets.QDialogButtonBox.Cancel)
    check("Cancel: the 3D view is as it was, and nothing active", panel() is None
          and same(camera(gview), was) and active(gview) is None, (camera(gview), was))
    check("and there is no step", doc.UndoCount == 0 and state(front) == before, doc.UndoCount)

    # OK
    from_menu(front)
    field("ViewCenterOfPart").click()
    type_in("ViewAzimuth", "35")
    type_in("ViewElevation", "20")
    seen, looks = camera(gview), toward(gview)
    button(QtWidgets.QDialogButtonBox.Ok)
    check("OK: the PMI view looks from there", panel() is None
          and (front.Camera.Rotation.multVec(V(0, 0, 1)) - looks).Length < 1e-5
          and same(camera(gview), seen), (front.Camera, looks))
    check("one undo step", doc.UndoCount == 1, doc.UndoNames)
    check("nothing waits for a recompute", not marked(doc), marked(doc))
    doc.undo()
    settle(0.3)
    check("undone, all of it is back", state(front) == before and doc.UndoCount == 0
          and not marked(doc), (state(front), before, marked(doc)))
    check("and the 3D view looks from there", abs(toward(gview).y + 1) < 1e-5, toward(gview))
    doc.clearUndos()
    from_menu(front)
    button(QtWidgets.QDialogButtonBox.Ok)
    check("OK with nothing turned makes no step", doc.UndoCount == 0 and state(front) == before,
          doc.UndoNames)

    # What was active before, and in perspective
    gview.setActiveObject("pmiview", other)
    gview.setCameraType("Perspective")
    gview.viewIsometric()
    settle(0.3)
    was = camera(gview)
    from_menu(front)
    check("another PMI view was active: this one is", panel() and active(gview) == front)
    type_in("ViewRoll", "15")
    button(QtWidgets.QDialogButtonBox.Cancel)
    check("Cancel: the other is active again, the 3D view as it was", active(gview) == other
          and same(camera(gview), was), (camera(gview), was))

    # In line with the cut
    front.ClipPlane = App.Placement(MIDDLE, App.Rotation(V(0, 0, 1), V(1, -1, 1)))
    front.Clip = True
    doc.recompute()
    doc.clearUndos()
    from_menu(front)
    line = field("PMILookAtCut")
    check("with a cut it can be pressed", line.isEnabled())
    type_in("ViewRoll", "15")
    line.click()
    settle(0.2)
    want = V(1, -1, 1)
    want.normalize()
    check("In Line with the Cut looks square at it, upright",
          (toward(gview) - want).Length < 1e-5 and abs(values()[0] - 45) < 1e-3
          and values()[2] == 0, values())
    front.Clip = False
    settle(0.2)
    check("the cut taken off, it is grey", not line.isEnabled())

    # Ended from elsewhere
    steps, now = doc.UndoCount, state(front)
    gview.setActiveObject("pmiview", None)
    settle(0.6)
    check("let go: the panel is gone, nothing written", panel() is None
          and state(front) == now and doc.UndoCount == steps, doc.UndoCount)
    from_menu(other)
    check("open for the other", panel() is not None and active(gview) == other)
    doc.removeObject(other.Name)
    settle(0.6)
    check("deleted: the panel is gone", panel() is None and not Gui.Control.activeDialog())
    Gui.Control.showDialog(Panel())
    settle(0.3)
    said = from_menu(front)
    check("beside another panel it is grey, and says why",
          said and not said[1] and "Close the open task panel first" in said[2], said)
    action = Gui.Command.get("Std_ViewDirection").getAction()[0]
    check("so does the command", not action.isEnabled()
          and "Close the open task panel first" in action.toolTip(), action.toolTip())
    Gui.Control.closeDialog()
    settle(0.8)
    check("that one closed, the command says what it does", action.isEnabled()
          and "looks from" in action.toolTip(), action.toolTip())
    from_menu(front)
    check("a panel is up, the last time", panel())
    App.closeDocument(doc.Name)
    settle(0.6)
    check("the document closed: no panel is left", panel() is None and not App.listDocuments())


class Panel:
    """Some other tool's"""

    def __init__(self):
        self.form = QtWidgets.QLabel("Another panel")


def start():
    try:
        run()
    except Exception:
        note("FAIL " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    QtCore.QTimer.singleShot(300, QtWidgets.QApplication.quit)


QtCore.QTimer.singleShot(1500, start)
