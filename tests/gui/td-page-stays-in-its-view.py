# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing page stays where it is in its view when the view's size changes.

With the pointer resting over a page's view, and never moved in it, any change of the
view's size moved the page: Qt kept the point under the mouse in its place, and took the
scene's origin for that point. A page opened from another workbench was fitted, TechDraw's
toolbars came, and the sheet was gone from the view but for a corner. Here the pointer is
over the view by the widget's own mark (Qt.WA_UnderMouse), which is what Qt asks: the
desktop's own one stays where it is.

It was found on macOS (register 1561), where a test leaves the user's pointer where it is.
Elsewhere scripts/gui-test-profile.py parks the pointer on the menu bar before each test, and
no pointer over the page's view hid the fault: it is no matter of the platform.

Claims, with the zoom at the cursor (the default), and without it:
  - a page opened from Part Design is in the middle of its view, before TechDraw's toolbars
    have come and after; so it is with a pointer that has moved over the page before;
  - so it is after the main window was made lower, and higher again, and after the workbench
    was changed by hand;
  - a page zoomed into and moved keeps its middle as a dock comes over it and goes;
  - the wheel zooms at the pointer, or at the view's middle without the setting; after a
    zoom by the keys' own way, too, another size does not move the page;
  - the setting changed while the page is open changes the zoom's anchor alone.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
MW = FreeCADGui.getMainWindow()
ANCHOR = QtWidgets.QGraphicsView


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def page_view():
    return next(v for v in MW.findChildren(QtWidgets.QGraphicsView)
                if v.metaObject().className() == "TechDrawGui::QGVPage")


def off(view):
    """How far the sheet's middle is from the view's, in pixels"""
    sheet = view.mapFromScene(view.scene().itemsBoundingRect().center())
    middle = view.viewport().rect().center()
    return sheet.x() - middle.x(), sheet.y() - middle.y()


def in_the_middle(name, view):
    at = off(view)
    check(name, max(abs(at[0]), abs(at[1])) <= 4, "%d, %d pixels off" % at)


def middle(view):
    """The point of the page in the view's middle"""
    return view.mapToScene(view.viewport().rect().center())


def keeps_its_middle(name, view, act):
    before, scale, size = middle(view), view.transform().m11(), view.viewport().size()
    view.setAttribute(QtCore.Qt.WA_UnderMouse, True)
    act()
    settle()
    if not check("setup: " + name + ": the view has another size", view.viewport().size() != size,
                 (size.toTuple(), view.viewport().size().toTuple())):
        return
    now = middle(view)
    moved = (now.x() - before.x()) * scale, (now.y() - before.y()) * scale
    check(name, max(abs(moved[0]), abs(moved[1])) <= 4, "%.1f, %.1f pixels" % moved)


def pointer_over(view, at):
    """The pointer moves to a point of the view, as the page's own handler hears it"""
    port = view.viewport()
    for each in (at + QtCore.QPoint(5, 5), at):
        QtWidgets.QApplication.sendEvent(port, QtGui.QMouseEvent(
            QtCore.QEvent.MouseMove, QtCore.QPointF(each), QtCore.QPointF(port.mapToGlobal(each)),
            QtCore.Qt.NoButton, QtCore.Qt.NoButton, QtCore.Qt.NoModifier))


def wheel(view, at):
    port = view.viewport()
    QtWidgets.QApplication.sendEvent(port, QtGui.QWheelEvent(
        QtCore.QPointF(at), QtCore.QPointF(port.mapToGlobal(at)), QtCore.QPoint(),
        QtCore.QPoint(0, 120), QtCore.Qt.NoButton, QtCore.Qt.NoModifier,
        QtCore.Qt.NoScrollPhase, False))
    settle(0.3)


def zoomed(how, view, at_cursor):
    at = view.viewport().rect().center() + QtCore.QPoint(60, 40)
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(0.3)
    keeps = at if at_cursor else view.viewport().rect().center()
    under, scale = view.mapToScene(keeps), view.transform().m11()
    wheel(view, at)
    now = view.mapFromScene(under)
    check("%s: the wheel zooms at %s" % (how, "the pointer" if at_cursor else "the middle"),
          view.transform().m11() != scale
          and max(abs(now.x() - keeps.x()), abs(now.y() - keeps.y())) <= 2,
          (round(scale, 3), round(view.transform().m11(), 3), now.toTuple(), keeps.toTuple()))
    # Into it, and moved
    view.scale(3 * scale / view.transform().m11(), 3 * scale / view.transform().m11())
    view.centerOn(700, -600)
    pointer_over(view, at)
    settle(0.3)
    dock = QtWidgets.QDockWidget("Over it", MW)
    dock.setWidget(QtWidgets.QTextEdit())
    dock.setMinimumHeight(110)
    keeps_its_middle(how + ": zoomed into and moved, a dock comes over it", view,
                     lambda: MW.addDockWidget(QtCore.Qt.TopDockWidgetArea, dock))
    keeps_its_middle(how + ": ... and goes", view, lambda: MW.removeDockWidget(dock))
    dock.deleteLater()
    view.setFocus()
    before = view.transform().m11()
    QtTest.QTest.keyClick(view, QtCore.Qt.Key_Plus, QtCore.Qt.ControlModifier)
    settle(0.3)
    note("INFO %s: a zoom by the keys: %.3f to %.3f" % (how, before, view.transform().m11()))
    keeps_its_middle(how + ": after a zoom by the keys, the window lower", view,
                     lambda: MW.resize(MW.width(), MW.height() - 60))
    MW.resize(MW.width(), MW.height() + 60)
    settle()


def page(name, at_cursor, moved_over=False):
    VIEW.SetBool("ZoomAtCursor", at_cursor)
    how = "zoom at the cursor" if at_cursor else "zoom at the middle"
    FreeCADGui.activateWorkbench("PartDesignWorkbench")
    settle()
    doc = FreeCAD.newDocument(name)
    sheet = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    sheet.Template = template
    doc.recompute()
    FreeCADGui.getDocument(name).getObject("Page").show()
    view = page_view()
    in_the_middle(how + ": a page just opened is in the middle", view)
    sizes = []

    class Sizes(QtCore.QObject):
        def eventFilter(self, _watched, event):
            if event.type() == QtCore.QEvent.Resize:
                sizes.append(event.size().toTuple())
            return False

    spy = Sizes()
    view.viewport().installEventFilter(spy)
    if moved_over:
        how += ", the pointer has moved over it"
        pointer_over(view, QtCore.QPoint(40, 30))
    view.setAttribute(QtCore.Qt.WA_UnderMouse, True)
    settle(1.5)
    check(how + ": TechDraw's workbench has come",
          FreeCADGui.activeWorkbench().name() == "TechDrawWorkbench")
    note("INFO the view's sizes meanwhile: %s" % sizes)
    in_the_middle(how + ": ... and the page is where it was", view)
    if moved_over:
        FreeCAD.closeDocument(name)
        settle()
        return
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(0.3)
    for step, what in ((-60, "lower"), (60, "higher again")):
        del sizes[:]
        view.setAttribute(QtCore.Qt.WA_UnderMouse, True)
        MW.resize(MW.width(), MW.height() + step)
        settle()
        if check("setup: %s: the view has another size" % what, bool(sizes), sizes):
            in_the_middle("%s: the window %s, the page in the middle" % (how, what), view)
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(0.3)
    for bench in ("PartDesignWorkbench", "TechDrawWorkbench"):
        view.setAttribute(QtCore.Qt.WA_UnderMouse, True)
        FreeCADGui.activateWorkbench(bench)
        settle()
        in_the_middle("%s: %s by hand, the page in the middle" % (how, bench), view)
    zoomed(how, view, at_cursor)
    for value in (not at_cursor, at_cursor):
        VIEW.SetBool("ZoomAtCursor", value)
        settle(0.2)
        wanted = ANCHOR.AnchorUnderMouse if value else ANCHOR.AnchorViewCenter
        check("%s: the setting made %s: the zoom's anchor alone goes with it" % (how, value),
              view.transformationAnchor() == wanted
              and view.resizeAnchor() == ANCHOR.AnchorViewCenter,
              (view.transformationAnchor(), view.resizeAnchor()))
    FreeCAD.closeDocument(name)
    settle()


def main():
    try:
        MW.showNormal()
        settle()
        MW.resize(1100, 640)
        settle()
        page("AtCursor", True)
        page("MovedOver", True, True)
        page("AtMiddle", False)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, MW.close)


QtCore.QTimer.singleShot(1500, main)
