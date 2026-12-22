"""A drag with mouse buttons held navigates the page while a page tool runs; it does not
end the tool, place, or clear its picks (register 603).

The user, on stage 18: "a mouse button(s) held drag shall not exit the tool, e.g.
left+right button drag for panning". While a tool ran, QGVPage gave every press and
release but the middle button's to the tool, none to the navigation: left+right or right
drags never panned, and their releases counted as clicks -- a right release cleared the
picks, a second ended the tool, a left release placed.

The ruling, for every page tool: presses go to the navigation too; a press while another
button is held, or a move past the drag distance with a button held, makes the gesture
navigation, and until every button is up its releases are the navigation's. A plain click
is the tool's: the left one picks or places, the right one opens the tool's menu (924).

A plate seen from above at 2:1, Insert Dimension running with its slanted edge picked
(a preview following the mouse). Driven through the main window, as the window system
sends a hand's presses (QTest), so the navigation sees the buttons held. Claims:
  - Revit navigation: a left+right drag pans the page, and the tool stays with its pick
    -- the preview there, nothing placed, no menu;
  - Gesture navigation: a right drag pans, the tool stays with its pick, no menu;
  - a right click opens the tool's menu, the pick kept: its Clear Picks clears it, the tool
    on; its Exit ends the tool;
  - a left click places, one step;
  - a left press moved less than the drag distance and let go is a click: it places.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets
from PySide6 import QtTest
from PySide.QtCore import Qt

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ToolDrag"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
VIEWP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW_X, VIEW_Y, SCALE = 120.0, 110.0, 2.0
EDGE = 65536 + 103
STATE = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def win():
    return mw().windowHandle()


def doc():
    return FreeCAD.getDocument(DOC)


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.isVisible() and v.metaObject().className() == "TechDrawGui::QGVPage":
            return v
    return None


def dims():
    return [o for o in doc().Objects if o.TypeId == "TechDraw::DrawViewDimension"]


def at_window(scene_pt):
    gv = page_view()
    return mw().mapFromGlobal(gv.viewport().mapToGlobal(gv.mapFromScene(scene_pt)))


def centre():
    gv = page_view()
    return gv.mapToScene(gv.viewport().rect().center())


def slanted_point():
    """the middle of the plate's slanted edge, in page coordinates"""
    for it in page_view().scene().items():
        if it.type() != EDGE or not it.isVisible():
            continue
        r = it.sceneBoundingRect()
        if r.width() > 60 and r.height() > 60 and abs(r.width() - r.height()) > 40:
            return r.center()
    raise RuntimeError("no slanted edge")


def paper_point():
    return QtCore.QPointF((VIEW_X + 58.0) * 10.0, -(VIEW_Y - 5.0) * 10.0)


def press(p, button):
    QtTest.QTest.mousePress(win(), button, Qt.NoModifier, p)
    settle(0.05)


def release(p, button):
    QtTest.QTest.mouseRelease(win(), button, Qt.NoModifier, p)
    settle(0.3)


def hover(scene_pt):
    p = at_window(scene_pt)
    QtTest.QTest.mouseMove(win(), p + QtCore.QPoint(6, 6))
    settle(0.15)
    QtTest.QTest.mouseMove(win(), p)
    settle(0.3)
    return p


def click(scene_pt, button=Qt.LeftButton):
    p = hover(scene_pt)
    press(p, button)
    release(p, button)
    settle(0.6)


def moves(p, dx, dy, steps=8):
    for i in range(1, steps + 1):
        QtTest.QTest.mouseMove(win(), p + QtCore.QPoint(dx * i // steps, dy * i // steps))
        settle(0.04)
    return p + QtCore.QPoint(dx, dy)


def menu_has(name):
    menu = QtWidgets.QApplication.activePopupWidget()
    return menu is not None and any(a.objectName() == name for a in menu.actions())


def menu_take(name):
    """an entry of the open menu; the menu closed whether it is there or not"""
    menu = QtWidgets.QApplication.activePopupWidget()
    for a in menu.actions() if menu is not None else []:
        if a.objectName() == name:
            a.trigger()
            break
    if menu is not None:
        menu.close()
    settle(0.6)


def close_popup():
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        STATE["menu"] = True
        popup.close()


def no_menu():
    shown = STATE.pop("menu", False) or QtWidgets.QApplication.activePopupWidget() is not None
    return not shown


def picked():
    """the tool's pick is there: one dimension, the preview, and its step open"""
    return len(dims()) == STATE["placed"] + 1 and doc().HasPendingTransaction


def make():
    d = FreeCAD.newDocument(DOC)
    outline = Part.makePolygon([FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(40, 0, 0),
                                FreeCAD.Vector(40, 20, 0), FreeCAD.Vector(10, 20, 0),
                                FreeCAD.Vector(0, 0, 0)])
    plate = d.addObject("Part::Feature", "Plate")
    plate.Shape = Part.Face(outline).extrude(FreeCAD.Vector(0, 0, 5))
    page = d.addObject("TechDraw::DrawPage", "Page")
    tmpl = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    view = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [plate]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    view.XDirection = FreeCAD.Vector(1, 0, 0)
    view.ScaleType = "Custom"
    view.Scale = SCALE
    view.X, view.Y = VIEW_X, VIEW_Y
    d.recompute()
    settle(3)
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    page.ViewObject.doubleClicked()
    settle(3)
    gv = page_view()
    # The paper clicked on is 174 px right of the middle: a page wide enough
    # for it, however wide the side panels are (register 771)
    short = 600 - gv.viewport().width()
    if short > 0:
        mw().showNormal()
        mw().resize(mw().width() + short, mw().height())
        settle(1)
    gv.resetTransform()
    gv.scale(0.3, 0.3)
    gv.centerOn(QtCore.QPointF(VIEW_X * 10.0, -VIEW_Y * 10.0))
    settle(1)
    d.clearUndos()
    STATE["placed"] = 0


def start_with_pick():
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_Dimension")
    settle(0.8)
    click(slanted_point())
    hover(paper_point())


def pan_leg(name, buttons):
    """press the buttons in turn on the paper, drag, let go in reverse: did the page pan,
    and is the tool still there with its pick?"""
    start_with_pick()
    before_pick = picked()
    settle(0.5)
    was = centre()
    note("INFO %s: the centre before the drag (%.1f, %.1f)" % (name, was.x(), was.y()))
    undo0 = list(doc().UndoNames)
    QtCore.QTimer.singleShot(1200, close_popup)
    p = at_window(paper_point())
    for b in buttons:
        press(p, b)
    end = moves(p, -80, 50)
    for b in reversed(buttons):
        release(end, b)
    settle(0.8)
    now = centre()
    moved = abs(now.x() - was.x()) + abs(now.y() - was.y())
    check("%s: the drag pans the page" % name, moved > 20.0,
          "the page's centre moved %.1f, from (%.1f, %.1f) to (%.1f, %.1f), the viewport %s"
          % (moved, was.x(), was.y(), now.x(), now.y(), page_view().viewport().size()))
    check("%s: the tool stays with its pick, nothing placed, no menu" % name,
          before_pick and picked() and list(doc().UndoNames)[1:] == undo0[1:]
          and no_menu(),
          (before_pick, picked(), list(doc().UndoNames)[:3]))
    QtTest.QTest.keyClick(page_view(), Qt.Key_Escape)
    settle(0.6)


def run():
    had_vg = GEN.GetBool("PageRendererVg", False)
    had_nav = VIEWP.GetString("NavigationStyle", "")
    try:
        import TechDrawGui  # noqa: F401
        GEN.SetBool("PageRendererVg", False)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "TransactionLogCoalesceSeconds", 0)
        VIEWP.SetString("NavigationStyle", "Gui::RevitNavigationStyle")
        make()
        pan_leg("Revit, left+right", [Qt.LeftButton, Qt.RightButton])
        VIEWP.SetString("NavigationStyle", "Gui::GestureNavigationStyle")
        settle(0.5)
        pan_leg("Gesture, right", [Qt.RightButton])

        # plain clicks as before
        start_with_pick()
        click(paper_point(), Qt.RightButton)
        check("a right click opens the tool's menu, the pick kept",
              picked() and menu_has("ToolClear") and menu_has("ToolExit"),
              [o.Name for o in dims()])
        menu_take("ToolClear")
        check("... Clear Picks clears the pick",
              len(dims()) == STATE["placed"] and not doc().HasPendingTransaction,
              ([o.Name for o in dims()], doc().HasPendingTransaction))
        click(slanted_point())
        on = picked()
        click(paper_point(), Qt.RightButton)
        menu_take("ToolExit")
        FreeCADGui.Selection.clearSelection()
        click(slanted_point())
        check("... a pick again takes; Exit ends the tool (a pick then makes nothing)",
              on and len(dims()) == STATE["placed"], [o.Name for o in dims()])

        start_with_pick()
        click(paper_point())
        STATE["placed"] += 1
        check("a left click places: one dimension, its step made",
              len(dims()) == STATE["placed"] and not doc().HasPendingTransaction,
              ([o.Name for o in dims()], list(doc().UndoNames)[:2]))
        QtTest.QTest.keyClick(page_view(), Qt.Key_Escape)
        settle(0.6)

        start_with_pick()
        p = hover(paper_point())
        jitter = max(1, QtWidgets.QApplication.startDragDistance() // 2)
        press(p, Qt.LeftButton)
        end = moves(p, jitter, 0, steps=2)
        release(end, Qt.LeftButton)
        settle(0.6)
        STATE["placed"] += 1
        check("a left press moved %d px, less than the drag distance, and let go: a click, "
              "it places" % jitter,
              len(dims()) == STATE["placed"] and not doc().HasPendingTransaction,
              ([o.Name for o in dims()], doc().HasPendingTransaction))
        QtTest.QTest.keyClick(page_view(), Qt.Key_Escape)
        settle(0.6)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        GEN.SetBool("PageRendererVg", had_vg)
        if had_nav:
            VIEWP.SetString("NavigationStyle", had_nav)
        else:
            VIEWP.RemString("NavigationStyle")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
