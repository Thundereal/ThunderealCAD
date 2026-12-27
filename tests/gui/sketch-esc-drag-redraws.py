"""A sketch drag cancelled with Escape leaves the sketch drawn as it is,
and the next drag works.

A drag moves the geometry in a temporary solve and draws that; Escape
puts the sketch back (ViewProviderSketch::cancelDragMove). The data was
put back, but nothing drew it: the view kept the dragged picture, the
vertex drawn where the drag had left it, so the point under the pointer
was not there to preselect, a press on it only selected it, and no point
or curve could be dragged from where it really is until something redrew
the sketch. Claims, for a point and for a curve:
  - (control) where it is pressed and the drag's path are inside the view
    and clear of the navigation cube, which takes a press on its square
    (navi_cube_box.py; register 689: a wider task panel once put the point
    under the cube). The view is zoomed out about its middle as far as that
    takes;
  - (control) the same drag without Escape moves it, in one undo step;
  - Escape while the button is down: it stays, and no undo step;
  - (control) the view shows the drag: a grab before Escape differs from
    the grab before the drag -- so the next claim can see a picture left
    as the drag had it;
  - the view shows it back: a grab after the cancel is the grab before the
    drag;
The view is read as window_picture.py has it: the screen under Xvfb, the
window's own grab on Windows (the hidden desktop's screen is the user's or
black). That grab paints the view anew, so it sees a sketch not drawn back
(this fix: cancelDragMove draws the sketch), not a missed screen update.
  - it is drawn where it is: hovering it preselects it;
  - the next drag from there moves it, in one undo step.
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

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "EscDrag"
state = {"done": False}
V = FreeCAD.Vector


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
    sent to the viewport widget never reaches Coin on Windows, so nothing
    preselects and a press takes no point (as tests/gui/drag-keeps-the-view.py
    found); the window takes the platform's path on every system"""
    return FreeCADGui.getMainWindow().windowHandle()


def at(world):
    """A world point's place in the main window's coordinates"""
    x, y = view3d().getPointOnViewport(world)
    h = view3d().getSize()[1]
    r = gl().devicePixelRatioF()  # the view's pixels are the screen's
    g = gl().mapToGlobal(QtCore.QPoint(int(round(x / r)), int(round((h - 1 - y) / r))))
    return FreeCADGui.getMainWindow().mapFromGlobal(g)


def escape():
    w = gl()
    for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                 QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            w, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    settle(0.6)


def preselected():
    p = FreeCADGui.Selection.getPreselection()
    return (p.ObjectName, list(p.SubElementNames))


def hover(world):
    """Come to a sketch point from a little way off, as a pointer does"""
    p = at(world)
    for k in (12, 8, 4, 0):
        QtTest.QTest.mouseMove(win(), p + QtCore.QPoint(k, k))
        settle(0.05)
    settle(0.3)
    return p


def drag(world, with_escape, mid=None):
    """Press on a sketch point, move 35, 21 pixels, call mid() if given,
    Escape while held if asked, release"""
    settle(0.8)  # past the double-click interval
    start = hover(world)
    QtTest.QTest.mousePress(win(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, start)
    settle(0.1)
    for i in range(1, 8):
        QtTest.QTest.mouseMove(win(), start + QtCore.QPoint(5 * i, 3 * i))
        settle(0.05)
    if mid is not None:
        mid()
    if with_escape:
        escape()
    QtTest.QTest.mouseRelease(win(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                              start + QtCore.QPoint(35, 21))
    settle(0.6)


# The pointer's offsets from the point pressed: hover()'s approach and drag()'s
# path
PATH = [(k, k) for k in (12, 8, 4, 0)] + [(5 * i, 3 * i) for i in range(1, 8)]


def away():
    """The pointer off the sketch, the preselection gone"""
    corner = gl().mapToGlobal(QtCore.QPoint(40, gl().height() - 40))
    QtTest.QTest.mouseMove(win(), FreeCADGui.getMainWindow().mapFromGlobal(corner))
    settle(0.3)


def screen():
    """The view's pixels as shown (window_picture.py)"""
    import numpy

    settle(0.5)
    img = widget_image(gl())
    return numpy.frombuffer(bytes(img.constBits()), numpy.uint8).reshape(
        img.height(), img.bytesPerLine())[:, :img.width() * 4].copy()


def differing(a, b):
    """Pixels that differ by more than a little in any channel"""
    import numpy

    d = numpy.abs(a.astype(int) - b.astype(int)).reshape(a.shape[0], -1, 4)[:, :, :3]
    return int((d.max(axis=2) > 24).sum())


def save_pair(what, before, after):
    """Both grabs beside the result, for a look at what differs"""
    for tag, a in (("before", before), ("after", after)):
        h, w = a.shape[0], a.shape[1] // 4
        img = QtGui.QImage(a.tobytes(), w, h, w * 4, QtGui.QImage.Format_RGB32)
        img.save(os.path.join(OUT, "%s-%s.png" % (what.replace(" ", "-"), tag)))


def case(doc, sk, what, grab, read, home, sub):
    """grab: where to press; read(): the geometry's place now; home: where
    it is; sub: the element name the preselection holds"""
    def moved():
        return (read() - home).Length > 0.3

    ok, why = path_clear(view3d(), [grab], PATH)
    if not check("%s: (control) pressed and dragged inside the view, clear of the "
                 "navigation cube" % what, ok, why):
        return
    doc.clearUndos()
    drag(grab, with_escape=False)
    check("%s: (control) a drag without Escape moves it" % what, moved(), read())
    check("%s: (control) in one undo step" % what, doc.UndoNames == ["Drag Point"]
          or doc.UndoNames == ["Drag Curve"], doc.UndoNames)
    doc.undo()
    settle(0.6)
    check("%s: (control) undone" % what, not moved(), read())
    away()
    doc.clearUndos()

    before = screen()
    held = []
    drag(grab, with_escape=True, mid=lambda: held.append(screen()))
    check("%s: Escape while dragging: it stays" % what, not moved(), read())
    check("%s: and no undo step" % what, doc.UndoCount == 0, doc.UndoNames)
    away()
    after = screen()
    shown = differing(before, held[0]) if held else 0
    check("%s: (control) the view shows the drag before Escape" % what, shown >= 40,
          "%d pixels differ" % shown)
    n = differing(before, after)
    if n >= 40:
        save_pair(what, before, after)
    check("%s: the view shows it back where it was (as before the drag)" % what,
          n < 40, "%d pixels differ" % n)
    hover(grab)
    pre = preselected()
    check("%s: drawn where it is: hovering it preselects it" % what,
          pre[0] == sk.Name and any(sub in s.lower() for s in pre[1]), pre)
    away()
    drag(grab, with_escape=False)
    check("%s: the next drag moves it" % what, moved(), read())
    check("%s: in one undo step" % what, doc.UndoCount == 1, doc.UndoNames)
    doc.undo()
    settle(0.6)
    away()


def run():
    try:
        import Part

        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = FreeCAD.newDocument(DOC)
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 5, 0)), False)
        sk.addGeometry(Part.LineSegment(V(0, -6, 0), V(10, -6, 0)), False)
        doc.recompute()
        settle(1.0)
        gdoc().setEdit(sk)
        settle(1.0)
        gl().setFocus()
        settle(0.3)
        # both places pressed clear of the navigation cube and the view's edges
        framed, why = frame_clear(view3d(), [V(10, 5, 0), V(3.3, -6, 0)], PATH)
        note("INFO framed: %s, %s" % (framed, why))
        settle(0.5)

        case(doc, sk, "a point", V(10, 5, 0), lambda: sk.getPoint(0, 2), V(10, 5, 0),
             "vertex2")
        # the second line, by a point a third of the way along: not a vertex
        case(doc, sk, "a curve", V(3.3, -6, 0), lambda: sk.getPoint(1, 1), V(0, -6, 0),
             "edge2")
        check("the edit is still on", gdoc().getInEdit() is not None)
        gdoc().resetEdit()
        settle(0.5)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        if gdoc() and gdoc().getInEdit() is not None:
            gdoc().resetEdit()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
