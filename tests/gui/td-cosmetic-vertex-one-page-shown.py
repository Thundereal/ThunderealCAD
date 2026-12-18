# SPDX-License-Identifier: LGPL-2.1-or-later
"""Add Cosmetic Vertex with no page in front and one page shown.

Register 463, the user: "when adding cosmetic point when initiate locally
and if there is only one page view shown but not active, activate that view
without asking to select page."

Shown is a page in a cell of the split view (docs/SplitViews.md), on the
screen beside the 3D view; a page in a tab behind is not shown. A document
with a box and three pages, each with a view of the box. Claims, by the
command run as a toolbar button runs it, the 3D view the active one:
  - PageA in a cell beside the 3D view, PageB in a tab behind: nothing
    asked (no page chooser, no message box), PageA's view made the active
    one, the point mode on there;
  - PageA's view already the active one: the mode on, nothing asked;
  - PageA and PageC both in cells: the command waits for a page (648's
    wait, which replaced the page chooser): its hint in the status bar, no
    chooser and no box; Esc ends the wait, no mode, the 3D view still the
    active one;
  - a second 3D view's tab in front, every page behind: the wait, the same.
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
OPEN_VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
PAGE = "TechDrawGui::MDIViewPage"
counts = {"pass": 0, "fail": 0}
STATE = {"boxes": [], "choosers": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def watch():
    """a modal box or the page chooser shown is counted and let go of, so
    the run goes on (every 300 ms)"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if not w.isVisible():
            continue
        if isinstance(w, QtWidgets.QMessageBox):
            STATE["boxes"].append(w.text())
            w.reject()
        elif "DlgPageChooser" in cls(w):
            STATE["choosers"] += 1
            w.reject()


def asked():
    """the boxes and choosers shown since the last call"""
    watch()
    said = (STATE["boxes"], STATE["choosers"])
    STATE["boxes"], STATE["choosers"] = [], 0
    return said


def hint_text():
    for w in QtWidgets.QApplication.allWidgets():
        if w.objectName() in ("hintLabel", "SB_HintLabel"):
            return re.sub(r"<[^>]*>", " ", w.text())
    return ""


def mode_on():
    return "add a point" in hint_text()


def gdoc():
    return FreeCADGui.getDocument("OnePageShown")


def page_view(page):
    """the page's view, as the main window or the document knows it"""
    views = list(mw().getWindows()) + list(gdoc().mdiViewsOfType(PAGE))
    for v in views:
        if hasattr(v, "getPage") and v.getPage().Name == page.Name:
            return v
    note("NOTE no view object found for %s among %d" % (page.Name, len(views)))
    return None


def page_widget(page):
    for w in mw().findChildren(QtWidgets.QMainWindow):
        if cls(w) == PAGE and w.windowTitle().startswith(page.Label):
            return w
    return None


def in_cell(w):
    while w is not None and cls(w) != "Gui::ViewAreaCell":
        w = w.parentWidget()
    return w is not None


def shown(page):
    """on the screen: in the tab in front (a tab behind keeps its widgets
    visible to Qt)"""
    w = page_widget(page)
    if w is None or not w.isVisible():
        return False
    front = mw().findChild(QtWidgets.QMdiArea).currentSubWindow()
    return front is not None and front.isAncestorOf(w)


def view3d():
    views = gdoc().mdiViewsOfType("Gui::View3DInventor")
    return views[0] if views else None


def active_page_is(page):
    active = mw().getActiveWindow()
    return hasattr(active, "getPage") and active.getPage().Name == page.Name


def active_is(view):
    active = mw().getActiveWindow()
    return view is not None and active is not None and (active is view or active == view)


def active_name():
    active = mw().getActiveWindow()
    if active is None:
        return None
    return active.getPage().Label if hasattr(active, "getPage") else type(active).__name__


def to_front(view):
    # a page's view is given to the main window as its base view type
    mw().setActiveWindow(view.cast_to_base() if hasattr(view, "cast_to_base") else view)
    settle(0.6)


def run_cmd(name):
    FreeCADGui.runCommand(name, 0)
    settle(1.0)


def end_mode():
    if mode_on():
        run_cmd("TechDraw_CosmeticVertex")


def make():
    doc = FreeCAD.newDocument("OnePageShown")
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    tpl_path = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                            "A4_LandscapeTD.svg")
    pages = []
    for name in ("PageA", "PageB", "PageC"):
        page = doc.addObject("TechDraw::DrawPage", name)
        tpl = doc.addObject("TechDraw::DrawSVGTemplate", name + "Template")
        tpl.Template = tpl_path
        page.Template = tpl
        view = doc.addObject("TechDraw::DrawViewPart", name + "View")
        page.addView(view)
        view.Source = [box]
        view.ScaleType = "Custom"
        view.Scale = 2.0
        view.X, view.Y = 140, 140
        pages.append(page)
    doc.recompute()
    settle(3.0)
    return doc, pages


def open_page(page, target):
    """the page opened where the placement setting puts it, from the 3D view"""
    to_front(view3d())
    OPEN_VIEW.SetString("DocViewTarget", target)
    page.ViewObject.doubleClicked()
    settle(2.0)


def status_text():
    """what the status bar's labels show: MainWindow::showMessage writes its
    action label, not QStatusBar's own message"""
    return " | ".join(w.text() for w in mw().statusBar().findChildren(QtWidgets.QLabel)
                      if w.text())


def waits(name, view):
    """the command run with \a view active waits for a page (648): its hint
    in the status bar, nothing asked; Esc ends it, no mode, \a view still
    the active one"""
    asked()
    run_cmd("TechDraw_CosmeticVertex")
    settle(0.8)
    boxes, choosers = asked()
    bar = status_text()
    check(name + ": the command waits for a page, its hint in the status bar, nothing asked",
          "click a drawing page" in bar and not boxes and choosers == 0, (bar, boxes, choosers))
    key = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(mw(), key)
    settle(0.5)
    check("... Esc ends the wait: no mode, that view still the active one, the hint gone",
          not mode_on() and active_is(view)
          and "click a drawing page" not in status_text(),
          (active_name(), mode_on(), status_text()))
    end_mode()


def chooser_row(name):
    to_front(view3d())
    waits(name, view3d())


def run():
    watchdog = QtCore.QTimer()
    watchdog.timeout.connect(watch)
    watchdog.start(300)
    STATE["watchdog"] = watchdog
    try:
        VIEW.SetBool("UseViewArea", True)
        VIEW.SetBool("ShowNaviCube", False)
        OPEN_VIEW.SetInt("MinimumCellSize", 0)
        OPEN_VIEW.SetString("SplitDirection", "Right")
        doc, (a, b, c) = make()
        open_page(a, "Split")
        open_page(b, "Tab")
        to_front(view3d())
        check("set up: PageA in a cell beside the 3D view, shown; PageB in a tab behind",
              in_cell(page_widget(a)) and shown(a) and page_widget(b) is not None
              and not in_cell(page_widget(b)) and not shown(b) and active_is(view3d()),
              (in_cell(page_widget(a)), shown(a), page_widget(b) is not None,
               shown(b), active_name()))
        FreeCADGui.Selection.clearSelection()

        # one page shown, another behind, the 3D view the active one
        asked()
        run_cmd("TechDraw_CosmeticVertex")
        boxes, choosers = asked()
        check("PageA shown, PageB behind, the 3D view active: nothing asked",
              not boxes and choosers == 0, (boxes, choosers))
        check("... PageA's view made the active one, the point mode on there",
              active_page_is(a) and mode_on(), (active_name(), mode_on()))
        a_view = mw().getActiveWindow() if active_page_is(a) else page_view(a)
        end_mode()

        # the page's view already the active one: as ever
        to_front(a_view or view3d())
        asked()
        run_cmd("TechDraw_CosmeticVertex")
        boxes, choosers = asked()
        check("PageA's view the active one: the mode on there, nothing asked",
              mode_on() and active_page_is(a) and not boxes and choosers == 0,
              (active_name(), mode_on(), boxes, choosers))
        end_mode()

        # two pages shown: the command waits for one (648)
        open_page(c, "NewSplit")
        to_front(view3d())
        check("set up: PageA and PageC both in cells, shown; PageB behind",
              in_cell(page_widget(c)) and shown(a) and shown(c) and not shown(b),
              (in_cell(page_widget(c)), shown(a), shown(c), shown(b)))
        chooser_row("PageA and PageC shown, the 3D view active")

        # none shown: a second 3D view in a tab of its own in front
        OPEN_VIEW.SetString("DocViewTarget", "Tab")
        FreeCADGui.runCommand("Std_ViewCreate", 0)
        settle(1.5)
        views = gdoc().mdiViewsOfType("Gui::View3DInventor")
        second = views[-1] if len(views) > 1 else None
        if second is not None:
            to_front(second)
        check("set up: a second 3D view in front, no page shown",
              second is not None and active_is(second)
              and not (shown(a) or shown(b) or shown(c)),
              (len(views), active_name(), shown(a), shown(b), shown(c)))
        waits("no page shown, a 3D view active", second)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
