"""A dock's row of controls never leaves a control out of reach (363).

The transaction panel's branch row and the Animation timeline's row are
ControlRows. Narrower than its controls, the row used to scroll sideways,
and as an overlay the scroll bar is the overlay's thin bar, hidden at rest:
at a bottom overlay of 1150x261 on Linux the branch row lost "Hide records"
and "Logins" with nothing to say they were there (dell, taking the 334
pictures). Now the controls that do not fit go under a ">>" button at the
row's end, which opens them in a popup -- the controls themselves, put back
when it closes.

Claims, per control of the row (a button, a box, a combo, a spin box): it
is reachable -- whole in the row, or in the popup of a visible overflow
button, as enabled as in the row:
  - the transaction panel alone in a bottom overlay of 950x261, and docked
    at the bottom 950 wide: every control of its branch row;
  - the overflow button: in the tab order, opened by the keyboard, closed by
    Escape with the focus back on it;
  - the popup in step with the panel: a box checked, a control disabled and
    a combo's item chosen while it was closed show so in it; a control
    clicked there acts;
  - closed, the controls are back in the row, in their order;
  - wide, the row as it was: no overflow button, every control whole, the
    row's height that of its controls;
  - the Animation timeline's row, docked 520 wide: every control reachable;
    1700 wide: no overflow button, every control whole.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Qt = QtCore.Qt
KINDS = (QtWidgets.QAbstractButton, QtWidgets.QComboBox, QtWidgets.QAbstractSpinBox,
         QtWidgets.QLineEdit)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    # The timer is the loop's child and goes with it. QTimer.singleShot with
    # a Python callable makes a timer of its own that deletes itself later,
    # in the NEXT pump's loop, and PySide crashed there now and then
    # (shiboken's releaseWrapper, about 1 run in 10).
    loop = QtCore.QEventLoop()
    timer = QtCore.QTimer(loop)
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(int(seconds * 1000))
    loop.exec()


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def label(w):
    t = w.text() if hasattr(w, "text") and callable(w.text) else ""
    return t or w.toolTip()[:30] or cls(w)


def fraction(w, top):
    """the part of `w` inside every widget up to `top`"""
    if not w.isVisible():
        return 0.0
    r = QtCore.QRect(QtCore.QPoint(0, 0), w.size())
    cur = w
    while cur is not top:
        parent = cur.parentWidget()
        if parent is None:
            break
        r = QtCore.QRect(cur.mapTo(parent, r.topLeft()), r.size()).intersected(parent.rect())
        if r.isEmpty():
            return 0.0
        cur = parent
    area = w.width() * w.height()
    return (r.width() * r.height()) / float(area) if area else 0.0


def row_of(control):
    """the row's inner widget, and the ControlRow it stands in"""
    inner = control.parentWidget()
    row = inner.parentWidget()
    # before 363 the row was a scroll area, the inner widget in its viewport
    if row is not None and isinstance(row.parentWidget(), QtWidgets.QScrollArea):
        row = row.parentWidget()
    return inner, row


def controls(inner):
    """the row's controls in their order: those shown, and those the row hid
    for want of room (marked so by it); not those their owner hid"""
    out = []
    lay = inner.layout()
    for i in range(lay.count()):
        w = lay.itemAt(i).widget()
        if w is not None and isinstance(w, KINDS) \
                and (not w.isHidden() or w.property("controlRowOverflow")):
            out.append(w)
    return out


def more_button(row):
    for b in row.findChildren(QtWidgets.QToolButton, "ControlRowMore"):
        return b
    return None


def popup():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.objectName() == "ControlRowPopup" and w.isVisible():
            return w
    return None


def close_popup():
    p = popup()
    if p is not None:
        QTest.keyClick(p, Qt.Key_Escape)
        pump(0.2)


def key(ctls, w):
    """a control by its place in the row and what it says: two spin boxes
    can say the same"""
    return "%d %s" % (ctls.index(w), label(w))


def reachable(ctls, row, top):
    """{label: how}: "row", "popup", or why not"""
    enabled = {id(w): w.isEnabled() for w in ctls}
    out = {}
    outside = []
    for w in ctls:
        if fraction(w, top) >= 0.99:
            out[key(ctls, w)] = "row"
        else:
            outside.append(w)
    if outside:
        more = more_button(row)
        if more is None or fraction(more, top) < 0.99:
            for w in outside:
                out[key(ctls, w)] = "out of reach (%.2f shown, no overflow button)" % fraction(
                    w, top)
            return out
        more.click()
        pump(0.4)
        p = popup()
        for w in outside:
            ok = p is not None and w.window() is p and fraction(w, p) >= 0.99 \
                and w.isEnabled() == enabled[id(w)]
            out[key(ctls, w)] = "popup" if ok else "not in the popup"
        close_popup()
    return out


def panel():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and cls(w) == "Gui::DockWnd::TransactionLogView":
            return d, w
    return None, None


def overlay_tab(w):
    while w is not None:
        if cls(w) == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return None


def alone(dock):
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d is not dock and d.isVisible():
            d.hide()


def width_to(widget, want, top=None):
    """the main window resized until `widget` is `want` wide"""
    for _ in range(8):
        dw = want - widget.width()
        if abs(dw) <= 2:
            return True
        mw().resize(mw().width() + dw, mw().height())
        pump(0.5)
    return abs(want - widget.width()) <= 2


def branch_row(log):
    box = next((b for b in log.findChildren(QtWidgets.QCheckBox)
                if b.text() == "Hide records (grey rows)"), None)
    return row_of(box) if box is not None else (None, None)


def claim_all(tag, ctls, row, top):
    how = reachable(ctls, row, top)
    lost = {k: v for k, v in how.items() if v not in ("row", "popup")}
    note("INFO %s: %d in the row, %d in the popup" % (
        tag, sum(v == "row" for v in how.values()), sum(v == "popup" for v in how.values())))
    check("%s: every control of the row reachable" % tag, not lost and len(how) == len(ctls),
          lost)


def transaction_panel():
    doc = FreeCAD.newDocument("RowOverflow")
    doc.UndoMode = 1
    for i in range(6):
        doc.openTransaction("Step %d" % i)
        box = doc.addObject("Part::Box", "Box%d" % i)
        box.Length = 10 + i
        doc.recompute()
        doc.commitTransaction()
    dock, log = panel()
    if not check("the transaction panel is there", log is not None):
        return
    alone(dock)
    mw().addDockWidget(Qt.BottomDockWidgetArea, dock)
    dock.setFloating(False)
    dock.show()
    pump(0.5)
    inner, row = branch_row(log)
    if not check("its branch row is there", row is not None):
        return
    order = controls(inner)

    # wide: as it was
    width_to(log, 1600)
    ctls = controls(inner)
    check("wide: no overflow button shown",
          more_button(row) is None or not more_button(row).isVisible())
    check("wide: every control whole in the row",
          all(fraction(w, mw()) >= 0.99 for w in ctls),
          [label(w) for w in ctls if fraction(w, mw()) < 0.99])
    check("wide: the row as high as its controls", row.height() == inner.sizeHint().height(),
          (row.height(), inner.sizeHint().height()))

    # docked, 950 wide
    width_to(log, 950)
    claim_all("docked 950", controls(inner), row, mw())

    more = more_button(row)
    if more is not None and more.isVisible():
        # keyboard: in the tab order, opened by it, Escape gives the focus back
        check("the overflow button takes the focus by Tab",
              bool(more.focusPolicy() & Qt.TabFocus), int(more.focusPolicy()))
        more.setFocus(Qt.TabFocusReason)
        pump(0.1)
        QTest.keyClick(more, Qt.Key_Space)
        pump(0.4)
        p = popup()
        check("Space on it opens the popup", p is not None)
        check("... with the focus in the popup", p is not None
              and QtWidgets.QApplication.focusWidget() is not None
              and QtWidgets.QApplication.focusWidget().window() is p)
        close_popup()
        fw = QtWidgets.QApplication.focusWidget()
        check("Escape closes it, the focus back on the button",
              popup() is None and fw is more,
              (popup() is None, cls(fw) if fw else None, fw.objectName() if fw else None))

        # in step: changed while closed, shown so in the popup; acted on there
        hide = next(w for w in order if label(w) == "Hide records (grey rows)")
        logins = next(w for w in order if label(w) == "Logins")
        was = (hide.isChecked(), logins.isEnabled())
        hide.setChecked(not was[0])
        logins.setEnabled(False)
        more.click()
        pump(0.4)
        p = popup()
        check("in step: a box checked while it was closed shows checked in the popup",
              p is not None and hide.window() is p and hide.isChecked() == (not was[0]))
        check("in step: a control disabled shows disabled in the popup",
              p is not None and logins.window() is p and not logins.isEnabled())
        if p is not None and hide.window() is p:
            QTest.mouseClick(hide, Qt.LeftButton, Qt.NoModifier,
                             QtCore.QPoint(8, hide.height() // 2))
            pump(0.2)
            check("a box clicked in the popup acts", hide.isChecked() == was[0])
        close_popup()
        logins.setEnabled(was[1])
        hide.setChecked(was[0])
        pump(0.3)
        check("closed: the controls back in the row, in their order",
              controls(inner) == order and all(w.parentWidget() is inner for w in order),
              [label(w) for w in controls(inner)])
    else:
        check("docked 950: an overflow button", False, "none")

    # a bottom overlay of 950x261, the panel alone in it
    log.setFocus()
    pump(0.2)
    FreeCADGui.runCommand("Std_DockOverlayToggle")
    pump(0.8)
    tab = overlay_tab(log)
    if check("an overlay after the toggle", tab is not None):
        grp = FreeCAD.ParamGet("User parameter:BaseApp/MainWindow/DockWindows/"
                               + tab.objectName())
        grp.SetInt("Height", 261)
        pump(0.6)
        width_to(tab, 950)
        note("INFO overlay %dx%d" % (tab.width(), tab.height()))
        claim_all("overlay 950x261", controls(inner), row, tab)
        FreeCADGui.runCommand("Std_DockOverlayToggle")
        pump(0.6)
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)


def timeline():
    doc = FreeCAD.newDocument("RowOverflowAnim")
    doc.addObject("Part::Cylinder", "Post")
    doc.recompute()
    FreeCADGui.runCommand("Std_AnimationNew")
    pump(0.6)
    dock = next((d for d in mw().findChildren(QtWidgets.QDockWidget)
                 if d.objectName() == "Animation"), None)
    if not check("the timeline is there", dock is not None and dock.isVisible()):
        return
    alone(dock)
    mw().addDockWidget(Qt.BottomDockWidgetArea, dock)
    dock.setFloating(False)
    dock.show()
    pump(0.5)
    loop = next((c for c in dock.findChildren(QtWidgets.QComboBox)
                 if c.count() == 3 and c.itemText(2) == "Ping-pong"), None)
    if not check("its row is there", loop is not None):
        return
    inner, row = row_of(loop)
    width_to(dock.widget(), 1700)
    ctls = controls(inner)
    check("timeline wide: no overflow button shown",
          more_button(row) is None or not more_button(row).isVisible())
    check("timeline wide: every control whole in the row",
          all(fraction(w, mw()) >= 0.99 for w in ctls),
          [label(w) for w in ctls if fraction(w, mw()) < 0.99])
    width_to(dock.widget(), 520)
    claim_all("timeline docked 520", controls(inner), row, mw())
    more = more_button(row)
    if more is not None and more.isVisible():
        loop.setCurrentIndex(2)
        more.click()
        pump(0.4)
        p = popup()
        check("in step: a combo's item chosen while closed is the one shown in the popup",
              p is not None and loop.window() is p and loop.currentText() == "Ping-pong",
              loop.currentText())
        close_popup()
        loop.setCurrentIndex(0)
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)


def run():
    try:
        mw().showNormal()
        mw().resize(1700, 900)
        pump(0.5)
        transaction_panel()
        timeline()
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(0, mw().close)


QtCore.QTimer.singleShot(2000, run)
