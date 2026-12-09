"""The notice a plain Escape gets in an edit it no longer ends
(Gui::EscapeEndsEditNotice; the transition aid the user chose, 2026-12-09).

Escape stopped ending edits; Shift+Esc (End edit) does. A user used to the
old key presses Escape and sees nothing happen, so the edit's 3D view says
so, bottom-centre, with two buttons. Claims:
  - not shown when Escape quits a sketch tool, nor when it cancels a point
    drag;
  - shown on a plain Escape with nothing to cancel, in the edit's view,
    bottom-centre and clear of the corners, naming the key End edit has;
    the focus stays where it was;
  - it follows the view's resize; it hides after ten seconds; it shows once
    per edit session;
  - it goes with the edit (Shift+Esc);
  - an Escape in the edit's task panel shows it in the edit's view;
  - "Let Esc end edits again" turns View/EscapeEndsEdit on, and the next
    Escape leaves the edit;
  - after three shows it shows no more; "Do not show again" sets the count
    to three.

It is a child widget, not drawn into the GL frame: a render dump or a
screenshot of the view's frame does not see it (no claim here).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "EscNotice"
VIEW = "User parameter:BaseApp/Preferences/View"
COUNT = "EscapeEndsEditNoticeShown"
state = {"done": False}


def note(msg):
    with open(RESULT, "a") as f:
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


def in_edit():
    return gdoc().getInEdit() is not None


def view3d():
    return gdoc().mdiViewsOfType("Gui::View3DInventor")[0]


def viewer_widget():
    return view3d().graphicsView()


def gl():
    return viewer_widget().viewport()


def focus():
    return QtWidgets.QApplication.focusWidget()


def notices():
    return [w for w in viewer_widget().findChildren(QtWidgets.QFrame, "EscapeEndsEditNotice")
            if w.isVisible()]


def all_notices():
    found = []
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QFrame, "EscapeEndsEditNotice"):
        if w.isVisible():
            found.append(w)
    return found


def escape(target=None):
    w = target or focus() or FreeCADGui.getMainWindow()
    for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            w, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    settle(0.6)


def shift_escape():
    QtTest.QTest.keyClick(focus() or FreeCADGui.getMainWindow(), QtCore.Qt.Key_Escape,
                          QtCore.Qt.ShiftModifier)
    settle(0.8)


def task_view():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        if w.metaObject().className() == "Gui::TaskView::TaskView" and w.isVisible():
            return w
    return None


def enter(sk):
    gdoc().setEdit(sk)
    settle(1.0)
    gl().setFocus()
    settle(0.3)


def leave():
    if in_edit():
        gdoc().resetEdit()
        settle(0.5)


def count():
    return FreeCAD.ParamGet(VIEW).GetInt(COUNT, 0)


def placed(n):
    """Bottom-centre of the view, clear of its corners."""
    v = viewer_widget()
    g = n.geometry()
    cx = g.x() + g.width() / 2.0
    w, h = v.width(), v.height()
    corner = min(w / 5.0, 160)
    ok = (abs(cx - w / 2.0) <= 2 and h - 40 <= g.bottom() <= h
          and g.x() >= corner - 1 and g.right() <= w - corner + 1)
    return ok, (g.x(), g.y(), g.width(), g.height(), w, h)


def point_drag(sk, with_escape=True):
    """Press on the line's end point, move, Escape while held, release."""
    # Past the double-click interval since the last click, or the press
    # can be taken as the second click of a double click.
    settle(0.8)
    x, y = view3d().getPointOnScreen(FreeCAD.Vector(10, 5, 0))
    h = view3d().getSize()[1]
    start = QtCore.QPoint(int(x), int(h - 1 - y))
    # Through the main window's QWindow, in its coordinates: mouse events
    # QTest sends to the viewport widget itself never reach Coin (no
    # preselection, no press on the point), so the drag would be no drag.
    mw = FreeCADGui.getMainWindow()
    win = mw.windowHandle()

    def at(p):
        return gl().mapTo(mw, p)

    QtTest.QTest.mouseMove(win, at(start))
    settle(0.2)
    QtTest.QTest.mousePress(win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at(start))
    settle(0.1)
    for i in range(1, 8):
        QtTest.QTest.mouseMove(win, at(start + QtCore.QPoint(5 * i, 3 * i)))
        settle(0.03)
    if with_escape:
        escape(gl())
    QtTest.QTest.mouseRelease(win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                              at(start + QtCore.QPoint(35, 21)))
    settle(0.5)
    return sk.getPoint(0, 2)


def run():
    try:
        import Part

        FreeCAD.ParamGet(VIEW).RemInt(COUNT)
        FreeCAD.ParamGet(VIEW).RemBool("EscapeEndsEdit")
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = FreeCAD.newDocument(DOC)
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(10, 5, 0)), False)
        doc.recompute()
        settle(1.0)

        # -- 1: what Escape cancels gets no notice; nothing to cancel does --
        enter(sk)
        FreeCADGui.runCommand("Sketcher_CreateLine")
        settle(0.5)
        gl().setFocus()
        settle(0.2)
        escape(gl())
        check("Escape quitting a sketch tool shows no notice", not all_notices(),
              len(all_notices()))
        # The control first: the same drag without Escape moves the point,
        # so the drag is real; undone, then the drag with Escape. (Not the
        # other way round: without branch sketch-esc-drag-redraws, after an
        # Escape-cancelled point drag the sketch drags no point until the
        # edit ends -- the fault that branch fixes.)
        moved = point_drag(sk, with_escape=False)
        check("(the same drag without Escape moves the point: the drag is real)",
              (moved - FreeCAD.Vector(10, 5, 0)).Length > 0.5, moved)
        doc.undo()
        settle(0.5)
        check("(undone)", (sk.getPoint(0, 2) - FreeCAD.Vector(10, 5, 0)).Length < 1e-6,
              sk.getPoint(0, 2))
        end = point_drag(sk)
        check("Escape cancels a point drag: the end point stays",
              (end - FreeCAD.Vector(10, 5, 0)).Length < 1e-6, end)
        check("and shows no notice", not all_notices(), len(all_notices()))
        check("and the edit is still on", in_edit())
        gl().setFocus()
        settle(0.2)
        had = focus()
        escape(gl())
        found = notices()
        check("a plain Escape with nothing to cancel shows the notice in the edit's view",
              len(found) == 1, len(found))
        check("and only there", len(all_notices()) == 1, len(all_notices()))
        check("the count is 1", count() == 1, count())
        if found:
            n = found[0]
            text = n.findChild(QtWidgets.QLabel, "text").text()
            # The key as the platform writes it, as the notice does (NativeText):
            # "Shift+Esc" on Linux and Windows, the modifier and key symbols on
            # macOS.
            key = QtGui.QKeySequence("Shift+Esc").toString(QtGui.QKeySequence.NativeText)
            check("it names End edit's key", key in text, (key, text))
            ok, geo = placed(n)
            check("bottom-centre, clear of the corners", ok, geo)
            check("the focus stays where it was", focus() is had,
                  focus().metaObject().className() if focus() else None)
            check("the edit is still on", in_edit())
            mw.showNormal()
            settle(0.3)
            mw.resize(1000, 700)
            settle(0.8)
            ok, geo2 = placed(n)
            check("it follows the view's resize", ok and geo2[4:] != geo[4:], (geo, geo2))
            mw.showMaximized()
            settle(0.8)
            settle(10.0)
            check("it hides after ten seconds", not notices(), len(notices()))
        escape(gl())
        check("a second Escape in the same edit shows it no more", not all_notices(),
              len(all_notices()))
        shift_escape()
        check("Shift+Esc ends the edit", not in_edit())

        # -- 2: it goes with the edit ----------------------------------------
        enter(sk)
        escape(gl())
        check("a new edit shows it again", len(notices()) == 1, count())
        shift_escape()
        check("and Shift+Esc takes it away with the edit", not in_edit() and not all_notices(),
              (in_edit(), len(all_notices())))

        # -- 3: through the task panel; Let Esc end edits again ---------------
        enter(sk)
        tv = task_view()
        target = None
        if tv is not None:
            for w in tv.findChildren(QtWidgets.QWidget):
                if w.isVisible() and w.focusPolicy() != QtCore.Qt.NoFocus:
                    target = w
                    break
        if target is not None:
            target.setFocus()
            settle(0.3)
        had = focus()
        escape(tv)
        found = notices()
        check("an Escape in the edit's task panel shows it in the edit's view",
              tv is not None and len(found) == 1, (tv is not None, len(found)))
        check("the focus stays in the task panel", focus() is had,
              focus().metaObject().className() if focus() else None)
        check("the count is 3", count() == 3, count())
        if found:
            btn = found[0].findChild(QtWidgets.QPushButton, "letEscEnd")
            QtTest.QTest.mouseClick(btn, QtCore.Qt.LeftButton)
            settle(0.5)
            check("Let Esc end edits again turns EscapeEndsEdit on",
                  FreeCAD.ParamGet(VIEW).GetBool("EscapeEndsEdit", False))
            check("and closes the notice", not all_notices(), len(all_notices()))
            gl().setFocus()
            settle(0.2)
            escape(gl())
            check("and the next Escape leaves the edit", not in_edit())
        leave()
        FreeCAD.ParamGet(VIEW).RemBool("EscapeEndsEdit")

        # -- 4: three shows, then none; Do not show again ---------------------
        enter(sk)
        escape(gl())
        check("after three shows it shows no more", not all_notices() and count() == 3,
              (len(all_notices()), count()))
        leave()
        FreeCAD.ParamGet(VIEW).SetInt(COUNT, 0)
        enter(sk)
        escape(gl())
        found = notices()
        if check("with the count reset it shows", len(found) == 1, len(found)):
            btn = found[0].findChild(QtWidgets.QPushButton, "doNotShowAgain")
            QtTest.QTest.mouseClick(btn, QtCore.Qt.LeftButton)
            settle(0.5)
            check("Do not show again sets the count to 3", count() == 3, count())
            check("and closes it", not all_notices(), len(all_notices()))
            check("leaving the preference as it was",
                  not FreeCAD.ParamGet(VIEW).GetBool("EscapeEndsEdit", False))
        leave()
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    FreeCAD.ParamGet(VIEW).RemBool("EscapeEndsEdit")
    FreeCAD.ParamGet(VIEW).RemInt(COUNT)
    try:
        leave()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
