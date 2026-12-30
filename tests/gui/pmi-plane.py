"""The plane of an annotation chosen in its panel.

A PartDesign Body -- a 40 x 20 x 10 box with two holes -- with a flatness on
its top, a width, a diameter by itself and one that stands under a position
tolerance. What is checked (register 1114), the list stepped through with
the keys:

  - a flatness: the list has Automatic, Along face, Top, Front, Right and
    Present view, Automatic chosen; each one chosen is seen at once, the
    automatic position goes off, and the full words are in the tooltip;
  - dragged after that, it moves in the plane chosen, and the list goes on
    showing it; Automatic puts it back where the program had it;
  - Present view turns it to the reader, and chosen again after the view was
    turned, to the reader again;
  - Cancel puts the plane and the automatic position back, OK is one undo
    step;
  - a width has only the planes that hold its line, which stays 40 long; in
    a view along that line Present view is refused, says why, and changes
    nothing;
  - a diameter has no such row; one that stands under a tolerance has the
    tolerance's, and both go.

  scripts/gui-test.sh tests/gui/pmi-plane.py /tmp/pmi-plane
"""

import os
import sys
import time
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
state = {"done": False}
reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "Traceback" in msg:
        reported.append("%s: %s" % (level, msg.strip()[-300:]))


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def settle(seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def face_at(shape, point):
    for i, face in enumerate(shape.Faces):
        if face.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


def pick(doc, body, tip, *points):
    Gui.Selection.clearSelection()
    for p in points:
        Gui.Selection.addSelection(doc.Name, body.Name, "%s.%s" % (tip.Name, face_at(tip.Shape, p)))
    pump(5)


def newest(doc, type_id):
    objs = [o for o in doc.Objects if o.TypeId == type_id]
    return objs[-1] if objs else None


def shown(name):
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, name):
        if w.isVisible():
            return w
    return None


def panel():
    """The annotation's panel, while it is up"""
    return shown("PMITaskCallout")


def field(kind, name):
    p = panel()
    return p.findChild(kind, name) if p is not None else None


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            pump(20)
            return True
    return False


def double_click_object(obj):
    """What the tree does on a double click"""
    done = obj.ViewObject.doubleClicked()
    pump(20)
    return done


def port():
    return [
        w
        for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget)
        if "View3DInventorViewer" in w.metaObject().className() and w.isVisible()
    ][0]


def pixel(at):
    ratio = port().devicePixelRatioF()
    return QtCore.QPoint(*viewport_point(Gui.ActiveDocument.ActiveView, at, ratio))


def window(p):
    main = Gui.getMainWindow()
    # the desktop's own pointer stays where it is
    return main.windowHandle(), main.mapFromGlobal(port().mapToGlobal(p))


def hover(at):
    """The pointer comes to the point; the object lit there"""
    p = pixel(at)
    QtTest.QTest.mouseMove(*window(p + QtCore.QPoint(3, 0)))
    settle(0.3)
    QtTest.QTest.mouseMove(*window(p))
    settle(0.3)
    pre = Gui.Selection.getPreselection()
    if not pre or not pre.Object:
        return ""
    # the object itself, or the last object of the way to it through its part
    subs = pre.SubElementNames
    way = [n for n in (subs[0].split(".") if subs else []) if n]
    return way[-1] if way and pre.Object.Document.getObject(way[-1]) else pre.Object.Name


def move_to(p):
    """The pointer comes to a pixel of the 3D view"""
    QtTest.QTest.mouseMove(*window(p + QtCore.QPoint(3, 0)))
    settle(0.2)
    QtTest.QTest.mouseMove(*window(p))
    settle(0.3)


def drag_from(start, by, parts=6):
    """The left button pressed on a pixel of the 3D view, the pointer taken by so
    many pixels in parts, the button let go"""
    QtTest.QTest.mouseMove(*window(start + QtCore.QPoint(2, 0)))
    settle(0.2)
    w, p = window(start)
    QtTest.QTest.mouseMove(w, p)
    settle(0.2)
    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.1)
    for i in range(1, parts + 1):
        w, p = window(start + QtCore.QPoint(by.x() * i // parts, by.y() * i // parts))
        QtTest.QTest.mouseMove(w, p)
        settle(0.1)
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.5)


def value_strokes(dim):
    """Points on the strokes of a dimension's value: their middles"""
    pts = []
    for edge in dim.Presentation.childShapes()[1].Edges:
        try:
            pts.append(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
        except Exception:
            pass
    return pts


def combo():
    w = field(QtWidgets.QComboBox, "plane")
    return w if w is not None and w.isVisible() else None


def entries():
    w = combo()
    return [w.itemText(i) for i in range(w.count())] if w is not None else None


def chosen():
    """The entry shown; None for a plane that is none of them"""
    w = combo()
    return w.currentText() or None if w is not None else "no list"


def choose(name):
    """The list stepped to an entry with the keys, as with the list closed"""
    for _ in range(12):
        w = combo()
        if w.currentText() == name:
            return True
        at = w.findText(name)
        w.setFocus()
        QtTest.QTest.keyClick(w, Qt.Key_Down if at > w.currentIndex() else Qt.Key_Up)
        settle(0.2)
    return False


def axis(plane, v=V(0, 0, 1)):
    return plane.Rotation.multVec(v)


def parallel(a, b):
    return abs(abs(a.dot(b)) - 1) < 1e-5


def turn(name):
    """The 3D view turned, with room around the part"""
    view = Gui.ActiveDocument.ActiveView
    getattr(view, "view" + name)()
    Gui.SendMsgToActiveView("ViewFit")
    pump(20)
    cam = view.getCameraNode()
    cam.height.setValue(cam.height.getValue() * 1.8)
    settle(0.5)


def toward_reader():
    return Gui.ActiveDocument.ActiveView.getCameraOrientation().multVec(V(0, 0, 1))


def run():
    try:
        App.Console.AttachObserver(observe)
        main = Gui.getMainWindow()
        main.showNormal()
        main.resize(1280, 800)
        pump(30)
        doc = App.newDocument("PMIPlane")
        body = doc.addObject("PartDesign::Body", "Body")
        # the part turned and moved in the document: its planes are its own
        body.Placement = App.Placement(V(15, -5, 3), App.Rotation(V(0, 0, 1), 30))
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        for name, x, r in (("HoleA", 10, 3), ("HoleB", 30, 4)):
            tip = body.newObjectAt("PartDesign::SubtractiveCylinder", name)
            tip.Radius, tip.Height = r, 10
            tip.Placement = App.Placement(V(x, 10, 0), App.Rotation())
        doc.recompute()
        Gui.activateWorkbench("PMIWorkbench")
        view = Gui.ActiveDocument.ActiveView
        view.setCameraType("Orthographic")
        pump(30)

        def make(command, kind, *points):
            pick(doc, body, tip, *points)
            Gui.runCommand(command)
            pump(20)
            made = newest(doc, kind)
            if Gui.Control.activeDialog():
                press(QtWidgets.QDialogButtonBox.Ok)
            return made

        flat = make("PMI_GeometricTolerance", "PMI::GeometricTolerance", V(20, 3, 10))
        width = make("PMI_Dimension", "PMI::Dimension", V(0, 10, 5), V(40, 10, 5))
        dia = make("PMI_Dimension", "PMI::Dimension", V(13, 10, 5))
        position = make("PMI_GeometricTolerance", "PMI::GeometricTolerance", V(34, 10, 5))
        under = make("PMI_Dimension", "PMI::Dimension", V(34, 10, 5))
        Gui.Selection.clearSelection()
        if not check("the part has its five annotations",
                     None not in (flat, width, dia, position, under)
                     and under.AttachedTo == position,
                     [o and o.Name for o in (flat, width, dia, position, under)]):
            return
        turn("Isometric")

        # ---- a flatness ----
        first, steps = flat.Plane, doc.UndoCount
        double_click_object(flat)
        check("a flatness has the list, Automatic chosen",
              entries() == ["Automatic", "Along face", "Top", "Front", "Right", "Present view"]
              and chosen() == "Automatic", (entries(), chosen()))
        for name, normal in (("Along face", V(0, 0, 1)), ("Top", V(0, 0, 1)),
                             ("Front", V(0, 1, 0)), ("Right", V(1, 0, 0))):
            before = [v.Point for v in flat.Presentation.Vertexes]
            got = choose(name)
            drawn = [v.Point for v in flat.Presentation.Vertexes]
            check("%s chosen: it lies there at once, the list shows it" % name,
                  got and chosen() == name and parallel(axis(flat.Plane), normal)
                  and (name in ("Along face", "Top") or drawn != before),
                  (chosen(), axis(flat.Plane)))
            box_ = field(QtWidgets.QCheckBox, "autoPlace")
            check("and its automatic position is off", not flat.AutoPlace
                  and box_ is not None and not box_.isChecked(), flat.AutoPlace)
            w = combo()
            check("and the tooltip has the full words", w is not None
                  and w.itemData(w.currentIndex(), Qt.ToolTipRole) in w.toolTip(),
                  w and w.toolTip())

        # dragged in the plane chosen, seen from the front of the part
        choose("Front")
        space = body.Placement
        view.setCameraOrientation(space.Rotation.multiply(App.Rotation(V(1, 0, 0), 90)))
        Gui.SendMsgToActiveView("ViewFit")
        settle(0.6)
        was = flat.Plane
        grip = value_strokes(flat)[0]
        there = pixel(space.multVec(grip))
        drag_from(there, QtCore.QPoint(-40, -30))
        moved = flat.Plane.Base - was.Base
        check("dragged, it moves in that plane, and the list goes on showing it",
              moved.Length > 1 and abs(moved.y) < 1e-6
              and flat.Plane.Rotation.isSame(was.Rotation, 1e-9) and chosen() == "Front",
              (moved, chosen()))
        choose("Automatic")
        check("Automatic: back where the program had it",
              flat.AutoPlace and flat.Plane.isSame(first, 1e-9) and chosen() == "Automatic",
              (flat.AutoPlace, flat.Plane, first))

        # the present view, and again after a turn
        turn("Isometric")
        choose("Present view")
        want = space.Rotation.inverted().multVec(toward_reader())
        check("Present view: it faces the reader",
              (axis(flat.Plane) - want).Length < 1e-4 and chosen() == "Present view",
              (axis(flat.Plane), want, chosen()))
        turn("Front")
        w = combo()
        w.activated.emit(w.currentIndex())
        settle(0.3)
        want = space.Rotation.inverted().multVec(toward_reader())
        check("chosen again after the view was turned: it faces the reader again",
              (axis(flat.Plane) - want).Length < 1e-4 and chosen() == "Present view",
              (axis(flat.Plane), want, chosen()))
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.3)
        check("Cancel puts the plane and the automatic position back, no undo step",
              flat.Plane.isSame(first, 1e-9) and flat.AutoPlace and doc.UndoCount == steps,
              (flat.Plane, flat.AutoPlace, steps, doc.UndoCount))

        turn("Isometric")
        double_click_object(flat)
        choose("Right")
        put = flat.Plane
        press(QtWidgets.QDialogButtonBox.Ok)
        settle(0.3)
        check("OK keeps it, one undo step", flat.Plane.isSame(put, 1e-9)
              and not flat.AutoPlace and doc.UndoCount == steps + 1, (steps, doc.UndoCount))
        double_click_object(flat)
        check("opened again, the list says where it is", chosen() == "Right", chosen())
        press(QtWidgets.QDialogButtonBox.Cancel)
        doc.undo()
        pump(20)
        check("undone, it is back", flat.Plane.isSame(first, 1e-9) and flat.AutoPlace,
              (flat.Plane, flat.AutoPlace))

        # ---- a width: only what holds its line ----
        def ends():
            xs = [v.Point.x for v in width.Presentation.childShapes()[0].Vertexes]
            return round(min(xs), 6), round(max(xs), 6)

        double_click_object(width)
        check("a width has the planes that hold its line",
              entries() == ["Automatic", "Top", "Front", "Present view"], entries())
        for name in ("Top", "Front", "Present view"):
            choose(name)
            check("%s: its line stays whole" % name,
                  chosen() == name and ends() == (0.0, 40.0)
                  and abs(axis(width.Plane).x) < 1e-6, (chosen(), ends(), axis(width.Plane)))
        choose("Front")
        was = width.Plane
        # along its line there is no view of it
        view.setCameraOrientation(space.Rotation.multiply(
            App.Rotation(V(0, 0, 1), 90)).multiply(App.Rotation(V(1, 0, 0), 90)))
        settle(0.5)
        w = combo()
        w.activated.emit(w.findText("Present view"))
        settle(0.3)
        said = field(QtWidgets.QLabel, "pickNote")
        check("Present view along its line: refused, said why, nothing changed",
              width.Plane.isSame(was, 1e-9) and chosen() == "Front" and said is not None
              and said.isVisible() and "turn the view" in said.text(),
              (chosen(), said and said.text()))
        choose("Automatic")
        check("and the reason goes with the next choice",
              said is not None and not said.isVisible() and width.AutoPlace)
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.3)

        # ---- a diameter, and one in a stack ----
        turn("Isometric")
        double_click_object(dia)
        check("a diameter has no choice of plane", panel() is not None and combo() is None,
              entries())
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.3)
        double_click_object(under)
        if combo() is not None:
            choose("Front")
        check("one under a tolerance has the tolerance's, and both go",
              combo() is not None and chosen() == "Front"
              and parallel(axis(position.Plane), V(0, 1, 0))
              and parallel(axis(under.Plane), V(0, 1, 0)),
              (entries(), axis(position.Plane), axis(under.Plane)))
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.3)
        check("Cancel puts both back", position.AutoPlace
              and parallel(axis(position.Plane), V(0, 0, 1))
              and parallel(axis(under.Plane), V(0, 0, 1)),
              (axis(position.Plane), axis(under.Plane)))
        check("nothing was reported as an error", not reported, reported[:3])
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        App.Console.DetachObserver(observe)
    except Exception:
        pass
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def close_modals():
    # A command that refuses shows a message box, which would hang the run:
    # it is closed and said
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        text = getattr(w, "text", lambda: "")()
        note("FAIL a modal dialog came up | " + str(text))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(1500, run)
