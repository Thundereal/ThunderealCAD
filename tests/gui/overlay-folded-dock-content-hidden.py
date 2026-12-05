"""A dock folded inside an overlay paints nothing outside its slot.

A dock in an overlay, asked to close by its toggle action or by its entry in
View > Panels, is folded to nothing in the overlay's splitter and stays a
member -- that is the overlay's design (OverlayManager's onToggleDockWidget,
"rely on its splitter size"); whether a close should close is a question of
its own and not claimed here. What was not meant: QSplitter "collapses" a
member by moving it up and left by the slot it computed, and setGeometry()
then grows the dock to its minimum size. The Transaction log's minimum is
579 x 321, the bottom overlay 208 high under Xvfb's 1280x1024: folded, the
log's content stayed 112 px inside the splitter at its full size, and the
overlay painted it over the console, the Animation panel and the left
overlay's selection and property views -- and so was any member the
overlay folds when it unfolds another (Animation and the report view, when
the log came back). A folded member is now moved wholly out of the
splitter, by its real size, as QSplitter means it to be.

Claims, every dock overlaid, the Transaction log in the bottom overlay:
  - at the start no two shown docks' contents overlap;
  - folded by its toggle action: its slot is 0, nothing of it lies in its
    overlay, and no two shown docks' contents overlap (a dock in an overlay
    counted by what of it lies in the overlay's splitter, which is what the
    overlay paints);
  - unfolded by the action again: its content is shown, whole, inside the
    overlay, and still nothing overlaps;
  - the same folded through View > Panels, the entry clicked in the menu
    (on a headless Wayland session, where that popup does not come up, the
    entry is triggered as the click would trigger it, and an INFO line says
    so), and unfolded by the splitter itself (its sizes set, as a drag does);
  - not overlaid, the toggle action closes the dock (the control).
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
NAME = "Transaction log"
STEPS = []
KEEP = []


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def dock(name=NAME):
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d.objectName() == name:
            return d
    return None


def bottom():
    for w in mw().findChildren(QtWidgets.QWidget):
        if cls(w) == "Gui::OverlayTabWidget" and w.objectName() == "OverlayBottom":
            return w
    return None


def splitter():
    tab = bottom()
    for w in (tab.findChildren(QtWidgets.QSplitter) if tab else []):
        return w
    return None


def rect(w):
    return QtCore.QRect(w.mapTo(mw(), QtCore.QPoint(0, 0)), w.size())


def slot():
    sp, d = splitter(), dock()
    if sp is None or d is None or sp.indexOf(d) < 0:
        return None
    return sp.sizes()[sp.indexOf(d)]


def painted(d):
    """The part of a dock's content that can be painted: its rect, and for a
    dock in an overlay only what lies inside the overlay's splitter -- what
    the overlay's effect renders"""
    w = d.widget()
    if w is None or not w.isVisible() or w.width() <= 0 or w.height() <= 0:
        return QtCore.QRect()
    r = rect(w)
    holder = d.parentWidget()
    if isinstance(holder, QtWidgets.QSplitter):
        r = r.intersected(rect(holder))
    return r


def overlaps():
    shown = [(d.objectName(), painted(d)) for d in mw().findChildren(QtWidgets.QDockWidget)]
    shown = [(n, r) for n, r in shown if not r.isEmpty()]
    return [(a, b, ar.intersected(br).getRect()) for i, (a, ar) in enumerate(shown)
            for b, br in shown[i + 1:] if ar.intersects(br)]


def settle(ms=600):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def folded(how):
    check("folded by %s: its slot is 0" % how, slot() == 0, slot())
    check("folded by %s: nothing of it lies in its overlay" % how, painted(dock()).isEmpty(),
          painted(dock()).getRect())
    check("folded by %s: no two shown docks' contents overlap" % how, overlaps() == [], overlaps())


def whole(how):
    d = dock()
    w = d.widget()
    tab = bottom()
    inside = tab is not None and w is not None and not painted(d).isEmpty() \
        and rect(tab).left() - 2 <= rect(w).left() and rect(w).right() <= rect(tab).right() + 2 \
        and rect(tab).top() - 2 <= rect(w).top()
    check("unfolded by %s: its content is shown, inside the overlay" % how,
          slot() and inside, (slot(), rect(w).getRect() if w else None,
                              rect(tab).getRect() if tab else None))
    check("unfolded by %s: no two shown docks' contents overlap" % how, overlaps() == [], overlaps())


def start():
    assert FreeCAD.getUserConfigDir().startswith(os.environ["FREECAD_USER_HOME"])
    FreeCAD.newDocument("Folded")
    if bottom() is None or not bottom().isVisible():
        FreeCADGui.runCommand("Std_DockOverlayAll")


def at_start():
    d = dock()
    if not check("the Transaction log is a member of the bottom overlay",
                 d is not None and slot() is not None, slot()):
        raise RuntimeError("no Transaction log in the bottom overlay")
    if not d.toggleViewAction().isChecked():
        d.toggleViewAction().trigger()
        settle()
    check("at the start no two shown docks' contents overlap", overlaps() == [], overlaps())


def fold_by_action():
    dock().toggleViewAction().trigger()


def after_fold_by_action():
    folded("its toggle action")


def unfold_by_action():
    dock().toggleViewAction().trigger()


def after_unfold_by_action():
    whole("its toggle action")


def fold_by_panels():
    """View > Panels, the entry clicked in the shown menu; the menu is closed
    after a deadline whatever happens"""
    panels = None
    for act in mw().menuBar().actions():
        if act.text().replace("&", "") == "View" and act.menu() is not None:
            for sub in act.menu().actions():
                if sub.menu() is not None and sub.text().replace("&", "") == "Panels":
                    panels = sub.menu()
    if not check("there is a View > Panels menu", panels is not None):
        return
    KEEP.append(panels)

    def pick():
        # FreeCAD makes the entries as the menu shows
        entries = [x for x in panels.actions() if x.text().replace("&", "").startswith(NAME)]
        if not check("the Panels menu lists the dock", bool(entries), len(entries)):
            panels.close()
            return
        if not panels.isVisible():
            # the Wayland path: a popup shown from a timer on a private
            # headless compositor does not come up, so the entry is
            # triggered as the click would trigger it
            note("INFO the Panels menu did not show (%s): its entry triggered as a click would"
                 % QtGui.QGuiApplication.platformName())
            entries[0].trigger()
            return
        at = panels.actionGeometry(entries[0]).center()
        QTest.mouseMove(panels, at)
        QTest.mouseClick(panels, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)

    QtCore.QTimer.singleShot(600, pick)
    QtCore.QTimer.singleShot(3000, lambda: shiboken6.isValid(panels) and panels.close())
    panels.popup(mw().mapToGlobal(QtCore.QPoint(200, 200)))


def after_fold_by_panels():
    folded("its Panels entry")


def unfold_by_splitter():
    sp, d = splitter(), dock()
    sizes = sp.sizes()
    i = sp.indexOf(d)
    give = max(200, max(sizes) // 2)
    j = sizes.index(max(sizes))
    sizes[j] -= give
    sizes[i] = give
    sp.setSizes(sizes)


def after_unfold_by_splitter():
    whole("the splitter")


def not_overlaid():
    FreeCADGui.runCommand("Std_DockOverlayAll")


def control():
    d = dock()
    if not d.toggleViewAction().isChecked():
        d.toggleViewAction().trigger()
        settle()
    d.toggleViewAction().trigger()


def after_control():
    d = dock()
    check("not overlaid, the toggle action closes the dock (the control)",
          bottom() is None or slot() is None,
          (d.toggleViewAction().isChecked(), d.isVisible(), slot()))
    check("and it is closed", not d.isVisible() and not d.toggleViewAction().isChecked(),
          (d.toggleViewAction().isChecked(), d.isVisible()))


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        STEPS[:] = []
    QtCore.QTimer.singleShot(1500, advance)


STEPS[:] = [start, at_start, fold_by_action, after_fold_by_action, unfold_by_action,
            after_unfold_by_action, fold_by_panels, after_fold_by_panels, unfold_by_splitter,
            after_unfold_by_splitter, not_overlaid, control, after_control]
QtCore.QTimer.singleShot(3000, advance)
