"""An annotation dragged where a link shows it (register 1315).

A Body with a width, and the Body seen by itself; hidden, behind a moved link; behind
a turned one; behind a link in a moved App::Part; behind two links, one of them turned.
Opened by a double click in the 3D view or from the tree:

  - the pointer over its strokes is the one that moves things in every place it is
    shown at, and a drag there takes it under the pointer, as far on the part as the
    pointer went there;
  - where the hidden Body itself would have it the pointer is an arrow, and a drag
    moves nothing;
  - its automatic place reads from where the reader looks at the one it was opened
    at, and once another was dragged, at that; from the tree at the one selected,
    and where nothing says which of the two, at the first of them.

  scripts/gui-test.sh tests/gui/pmi-drag-through-a-link.py /tmp/pmi-drag-link
"""

import os
import sys
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navi_cube_box import viewport_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
Qt = QtCore.Qt
V = App.Vector
P = App.Placement
R = App.Rotation
MOVED = P(V(60, 7, -3), R())
TURNED = P(V(0, 45, -3), R(V(1, 2, 3), 50))
OUTER = P(V(-20, 30, 5), R(V(0, 1, 1), -70))
# What it is seen through, and where each of that has the Body
KINDS = {
    "the Body itself": [P()],
    "behind a moved link": [MOVED],
    "behind a turned link": [TURNED],
    "behind a link in a moved part": [OUTER * TURNED],
    "behind two links": [MOVED, TURNED],
}
# From a little above its front, so that nothing is seen edge on
LOOK = R(V(1, 0, 0), 25)


def note(msg):
    print(msg, flush=True)
    with open(RESULT, "a") as out:
        out.write(msg + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | %s" % (detail,) if detail != "" else ""))
    return cond


def settle(seconds=0.2):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def port():
    return [w for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget)
            if "View3DInventorViewer" in w.metaObject().className() and w.isVisible()][0]


def pixel(at):
    return QtCore.QPoint(*viewport_point(Gui.ActiveDocument.ActiveView, at,
                                         port().devicePixelRatioF()))


def window(p):
    main = Gui.getMainWindow()
    # the desktop's own pointer stays where it is
    return main.windowHandle(), main.mapFromGlobal(port().mapToGlobal(p))


def cursor_at(p):
    """The pointer comes to a pixel of the 3D view; its shape there"""
    for by in (3, 0):
        QtTest.QTest.mouseMove(*window(p + QtCore.QPoint(by, 0)))
        settle(0.2)
    return port().cursor().shape()


def drag(start, by, parts=6):
    cursor_at(start)
    w, p = window(start)
    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.1)
    for i in range(1, parts + 1):
        QtTest.QTest.mouseMove(*window(start + QtCore.QPoint(by.x() * i // parts,
                                                             by.y() * i // parts)))
        settle(0.1)
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, window(start + by)[1])
    settle(0.4)


def double_click(p):
    cursor_at(p)
    w, at = window(p)
    for does in (QtTest.QTest.mousePress, QtTest.QTest.mouseRelease,
                 QtTest.QTest.mouseDClick, QtTest.QTest.mouseRelease):
        does(w, Qt.LeftButton, Qt.NoModifier, at)
    settle(0.6)


def panel():
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, "PMITaskCallout"):
        if w.isVisible():
            return w
    return None


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            settle(0.3)
            return True
    return False


def on_strokes(dim):
    """A point on the strokes of its value, on the part"""
    for edge in dim.Presentation.childShapes()[1].Edges:
        try:
            return edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        except Exception:
            pass
    return None


def look_from(rotation, wide=1.6):
    view = Gui.ActiveDocument.ActiveView
    view.setCameraOrientation(rotation.Q)
    view.fitAll()
    camera = view.getCameraNode()
    camera.height.setValue(camera.height.getValue() * wide)
    settle(0.6)


def model(kind):
    doc = App.newDocument("DragThroughALink")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    doc.recompute()
    Gui.activateWorkbench("PMIWorkbench")
    ends = ["Box.Face%d" % (i + 1) for i, f in enumerate(box.Shape.Faces)
            if abs(f.normalAt(0, 0).x) > 0.9]
    Gui.Selection.clearSelection()
    for end in ends:
        Gui.Selection.addSelection(doc.Name, body.Name, end)
    Gui.runCommand("PMI_Dimension")
    settle(0.3)
    dim = [o for o in doc.Objects if o.TypeId == "PMI::Dimension"][0]
    press(QtWidgets.QDialogButtonBox.Ok)
    if "link" in kind:
        body.Visibility = False
        for i, place in enumerate([TURNED] if "in a moved" in kind else KINDS[kind]):
            link = doc.addObject("App::Link", "There%d" % i)
            link.LinkedObject = body
            link.Placement = place
            if "in a moved" in kind:
                holder = doc.addObject("App::Part", "Holder")
                holder.addObject(link)
                holder.Placement = OUTER
    doc.recompute()
    Gui.Selection.clearSelection()
    Gui.ActiveDocument.ActiveView.setCameraType("Orthographic")
    return doc, dim


def dragged(name, dim, there):
    """Along its line and across it, by what is seen at that place"""
    at = there.multVec(on_strokes(dim))
    shape = cursor_at(pixel(at))
    check(name + ": the pointer over it is the one that moves things",
          shape == Qt.SizeAllCursor, shape)
    x, y = (dim.Plane.Rotation.multVec(a) for a in (V(1, 0, 0), V(0, 1, 0)))
    was = V(dim.Plane.Base)
    start = pixel(at)
    drag(start, pixel(at + there.Rotation.multVec(x * 8 + y * 4)) - start)
    by = dim.Plane.Base - was
    # A pixel is up to a third of a mm there, and a drag's two ends are rounded
    check(name + ": a drag takes it with the pointer, as far on the part",
          abs(by.dot(x) - 8) < 1 and abs(by.dot(y) - 4) < 1
          and (by - x * by.dot(x) - y * by.dot(y)).Length < 1e-4, (by, x, y))


def tree_widget():
    return next(w for w in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget)
                if w.metaObject().className() == "Gui::TreeWidget")


def reads_from(name, dim, there, look):
    """Its automatic place taken again"""
    box = panel().findChild(QtWidgets.QCheckBox, "autoPlace")
    if box.isChecked():
        box.click()
        settle(0.2)
    box.click()
    settle(0.3)
    want = there.Rotation.inverted().multVec(look.multVec(V(0, 0, 1)))
    check(name, dim.AutoPlace and dim.Reader.isEqual(want, 1e-3), (dim.Reader, want))


def run(kind):
    places = KINDS[kind]
    doc, dim = model(kind)
    for how in range(len(places) + 1):
        there = places[min(how, len(places) - 1)] if how < len(places) else places[0]
        look = there.Rotation * LOOK
        look_from(look)
        tree = how == len(places)
        name = "%s, opened %s" % (kind, "from the tree" if tree else "in the 3D view"
                                  + (" at the second" if how else ""))
        if tree:
            # Nothing says which place: none selected, and none the tree's current
            # one, which it keeps from the last pick in the 3D view
            Gui.Selection.clearSelection()
            settle(0.2)
            tree_widget().setCurrentItem(None)
            dim.ViewObject.doubleClicked()
            settle(0.6)
        else:
            double_click(pixel(there.multVec(on_strokes(dim))))
        if not check(name + ": its panel is up", panel()):
            continue
        reads_from(name + ": its automatic place reads from here", dim, there, look)
        for i, place in enumerate(places):
            turn = place.Rotation * LOOK
            look_from(turn)
            here = name + (", dragged at the %s" % ("first", "second")[i]
                           if len(places) > 1 else "")
            dragged(here, dim, place)
            reads_from(here + ": now the automatic place reads from here", dim, place, turn)
        if "link" in kind:
            look_from(LOOK, 5)
            ghost = pixel(on_strokes(dim))
            check(name + ": precondition, that is in the view", port().rect().contains(ghost), ghost)
            shape = cursor_at(ghost)
            check(name + ": where the hidden Body would have it the pointer is an arrow",
                  shape == Qt.ArrowCursor, shape)
            was = P(dim.Plane)
            drag(ghost, QtCore.QPoint(30, 10))
            check(name + ": and a drag there moves nothing", dim.Plane.isSame(was, 1e-9), dim.Plane)
        press(QtWidgets.QDialogButtonBox.Ok)
        check(name + ": closed again", panel() is None)
    if len(places) > 1:
        # Selected as the 3D view has it at the second, then opened from the tree
        look = places[1].Rotation * LOOK
        look_from(look)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, "There1", "%s.%s." % (dim.getParents()[0][1]
                                                                   .split(".")[0], dim.Name))
        dim.ViewObject.doubleClicked()
        settle(0.6)
        reads_from(kind + ", opened from the tree with the second selected: at that",
                   dim, places[1], look)
        press(QtWidgets.QDialogButtonBox.Ok)
    App.closeDocument(doc.Name)
    settle(0.3)


def start():
    main = Gui.getMainWindow()
    main.showNormal()
    main.resize(1280, 900)
    settle(0.5)
    for kind in KINDS:
        try:
            run(kind)
        except Exception:
            note("FAIL %s: %s" % (kind, traceback.format_exc().replace("\n", " | ")))
            Gui.Control.closeDialog()
            for name in list(App.listDocuments()):
                App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtWidgets.QApplication.quit)


QtCore.QTimer.singleShot(1500, start)
