# SPDX-License-Identifier: LGPL-2.1-or-later
"""After a drag aborted in the 3D view, every navigation style works as before.

Gui::DragAbort (docs/DragAbort.md) takes everything after an abort until the
drag's button comes up, the release included, so the 3D view's navigation
style never sees that button come up. The styles keep the buttons' state from
the events they see (NavigationStyle::button1down..., the gesture style's
mbstate), so a style could go on believing the button is down.

For each navigation style: the same probes are run once from a clean state
(the control) and once right after a sketch constraint label drag aborted by
Esc (and, in the first style judged, by the right button) -- a move with no
button held, a middle-button drag, a right-button drag and a left-button drag
in the 3D view, and a right click on the status bar. Each probe starts from
the same camera and an empty selection; after the abort it must end exactly
as in the control: the same camera (no pan, rotate or zoom the control did
not do), the same selection, the same menu or none.

Before the fixes (2026-12-09, macOS): the first middle or right drag after an
abort did not pan in the CAD, Blender, Gesture and OpenCascade styles, and in
OpenSCAD's the next move turned the view (NavigationStyle::
letGoOfUnheldButtons); a right click on the status bar opened no menu in any
style (Gui::DragAbort took the events at the window, docs/DragAbort.md sec 3).
A style where a left drag on a label does not drag it is not judged:
Inventor's, and OpenSCAD's, where the left button turns the view and the
label moves at most at the first move. Judging OpenSCAD on that made the
test unstable: whether the first move reached the label decided whether an
Esc found a drag to abort.

Each style's control cameras are written as CAMERA lines: a build's are
compared with main's to the last digit (a plain gesture ends as before).
"""

import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import view_to_window  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "NavAbort"
ONLY = os.environ.get("DA_STYLES", "")  # a comma-separated subset, for a probe run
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
    sent to the viewport widget never reaches Coin on Windows"""
    return FreeCADGui.getMainWindow().windowHandle()


def at(world):
    x, y = view3d().getPointOnViewport(V(*world))
    return view_to_window(view3d(), x, y)


def move(p, held=False):
    QtTest.QTest.mouseMove(win(), p)
    settle(0.05 if held else 0.02)


def escape():
    w = gl()
    for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                 QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(w, QtGui_key(kind))
    settle(0.4)


def QtGui_key(kind):
    from PySide import QtGui

    return QtGui.QKeyEvent(kind, Qt.Key_Escape, Qt.NoModifier)


def preselected():
    p = FreeCADGui.Selection.getPreselection()
    return [s.split(".")[-1] for s in p.SubElementNames] if p.ObjectName else []


def corner():
    g = gl().mapToGlobal(QtCore.QPoint(30, gl().height() - 30))
    return FreeCADGui.getMainWindow().mapFromGlobal(g)


def inside():
    """Where the probes start: in the 3D view, left of the sketch, the probe
    moving up and right (80, -48) staying in the view"""
    g = gl().mapToGlobal(QtCore.QPoint(int(gl().width() * 0.12), int(gl().height() * 0.75)))
    return FreeCADGui.getMainWindow().mapFromGlobal(g)


def statusbar():
    """The status bar: where a right click opens the main window's menu"""
    sb = FreeCADGui.getMainWindow().statusBar()
    g = sb.mapToGlobal(QtCore.QPoint(sb.width() // 3, sb.height() // 2))
    return FreeCADGui.getMainWindow().mapFromGlobal(g)


def away():
    move(corner())
    settle(0.3)


def find(name, candidates):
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


class Popups:
    """Records and closes any menu that opens"""

    def __init__(self):
        self.seen = []
        self.timer = QtCore.QTimer()
        self.timer.setInterval(30)
        self.timer.timeout.connect(self.poll)

    def poll(self):
        popup = QtWidgets.QApplication.activePopupWidget()
        if popup is not None:
            self.seen.append([a.text() for a in popup.actions()][:3])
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


def label_drag(start, how):
    """Press the left button on a label, move, abort by how (or release when
    how is None), move on and release"""
    settle(0.8)  # past the double-click interval
    move(start + QtCore.QPoint(10, 10))
    move(start)
    settle(0.3)
    QtTest.QTest.mousePress(win(), Qt.LeftButton, Qt.NoModifier, start)
    settle(0.1)
    for i in range(1, 7):
        move(start + QtCore.QPoint(6 * i, 4 * i), True)
    here = start + QtCore.QPoint(36, 24)
    with Popups() as pops:
        if how == "esc":
            escape()
        elif how == "right":
            QtTest.QTest.mousePress(win(), Qt.RightButton, Qt.NoModifier, here)
            settle(0.1)
            QtTest.QTest.mouseRelease(win(), Qt.RightButton, Qt.NoModifier, here)
            settle(0.2)
        if how is not None:
            for i in range(1, 4):
                move(here + QtCore.QPoint(-6 * i, 6 * i), True)
            here = here + QtCore.QPoint(-18, 18)
        QtTest.QTest.mouseRelease(win(), Qt.LeftButton, Qt.NoModifier, here)
        settle(0.6)
    return pops.seen


BUTTON = {"left": Qt.LeftButton, "middle": Qt.MiddleButton, "right": Qt.RightButton}


def probe(kind):
    """One probe from the same camera and an empty selection; what it left"""
    view3d().setCamera(state["camera"])
    FreeCADGui.Selection.clearSelection()
    settle(0.8)  # past the double-click interval
    start = statusbar() if kind == "statusbar" else inside()
    move(start)
    settle(0.2)
    with Popups() as pops:
        if kind == "statusbar":
            QtTest.QTest.mousePress(win(), Qt.RightButton, Qt.NoModifier, start)
            settle(0.1)
            QtTest.QTest.mouseRelease(win(), Qt.RightButton, Qt.NoModifier, start)
        elif kind == "hover":
            for i in range(1, 9):
                move(start + QtCore.QPoint(10 * i, -6 * i), True)
        else:
            b = BUTTON[kind]
            QtTest.QTest.mousePress(win(), b, Qt.NoModifier, start)
            settle(0.1)
            for i in range(1, 9):
                move(start + QtCore.QPoint(10 * i, -6 * i), True)
            QtTest.QTest.mouseRelease(win(), b, Qt.NoModifier,
                                      start + QtCore.QPoint(80, -48))
        settle(0.6)
    sel = sorted(
        "%s.%s" % (s.ObjectName, n)
        for s in FreeCADGui.Selection.getSelectionEx("", 0) for n in s.SubElementNames)
    return view3d().getCamera(), sel, bool(pops.seen)


PROBES = ("hover", "middle", "right", "left", "statusbar")


def one_style(doc, sk, style, where):
    view3d().setNavigationType(style)
    settle(0.5)
    short = style.split("::")[-1]
    if view3d().getNavigationType() != style:
        check("%s: the style is set" % short, False, view3d().getNavigationType())
        return
    # the drag is real in this style: a release moves the label, undone
    lab0 = labels(sk)
    view3d().setCamera(state["camera"])
    settle(0.3)
    cam0 = view3d().getCamera()
    away()
    label_drag(at(where), None)
    away()
    # a label drag moves the label and leaves the camera: where the style
    # turns the view with the left button (OpenSCAD's) the drag is the
    # view's, the label moving at most at the first move
    turned = view3d().getCamera() != cam0
    real = labels(sk) != lab0 and not turned
    if doc.UndoCount:
        doc.undo()
        settle(0.5)
    if not real:
        # the style does not give a left drag on a label to the sketch: there
        # is no drag to abort, nothing to judge
        note("INFO %s: a left drag on a label does not drag it in this style%s; not judged" % (
            short, " (it turns the view)" if turned else ""))
        return
    check("%s: (a label drag without an abort moves the label: the drag is real)" % short, real)
    control = {}
    for kind in PROBES:
        control[kind] = probe(kind)
        # the control's camera, for comparing a build with main's: a plain
        # gesture must end exactly as before
        note("CAMERA %s %s %s" % (short, kind, " ".join(control[kind][0].split())))
    hows = ("esc", "right") if not state.get("judged") else ("esc",)
    state["judged"] = True
    for how in hows:
        for kind in PROBES:
            view3d().setCamera(state["camera"])
            settle(0.3)
            lab0 = labels(sk)
            away()
            label_drag(at(where), how)
            aborted = labels(sk) == lab0
            got = probe(kind)
            c = control[kind]
            tag = "%s, abort by %s, then %s" % (short, how, kind)
            check("%s: the label drag was aborted" % tag, aborted)
            check("%s: the camera as in the control" % tag, got[0] == c[0],
                  "" if got[0] == c[0] else "control %s | after %s" % (
                      " ".join(c[0].split())[:160], " ".join(got[0].split())[:160]))
            check("%s: the selection as in the control" % tag, got[1] == c[1],
                  "control %s | after %s" % (c[1], got[1]))
            check("%s: a menu as in the control" % tag, got[2] == c[2],
                  "control %s | after %s" % (c[2], got[2]))
            FreeCADGui.Selection.clearSelection()
            away()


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
        sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(20, 0, 0)), False)
        sk.addGeometry(Part.LineSegment(V(0, 30, 0), V(20, 40, 0)), False)
        sk.addConstraint(Sketcher.Constraint("Distance", 0, 20.0))  # Constraint1
        doc.recompute()
        settle(0.5)
        gdoc().setEdit(sk)
        settle(1.0)
        view3d().viewTop()
        view3d().fitAll()
        settle(1.0)
        gl().setFocus()
        doc.clearUndos()
        where = find("Constraint1",
                     [(10, y, 0) for y in (10, -10, 8, -8, 12, -12)] + grid(2, 18, -16, 16, 1.5))
        if not check("(the Constraint1 label is found: hovering it preselects it)",
                     where is not None):
            return
        state["camera"] = view3d().getCamera()
        away()
        styles = [s for s in view3d().listNavigationTypes()
                  if not ONLY or s.split("::")[-1] in ONLY.split(",")]
        note("INFO styles %s" % [s.split("::")[-1] for s in styles])
        for style in styles:
            try:
                one_style(doc, sk, style, where)
            except Exception:
                note("FAIL %s: raised\n%s" % (style, traceback.format_exc()))
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finally:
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
