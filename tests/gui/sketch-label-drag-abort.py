"""A sketch constraint's label drag is aborted by Escape or another mouse
button, as every drag is (docs/DragAbort.md).

Dragging a dimension's label writes the label's place on every move, in a
"Drag Constraint" step the first move opens. Escape only forgot which
constraint was dragged: the label stayed where the drag had left it, the
step stayed open, the release closed nothing, and the next label drag found
the stale step and opened none of its own. Another button went on to its
own work: the right one to the context menu, the middle one to a pan.

Claims, for a driving distance (Esc, right, middle), a reference distance
and a radius (Esc, right), a constraint icon (Esc), and the driving
distance again with undo off (Esc):
  - (control) the label is found: hovering it preselects that constraint;
  - (control) each gesture's press and path are inside the view and clear
    of the navigation cube, which takes a press on its square
    (navi_cube_box.py, register 689); when the labels found leave too
    little room, the view is zoomed out about its middle and they are
    found again;
  - after the abort, and more moves and the release: every label as at
    the press, every geometry point as at the press, no undo step, no
    open step, no recompute mark, the sketch drawn as before the press,
    the camera where it was (no pan), no menu, the edit still on;
  - a normal drag then moves the label in one step, "Drag Constraint",
    which an undo takes back;
  - (control, for a label) the view shows the drag before the abort: so
    "drawn as before the press" can see a label left where the drag had it.
The view is read as window_picture.py has it: the screen under Xvfb, the
window's own grab on Windows (the hidden desktop's screen is the user's or
black). That grab paints the view anew, so it sees a label not put back,
not a missed screen update.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import widget_image  # noqa: E402
from navi_cube_box import frame_clear, path_clear  # noqa: E402
from render_capture import need_one_size  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "LabelDrag"
state = {"done": False}
V = FreeCAD.Vector
Qt = QtCore.Qt


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def gdoc():
    return FreeCADGui.getDocument(DOC)


def view3d():
    return gdoc().mdiViewsOfType("Gui::View3DInventor")[0]


def gl():
    return view3d().graphicsView().viewport()


def win():
    """The main window's QWindow, where the pointer goes in: a mouse event
    sent to the viewport widget never reaches Coin on Windows (as
    tests/gui/drag-keeps-the-view.py found)"""
    return FreeCADGui.getMainWindow().windowHandle()


def at(world):
    """A world point's place in the main window's coordinates"""
    x, y = view3d().getPointOnViewport(V(*world))
    h = view3d().getSize()[1]
    g = gl().mapToGlobal(QtCore.QPoint(int(round(x)), int(round(h - 1 - y))))
    return FreeCADGui.getMainWindow().mapFromGlobal(g)


def move(p, buttons_held=False):
    QtTest.QTest.mouseMove(win(), p)
    settle(0.05 if buttons_held else 0.02)


def escape():
    w = gl()
    for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                 QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            w, QtGui.QKeyEvent(kind, Qt.Key_Escape, Qt.NoModifier))
    settle(0.4)


def preselected():
    p = FreeCADGui.Selection.getPreselection()
    return [s.split(".")[-1] for s in p.SubElementNames] if p.ObjectName else []


def away():
    """The pointer off the sketch, the preselection gone"""
    corner = gl().mapToGlobal(QtCore.QPoint(30, gl().height() - 30))
    move(FreeCADGui.getMainWindow().mapFromGlobal(corner))
    settle(0.3)


def find(name, candidates):
    """The first of the world points that preselects the constraint"""
    away()
    for w in candidates:
        move(at(w))
        if name in preselected():
            settle(0.2)
            if name in preselected():
                return w
    return None


def grid(x0, x1, y0, y1, step):
    out = []
    y = y0
    while y <= y1 + 1e-9:
        x = x0
        while x <= x1 + 1e-9:
            out.append((x, y, 0))
            x += step
        y += step
    return out


def screen():
    """The view's pixels as shown (window_picture.py)"""
    import numpy

    settle(0.5)
    img = widget_image(gl())
    return numpy.frombuffer(bytes(img.constBits()), numpy.uint8).reshape(
        img.height(), img.bytesPerLine())[:, :img.width() * 4].copy()


def differing(a, b):
    """Pixels that differ by more than a little. A view that changed size (a
    panel or a notice took room from it) ends the row, both sizes said."""
    import numpy

    a, b = (p.reshape(p.shape[0], -1, 4) for p in (a, b))
    need_one_size(a, b)
    d = numpy.abs(a.astype(int) - b.astype(int))[:, :, :3]
    return int((d.max(axis=2) > 24).sum())


class Popups:
    """Records and closes any menu that opens (a context menu's exec() is
    modal and would hold the test)"""

    def __init__(self):
        self.seen = []
        self.timer = QtCore.QTimer()
        self.timer.setInterval(30)
        self.timer.timeout.connect(self.poll)

    def poll(self):
        popup = QtWidgets.QApplication.activePopupWidget()
        if popup is not None:
            self.seen.append([a.text() for a in popup.actions()][:4])
            popup.close()

    def __enter__(self):
        self.timer.start()
        return self

    def __exit__(self, *exc):
        settle(0.4)
        self.poll()
        self.timer.stop()
        return False


def labels(sk):
    return [(c.LabelDistance, c.LabelPosition) for c in sk.Constraints]


def points(sk):
    out = []
    for i in range(sk.GeometryCount):
        for pos in (1, 2, 3):
            try:
                p = sk.getPoint(i, pos)
                out.append((round(p.x, 9), round(p.y, 9)))
            except Exception:
                pass
    return out


def camera():
    return view3d().getCamera()


def gesture(start, how, mid=None):
    """Press the left button on start, move, call mid() if given, abort by
    how (or release when how is None), then move on and release"""
    settle(0.8)  # past the double-click interval
    move(start + QtCore.QPoint(10, 10))
    move(start + QtCore.QPoint(4, 4))
    move(start)
    settle(0.3)
    QtTest.QTest.mousePress(win(), Qt.LeftButton, Qt.NoModifier, start)
    settle(0.1)
    for i in range(1, 7):
        move(start + QtCore.QPoint(6 * i, 4 * i), True)
    if mid is not None:
        mid()
    here = start + QtCore.QPoint(36, 24)
    with Popups() as pops:
        if how == "esc":
            escape()
        elif how in ("right", "middle"):
            button = Qt.RightButton if how == "right" else Qt.MiddleButton
            QtTest.QTest.mousePress(win(), button, Qt.NoModifier, here)
            settle(0.1)
            for i in range(1, 4):
                move(here + QtCore.QPoint(8 * i, 5 * i), True)
            QtTest.QTest.mouseRelease(win(), button, Qt.NoModifier,
                                      here + QtCore.QPoint(24, 15))
            settle(0.2)
        if how is not None:
            for i in range(1, 4):
                move(here + QtCore.QPoint(-6 * i, 6 * i), True)
            here = here + QtCore.QPoint(-18, 18)
        QtTest.QTest.mouseRelease(win(), Qt.LeftButton, Qt.NoModifier, here)
        settle(0.6)
    return pops.seen


# The pointer's offsets from the label pressed, all gesture() takes it through
GESTURE = ([(10, 10), (4, 4), (0, 0)] + [(6 * i, 4 * i) for i in range(1, 7)]
           + [(36 + 8 * i, 24 + 5 * i) for i in range(1, 4)]
           + [(36 - 6 * i, 24 + 6 * i) for i in range(1, 4)])


def clear_to_press(what, place):
    """(control) the gesture from place is inside the view and clear of the
    navigation cube"""
    ok, why = path_clear(view3d(), [V(*place)], GESTURE)
    return check("%s: (control) pressed and dragged inside the view, clear of the "
                 "navigation cube" % what, ok, why)


def aborts(doc, sk, what, name, place, how):
    """One abort, checked"""
    if not clear_to_press("%s, %s" % (what, how), place):
        return
    p = at(place)
    away()
    before = screen()
    lab0, pts0, cam0 = labels(sk), points(sk), camera()
    undo0 = doc.UndoCount
    touched0 = "Touched" in sk.State
    held = []
    seen = gesture(p, how, mid=lambda: held.append(screen()))
    away()
    after = screen()
    tag = "%s, %s" % (what, how)
    shown = differing(before, held[0]) if held else 0
    if what == "constraint icon":
        # an icon drag moves nothing to see
        note("INFO %s: the view before the abort, %d pixels differ" % (tag, shown))
    else:
        check("%s: (control) the view shows the drag before the abort" % tag, shown >= 30,
              "%d pixels differ" % shown)
    check("%s: the labels are as at the press" % tag, labels(sk) == lab0,
          (lab0[int(name[10:]) - 1], labels(sk)[int(name[10:]) - 1]))
    check("%s: every point as at the press" % tag, points(sk) == pts0)
    check("%s: no undo step" % tag, doc.UndoCount == undo0, doc.UndoNames[:3])
    check("%s: no step left open" % tag, FreeCAD.getActiveTransaction() is None,
          FreeCAD.getActiveTransaction())
    check("%s: no recompute mark" % tag, ("Touched" in sk.State) == touched0, sk.State)
    n = differing(before, after)
    check("%s: drawn as before the press" % tag, n < 30, n)
    check("%s: no pan" % tag, camera() == cam0)
    check("%s: no menu" % tag, not seen, seen)
    check("%s: still in the edit" % tag, gdoc().getInEdit() is not None)
    if n >= 30:
        for t, a in (("before", before), ("after", after)):
            h, w = a.shape[0], a.shape[1] // 4
            QtGui.QImage(a.tobytes(), w, h, w * 4, QtGui.QImage.Format_RGB32).save(
                os.path.join(OUT, "%s-%s.png" % (tag.replace(" ", "-").replace(",", ""), t)))


def commits(doc, sk, what, name, place):
    """A normal drag after the aborts: one step, which an undo takes back"""
    if not clear_to_press(what + ", a normal drag", place):
        return
    idx = int(name[10:]) - 1
    lab0 = labels(sk)[idx]
    undo0 = doc.UndoCount
    gesture(at(place), None)
    away()
    check("%s: a normal drag then moves the label" % what, labels(sk)[idx] != lab0,
          (lab0, labels(sk)[idx]))
    check("%s: in one step, Drag Constraint" % what,
          doc.UndoCount == undo0 + 1 and doc.UndoNames[:1] == ["Drag Constraint"],
          doc.UndoNames[:3])
    check("%s: and the step is closed" % what, FreeCAD.getActiveTransaction() is None,
          FreeCAD.getActiveTransaction())
    doc.undo()
    settle(0.5)
    check("%s: which an undo takes back" % what, labels(sk)[idx] == lab0,
          (lab0, labels(sk)[idx]))


def run():
    try:
        import Part
        import Sketcher

        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        # under-constrained on purpose: a solve could move the geometry
        sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(20, 0, 0)), False)
        sk.addGeometry(Part.LineSegment(V(0, 30, 0), V(20, 40, 0)), False)
        sk.addGeometry(Part.Circle(V(45, 15, 0), V(0, 0, 1), 6), False)
        sk.addConstraint(Sketcher.Constraint("Distance", 0, 20.0))      # Constraint1
        sk.addConstraint(Sketcher.Constraint("DistanceX", 1, 1, 1, 2, 20.0))  # 2
        sk.setDriving(1, False)                                         # reference
        sk.addConstraint(Sketcher.Constraint("Radius", 2, 6.0))         # Constraint3
        sk.addConstraint(Sketcher.Constraint("Horizontal", 0))          # Constraint4
        doc.recompute()
        settle(0.5)
        gdoc().setEdit(sk)
        settle(1.0)
        view3d().viewTop()
        view3d().fitAll()
        settle(1.0)
        gl().setFocus()
        doc.clearUndos()
        doc.recompute()
        settle(0.5)

        def find_all():
            return {
                "Constraint1": find("Constraint1",
                                    [(10, y, 0) for y in (10, -10, 8, -8, 12, -12)]
                                    + grid(2, 18, -16, 16, 1.5)),
                "Constraint2": find("Constraint2", grid(-2, 22, 18, 52, 1.5)),
                "Constraint3": find("Constraint3", grid(33, 60, 3, 27, 1.5)),
                "Constraint4": find("Constraint4", grid(0, 22, -8, 8, 1.0)),
            }

        where = find_all()
        # every gesture's press and path clear of the navigation cube and the
        # view's edges: if not, zoomed out and the labels found again (a label
        # keeps its offset in pixels, not its place in the model)
        found = [V(*w) for w in where.values() if w is not None]
        clear, why = path_clear(view3d(), found, GESTURE)
        if not clear:
            framed, why = frame_clear(view3d(), found, GESTURE)
            note("INFO zoomed out to clear the labels' gestures: %s, %s" % (framed, why))
            settle(1.0)
            where = find_all()
        for name, w in where.items():
            check("(the %s label is found: hovering it preselects it)" % name,
                  w is not None, w)
        away()

        cases = [
            ("driving distance", "Constraint1", ("esc", "right", "middle")),
            ("reference distance", "Constraint2", ("esc", "right")),
            ("radius", "Constraint3", ("esc", "right")),
            ("constraint icon", "Constraint4", ("esc",)),
        ]
        for what, name, hows in cases:
            if where[name] is None:
                continue
            for how in hows:
                aborts(doc, sk, what, name, where[name], how)
        if where["Constraint1"] is not None:
            commits(doc, sk, "driving distance", "Constraint1", where["Constraint1"])
        if where["Constraint3"] is not None:
            commits(doc, sk, "radius", "Constraint3", where["Constraint3"])

        # undo off: no step to abort, the labels still go back
        doc.UndoMode = 0
        settle(0.2)
        if where["Constraint1"] is not None:
            aborts(doc, sk, "driving distance, undo off", "Constraint1",
                   where["Constraint1"], "esc")
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        if gdoc() and gdoc().getInEdit():
            gdoc().resetEdit()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
