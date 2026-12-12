# SPDX-License-Identifier: LGPL-2.1-or-later
"""A TechDraw page zooms the way the 3D view's navigation style says, and
follows the zoom settings as they change.

Register 421, piece (a). The page has a navigation class per 3D navigation
style (QGVPage::setNavigationStyle). Four things did not follow:
  - Invert zoom, Zoom step and Zoom at cursor (View preferences) were read
    once, when the page's style was made: changed with a page open, they
    reached the 3D view at once and the page only after the navigation
    style itself changed or the page was opened again;
  - PageUp/PageDown zoomed the 3D view in every style and the page only in
    Touchpad;
  - the Touchpad style zoomed the page about its centre whatever Zoom at
    cursor said;
  - the OpenCascade style's Ctrl+LMB drag zoomed the page on vertical
    motion, the 3D view on horizontal motion.

Claims, under each of the eleven navigation styles, by key and wheel events
sent through the application (and, for the drag, mouse events through the
window, which is where the mouse buttons and keys held are recorded):
  - a raised Zoom step, set with the page open, makes the next wheel notch
    zoom further than the one before it;
  - Invert zoom toggled with the page open turns the next notch the other
    way;
  - PageUp zooms as one notch of the wheel turned forward does, and
    PageDown as one turned back;
  - with Zoom at cursor on, the point of the drawing under the wheel stays
    where it is; turned off with the page open, the point at the middle of
    the view stays instead.
Under OpenCascade: a Ctrl+LMB drag across the page zooms it and one down
the page does not, as in the 3D view, and the same way round as the 3D
view's for the same drag.

The zoom rows are relations (further, the other way, the same as), not
factors: the settings decide those.
"""
import math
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

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
STYLES = [
    "Gui::BlenderNavigationStyle",
    "Gui::CADNavigationStyle",
    "Gui::TouchpadNavigationStyle",
    "Gui::InventorNavigationStyle",
    "Gui::TinkerCADNavigationStyle",
    "Gui::GestureNavigationStyle",
    "Gui::MayaGestureNavigationStyle",
    "Gui::OpenCascadeNavigationStyle",
    "Gui::OpenSCADNavigationStyle",
    "Gui::RevitNavigationStyle",
    "Gui::SolidWorksNavigationStyle",
]
counts = {"pass": 0, "fail": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note("%s %s | %s" % ("PASS" if cond else "FAIL", name, detail))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if "QGVPage" in v.metaObject().className() and v.isVisible():
            return v
    return None


def scale(gv):
    return gv.transform().m11()


def log_ratio(a, b):
    return math.log(b / a)


def wheel(gv, at, dy):
    """One wheel notch at a point of the viewport, through the application"""
    vp = gv.viewport()
    g = QtCore.QPointF(vp.mapToGlobal(at))
    ev = QtGui.QWheelEvent(QtCore.QPointF(at), g, QtCore.QPoint(0, 0), QtCore.QPoint(0, dy),
                           Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QtWidgets.QApplication.sendEvent(vp, ev)
    settle(0.05)


def key(gv, k):
    QtWidgets.QApplication.sendEvent(gv, QtGui.QKeyEvent(QtCore.QEvent.KeyPress, k, Qt.NoModifier))
    QtWidgets.QApplication.sendEvent(gv, QtGui.QKeyEvent(QtCore.QEvent.KeyRelease, k,
                                                         Qt.NoModifier))
    settle(0.05)


def notch(gv, at, dy=120):
    """the zoom one notch makes, as a log of the scale ratio"""
    s0 = scale(gv)
    wheel(gv, at, dy)
    return log_ratio(s0, scale(gv))


def off_centre(gv):
    r = gv.viewport().rect()
    return QtCore.QPoint(r.width() // 2 + r.width() // 5, r.height() // 2 - r.height() // 6)


def centre(gv):
    r = gv.viewport().rect()
    return QtCore.QPoint(r.width() // 2, r.height() // 2)


def drift(gv, at, dy=120):
    """where the drawing points under `at` and under the middle of the view
    end up, in viewport pixels, after a notch at `at`"""
    c = centre(gv)
    sp_at = gv.mapToScene(at)
    sp_c = gv.mapToScene(c)
    wheel(gv, at, dy)
    a = gv.mapFromScene(sp_at) - at
    b = gv.mapFromScene(sp_c) - c
    return math.hypot(a.x(), a.y()), math.hypot(b.x(), b.y())


def reset_zoom(gv):
    # from a zoom where the drawing is larger than the view, so a zoom about
    # any point has room to scroll
    gv.resetTransform()
    gv.scale(2.0, 2.0)
    gv.centerOn(gv.sceneRect().center())
    settle(0.1)


def run_style(style, gv):
    VIEW.SetString("NavigationStyle", style)
    VIEW.SetFloat("ZoomStep", 0.2)
    VIEW.SetBool("InvertZoom", True)
    VIEW.SetBool("ZoomAtCursor", False)
    settle(0.3)
    gv = page_view() or gv
    short = style.replace("Gui::", "").replace("NavigationStyle", "")
    c = centre(gv)

    # Zoom step, changed with the page open
    reset_zoom(gv)
    small = notch(gv, c)
    VIEW.SetFloat("ZoomStep", 0.5)
    settle(0.1)
    big = notch(gv, c)
    check("%s: a raised Zoom step takes effect on the next notch" % short,
          small != 0 and abs(big) > abs(small) * 1.2,
          "log zoom per notch %.4f at step 0.2, then %.4f at step 0.5" % (small, big))
    VIEW.SetFloat("ZoomStep", 0.2)
    settle(0.1)

    # Invert zoom, toggled with the page open
    reset_zoom(gv)
    before = notch(gv, c)
    VIEW.SetBool("InvertZoom", False)
    settle(0.1)
    after = notch(gv, c)
    check("%s: Invert zoom toggled turns the next notch the other way" % short,
          before != 0 and after != 0 and (before > 0) != (after > 0),
          "log zoom of a forward notch %.4f inverted, then %.4f not" % (before, after))
    VIEW.SetBool("InvertZoom", True)
    settle(0.1)

    # PageUp/PageDown as a notch forward/back
    reset_zoom(gv)
    fwd = notch(gv, c, 120)
    back = notch(gv, c, -120)
    reset_zoom(gv)
    s0 = scale(gv)
    key(gv, Qt.Key_PageUp)
    up = log_ratio(s0, scale(gv))
    s0 = scale(gv)
    key(gv, Qt.Key_PageDown)
    down = log_ratio(s0, scale(gv))
    check("%s: PageUp zooms as a notch forward, PageDown as a notch back" % short,
          up != 0 and abs(up - fwd) < 1e-6 and abs(down - back) < 1e-6,
          "log zoom: PageUp %.4f PageDown %.4f; wheel forward %.4f back %.4f"
          % (up, down, fwd, back))

    # Zoom at cursor, on and then off with the page open
    VIEW.SetBool("ZoomAtCursor", True)
    settle(0.1)
    reset_zoom(gv)
    at = off_centre(gv)
    a_on, c_on = drift(gv, at)
    VIEW.SetBool("ZoomAtCursor", False)
    settle(0.1)
    reset_zoom(gv)
    a_off, c_off = drift(gv, at)
    check("%s: Zoom at cursor on keeps the point under the wheel, off the middle" % short,
          a_on <= 2.0 and c_off <= 2.0 and c_on > 4.0 and a_off > 4.0,
          "on: under the wheel moved %.1f px, middle %.1f px; off: under the wheel %.1f px, "
          "middle %.1f px" % (a_on, c_on, a_off, c_off))
    reset_zoom(gv)


def window_point(w, p):
    return mw().mapFromGlobal(w.mapToGlobal(p))


def ctrl_drag(w, start, delta, steps=8):
    """Ctrl+LMB held, moved by delta in steps, through the main window"""
    win = mw().windowHandle()
    p0 = window_point(w, start)
    QtTest.QTest.mouseMove(win, p0)
    settle(0.05)
    QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.ControlModifier, p0)
    settle(0.05)
    for i in range(1, steps + 1):
        p = p0 + QtCore.QPoint(delta.x() * i // steps, delta.y() * i // steps)
        QtTest.QTest.mouseEvent(QtTest.QTest.MouseMove, win, Qt.NoButton, Qt.ControlModifier, p)
        settle(0.03)
    pend = p0 + delta
    QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.ControlModifier, pend)
    settle(0.1)
    FreeCADGui.Selection.clearSelection()
    settle(0.05)


def under_is(w, p):
    under = QtWidgets.QApplication.widgetAt(w.mapToGlobal(p))
    return under is not None and (under is w or w.isAncestorOf(under))


def occ_rows(doc, page):
    VIEW.SetString("NavigationStyle", "Gui::OpenCascadeNavigationStyle")
    VIEW.SetBool("InvertZoom", True)
    VIEW.SetFloat("ZoomStep", 0.2)
    settle(0.3)
    gv = page_view()
    vp = gv.viewport()
    start = QtCore.QPoint(vp.width() // 4, vp.height() // 4)
    if not under_is(vp, start):
        note("ABORT the page's viewport is not under its own point; nothing to drag on")
        return
    reset_zoom(gv)
    s0 = scale(gv)
    ctrl_drag(vp, start, QtCore.QPoint(160, 0))
    across = log_ratio(s0, scale(gv))
    reset_zoom(gv)
    s0 = scale(gv)
    ctrl_drag(vp, start, QtCore.QPoint(0, 160))
    down = log_ratio(s0, scale(gv))
    reset_zoom(gv)

    # the 3D view, the same drags
    mdi = mw().findChild(QtWidgets.QMdiArea)
    view3d = FreeCADGui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")[0]
    for s in mdi.subWindowList():
        if s.widget().metaObject().className() == "Gui::View3DInventor":
            mdi.setActiveSubWindow(s)
    settle(0.5)
    view3d.setCameraType("Orthographic")
    view3d.viewIsometric()
    view3d.fitAll()
    settle(0.5)
    g3 = view3d.graphicsView().viewport()
    s3 = QtCore.QPoint(g3.width() // 4, g3.height() // 4)
    cam = view3d.getCameraNode()
    h0 = cam.height.getValue()
    ctrl_drag(g3, s3, QtCore.QPoint(160, 0))
    across3 = math.log(h0 / cam.height.getValue())
    view3d.fitAll()
    settle(0.3)
    h0 = cam.height.getValue()
    ctrl_drag(g3, s3, QtCore.QPoint(0, 160))
    down3 = math.log(h0 / cam.height.getValue())
    check("OpenCascade: the 3D view's Ctrl+LMB drag zooms across and not down (reference)",
          abs(across3) > 0.01 and abs(down3) < 1e-6,
          "log zoom: across %.4f, down %.4f" % (across3, down3))
    check("OpenCascade: the page's Ctrl+LMB drag zooms across and not down, as in 3D",
          abs(across) > 0.01 and abs(down) < 1e-6,
          "log zoom: across %.4f, down %.4f" % (across, down))
    check("OpenCascade: a drag across zooms the page the same way round as the 3D view",
          across != 0 and across3 != 0 and (across > 0) == (across3 > 0),
          "log zoom across: page %.4f, 3D %.4f" % (across, across3))
    page.ViewObject.doubleClicked()
    settle(0.5)


def run():
    try:
        VIEW.SetBool("UseViewArea", False)
        doc = FreeCAD.newDocument("Nav421")
        box = doc.addObject("Part::Box", "Box")
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tpl = doc.addObject("TechDraw::DrawSVGTemplate", "PageTpl")
        tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                    "A4_LandscapeTD.svg")
        page.Template = tpl
        v = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(v)
        v.Source = [box]
        doc.recompute()
        page.ViewObject.doubleClicked()
        settle(3.0)
        gv = page_view()
        if gv is None:
            note("ABORT no page view shown")
        else:
            for s in STYLES:
                run_style(s, gv)
            occ_rows(doc, page)
            note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
