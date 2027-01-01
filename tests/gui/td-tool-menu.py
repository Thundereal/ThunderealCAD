# SPDX-License-Identifier: LGPL-2.1-or-later
"""A tool of a drawing page works without a keyboard: its right-click menu
(register 924).

The right button cleared a page tool's picks and, pressed again, ended the tool;
M, for the next dimension the picks make, and Esc had no other way in: nothing
for a finger, a pen or a browser. Now the right button opens the tool's menu, in
the smart Dimension tool all it can do at that moment. Claims:
  - nothing picked: Exit and the page's menu; on a view the same, not the view's
    own menu, and nothing is selected; the tool stays on;
  - a circle picked: the menu names each dimension it makes, the one shown ticked,
    then Next, Place, Take Back, Clear and Exit; Next and Exit show their keys;
    opening it ends and clears nothing;
  - Next and an entry of the list change the dimension, as M does; M still does;
  - Place puts the dimension where the menu was opened, wherever the mouse is by then,
    one undo step;
  - Next shows the key it is set to; a right click on a dimension opens the tool's menu
    too, and selects nothing;
  - Take Back lets go of the last pick alone, Clear of all, nothing left open;
  - Exit ends the tool, its preview gone, no step made;
  - a click beside the menu, of either button, closes it and is no click of the tool; so
    does Esc;
  - the right button dragged opens no menu; the menu key opens it; so does a
    finger held on the page, which picks nothing, and one that moves does not;
  - the hints name the right button;
  - a page in a window of its own that is not the active one, from Python: the
    menu, and a step that is that page's window's.
GT_RENDERER=1 draws the page with the 3D renderer, else Qt draws it.
"""
import os
import re
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

Qt = QtCore.Qt
V = FreeCAD.Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import move_pointer  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MODE, NEXT, PLACE = "ToolMode", "ToolNextMode", "ToolPlace"
BACK, CLEAR, EXIT, PAGE = "ToolTakeBack", "ToolClear", "ToolExit", "Page"
FULL = [NEXT, PLACE, BACK, CLEAR, EXIT, PAGE]
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General").SetBool(
    "PageRendererVg", os.environ.get("GT_RENDERER") == "1")
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
    "TransactionLogCoalesceSeconds", 0)
VIEW.SetString("DocViewTarget", "Tab")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


KEEP = []       # the wrappers a widget was found through: let go of, they take it with them


def mdi_widget(name):
    """the page's window, in the main window or one of its own"""
    for top in QtWidgets.QApplication.topLevelWidgets():
        for w in [top] + top.findChildren(QtWidgets.QWidget, name):
            if (w.objectName() == name
                    and w.metaObject().className() == "TechDrawGui::MDIViewPage"):
                KEEP.append((top, w))
                return w
    return None


def page_view(name):
    w = mdi_widget(name)
    views = w.findChildren(QtWidgets.QGraphicsView) if w is not None else []
    KEEP.append(views)
    return views[0] if views else None


def at(gv, x, y):
    """the viewport's pixel of a place on the page, mm from its lower left corner"""
    return gv.mapFromScene(QtCore.QPointF(x * 10.0, -y * 10.0))


def popup():
    m = QtWidgets.QApplication.activePopupWidget()
    return m if isinstance(m, QtWidgets.QMenu) else None


def close_menus():
    for _ in range(5):
        m = QtWidgets.QApplication.activePopupWidget()
        if m is None:
            return
        m.close()
        settle(0.1)


def move(gv, p):
    move_pointer(gv.viewport(), p + QtCore.QPoint(4, 4))
    settle(0.05)
    move_pointer(gv.viewport(), p)
    settle(0.1)


def click(name, x, y):
    gv = page_view(name)
    p = at(gv, x, y)
    move(gv, p)
    QtTest.QTest.mouseClick(gv.viewport(), Qt.LeftButton, Qt.NoModifier, p)
    # two clicks here are two clicks, no double click
    settle(0.6)


def right_click(name, x, y):
    """as a hand makes it, with the context menu event the system adds"""
    close_menus()
    gv = page_view(name)
    p = at(gv, x, y)
    move(gv, p)
    QtTest.QTest.mousePress(gv.viewport(), Qt.RightButton, Qt.NoModifier, p)
    settle(0.05)
    QtTest.QTest.mouseRelease(gv.viewport(), Qt.RightButton, Qt.NoModifier, p)
    QtWidgets.QApplication.sendEvent(
        gv.viewport(), QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, p,
                                               gv.viewport().mapToGlobal(p)))
    settle(0.4)
    return popup()


def entries(menu):
    if menu is None:
        return []
    return [a.objectName() or (a.menu().objectName() if a.menu() else "") or a.text()
            for a in menu.actions() if not a.isSeparator()]


def modes(menu):
    """the dimensions the menu offers: text, ticked"""
    return [(a.text(), a.isChecked()) for a in (menu.actions() if menu else [])
            if a.objectName() == MODE]


def text_of(menu, name):
    for a in menu.actions() if menu is not None else []:
        if a.objectName() == name:
            return a.text()
    return ""


def take(menu, name, text=None):
    """an entry taken by a click on it; False where it is not there"""
    for a in menu.actions() if menu is not None else []:
        if a.objectName() == name and (text is None or a.text() == text):
            QtTest.QTest.mouseClick(menu, Qt.LeftButton, Qt.NoModifier,
                                    menu.actionGeometry(a).center())
            settle(0.6)
            return check("... the entry closes the menu", popup() is None)
    close_menus()
    return False


def key(name, k):
    gv = page_view(name)
    gv.setFocus()
    QtTest.QTest.keyClick(gv, k)
    settle(0.5)


def dims(doc):
    return [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawViewDimension")]


def types(doc):
    return [d.Type for d in dims(doc)]


def picks():
    return sorted(n for s in FreeCADGui.Selection.getSelectionEx("", 0) for n in s.SubElementNames)


def is_open(doc):
    return bool(doc.HasPendingTransaction)


def edge_at(view, test):
    for i in range(len(view.getEdgeNames())):
        b = view.getEdgeByIndex(i).BoundBox
        if test(b):
            return i
    raise RuntimeError("no such edge")


def on_edge(view, edge, part=0.3):
    e = view.getEdgeByIndex(edge)
    p = e.valueAt(e.FirstParameter + (e.LastParameter - e.FirstParameter) * part)
    return view.X.Value + p.x, view.Y.Value + p.y


def hint_text():
    for w in QtWidgets.QApplication.allWidgets():
        if w.objectName() in ("hintLabel", "SB_HintLabel"):
            return " ".join(re.sub(r"<[^>]*>", " ", w.text()).split())
    return ""


def start():
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_Dimension")
    settle(0.8)


def make(name, page_name):
    doc = FreeCAD.newDocument(name)
    src = doc.addObject("Part::Feature", "Shape")
    src.Shape = Part.makeBox(60, 40, 20).cut(
        Part.makeCylinder(8, 60, V(20, 20, -10), V(0, 0, 1)))
    page = doc.addObject("TechDraw::DrawPage", page_name)
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [src]
    view.Direction = (0, 0, 1)
    view.ScaleType = "Custom"
    view.Scale = 1.0
    view.X, view.Y = 100, 120
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(4)
    gv = page_view(page_name)
    gv.fitInView(gv.scene().itemsBoundingRect(), Qt.KeepAspectRatio)
    settle(1)
    doc.UndoMode = 1
    doc.clearUndos()
    circle = edge_at(view, lambda b: abs(b.XLength - 16) < 0.1 and abs(b.YLength - 16) < 0.1)
    low = edge_at(view, lambda b: abs(b.YLength) < 1e-6 and b.YMin < 0)
    high = edge_at(view, lambda b: abs(b.YLength) < 1e-6 and b.YMin > 0)
    return doc, view, circle, low, high


PAPER = (170, 160)          # beside the view
FACE = (118, 108)           # on the view, off its lines


def nothing_picked(doc, view):
    start()
    menu = right_click("P1", *PAPER)
    check("nothing picked: the tool's menu", entries(menu) == [EXIT, PAGE], entries(menu))
    # each read as it is fetched: PySide 6.11.1 on macOS deletes a submenu's
    # wrapper at the next menu() call
    page = []
    for a in menu.actions() if menu else []:
        below = a.menu()
        if below:
            page.append(entries(below))
    check("... the page's menu below", len(page) == 1 and len(page[0]) == 6, page)
    close_menus()
    menu = right_click("P1", *FACE)
    check("on a view: the tool's menu, not the view's", entries(menu) == [EXIT, PAGE],
          entries(menu))
    close_menus()
    check("... and nothing is selected", FreeCADGui.Selection.getSelectionEx("", 0) == [])


def circle_menu(doc, view, circle):
    click("P1", *on_edge(view, circle))
    move(page_view("P1"), at(page_view("P1"), *PAPER))
    check("the tool is still on: a circle clicked makes a diameter", types(doc) == ["Diameter"],
          types(doc))
    text = hint_text()
    check("the hints name the right button's menu", "menu" in text.lower(), text)
    menu = right_click("P1", *PAPER)
    got = entries(menu)
    check("a circle picked: all the tool can do", got == [MODE] * 3 + FULL, got)
    got = modes(menu)
    check("... each dimension by name, the one shown ticked",
          got == [("Diameter", True), ("Radius", False), ("Extent", False)], got)
    check("... Next shows its key", text_of(menu, NEXT).endswith("\tM"), text_of(menu, NEXT))
    # as the system writes it: a sign of its own on macOS
    esc = QtGui.QKeySequence(Qt.Key_Escape).toString(QtGui.QKeySequence.NativeText)
    check("... Exit shows its key", text_of(menu, EXIT).endswith("\t" + esc),
          (text_of(menu, EXIT), esc))
    if menu is not None:
        menu.grab().save(os.path.join(OUT, "menu.png"))
        mw().grab().save(os.path.join(OUT, "window.png"))
    check("... the preview and the pick stay", types(doc) == ["Diameter"] and len(picks()) == 1
          and is_open(doc), (types(doc), picks()))
    done = take(menu, NEXT)
    check("Next: a radius", done and types(doc) == ["Radius"], types(doc))
    got = modes(right_click("P1", *PAPER))
    check("... ticked now", [t for t, on in got if on] == ["Radius"], got)
    close_menus()
    key("P1", Qt.Key_M)
    was = dims(doc)[0].Type if dims(doc) else None
    check("M still gives the next, an extent", was not in (None, "Radius", "Diameter"), was)
    done = take(right_click("P1", *PAPER), MODE, "Diameter")
    check("Diameter taken from the list", done and types(doc) == ["Diameter"], types(doc))


def dismissed(doc):
    """a press beside the menu, the way the window system gives it"""
    menu = right_click("P1", *PAPER)
    gv = page_view("P1")
    window = mw().windowHandle()
    p = gv.viewport().mapToGlobal(at(gv, PAPER[0] - 15, PAPER[1] + 5))
    beside = menu is not None and not menu.geometry().contains(p)
    check("a place on the page beside the menu", beside)
    p = window.mapFromGlobal(p)
    n = len(doc.UndoNames)
    if beside:
        QtTest.QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, p)
        settle(0.1)
        QtTest.QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, p)
        settle(0.8)
    check("a click beside the menu closes it", menu is not None and popup() is None)
    check("... and places nothing", is_open(doc) and len(doc.UndoNames) == n
          and types(doc) == ["Diameter"], (is_open(doc), doc.UndoNames, types(doc)))
    close_menus()
    menu = right_click("P1", *PAPER)
    if menu is not None:
        QtTest.QTest.keyClick(menu, Qt.Key_Escape)
        settle(0.5)
    check("Esc closes the menu alone", menu is not None and popup() is None
          and types(doc) == ["Diameter"] and is_open(doc), types(doc))
    close_menus()


def dragged(doc):
    gv = page_view("P1")
    p = at(gv, *PAPER)
    move(gv, p)
    QtTest.QTest.mousePress(gv.viewport(), Qt.RightButton, Qt.NoModifier, p)
    for i in range(1, 9):
        q = p + QtCore.QPoint(-6 * i, 0)
        QtWidgets.QApplication.sendEvent(gv.viewport(), QtGui.QMouseEvent(
            QtCore.QEvent.MouseMove, QtCore.QPointF(q),
            QtCore.QPointF(gv.viewport().mapToGlobal(q)), Qt.NoButton, Qt.RightButton,
            Qt.NoModifier))
        settle(0.03)
    QtTest.QTest.mouseRelease(gv.viewport(), Qt.RightButton, Qt.NoModifier, q)
    settle(0.5)
    check("the right button dragged: no menu", popup() is None, entries(popup()))
    check("... the preview stays", types(doc) == ["Diameter"] and is_open(doc), types(doc))
    close_menus()


def other_ways(doc):
    gv = page_view("P1")
    gv.setFocus()
    p = at(gv, *PAPER)
    move(gv, p)
    QtWidgets.QApplication.sendEvent(
        gv.viewport(), QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Keyboard, p,
                                               gv.viewport().mapToGlobal(p)))
    settle(0.4)
    got = entries(popup())
    check("the menu key: the tool's menu", got == [MODE] * 3 + FULL, got)
    close_menus()
    device = QtTest.QTest.createTouchDevice()
    port = gv.viewport()
    hold = QtWidgets.QApplication.styleHints().mousePressAndHoldInterval() / 1000.0 + 0.4
    p = at(gv, *FACE)
    before = picks()
    n = len(doc.UndoNames)
    QtTest.QTest.touchEvent(port, device).press(0, p, port).commit()
    settle(hold)
    got = entries(popup())
    QtTest.QTest.touchEvent(port, device).release(0, p, port).commit()
    settle(0.4)
    check("a finger held on the page: the tool's menu", got == [MODE] * 3 + FULL, got)
    check("... still open when the finger lets go", popup() is not None)
    check("... it picked and placed nothing", picks() == before and is_open(doc)
          and len(doc.UndoNames) == n and types(doc) == ["Diameter"],
          (before, picks(), types(doc)))
    close_menus()
    QtTest.QTest.touchEvent(port, device).press(0, p, port).commit()
    settle(0.1)
    for i in range(1, 6):
        QtTest.QTest.touchEvent(port, device).move(0, p + QtCore.QPoint(6 * i, 0), port).commit()
        settle(0.05)
    settle(hold)
    got = entries(popup())
    QtTest.QTest.touchEvent(port, device).release(0, p + QtCore.QPoint(30, 0), port).commit()
    settle(0.4)
    check("a finger that moves: no menu", got == [], got)
    close_menus()


def place_it(doc, view):
    n = len(doc.UndoNames) - (1 if is_open(doc) else 0)
    where = (150, 80)
    menu = right_click("P1", *where)
    gv = page_view("P1")
    # to the window, which gives it to the menu that is open, as the window system does
    QtTest.QTest.mouseMove(mw().windowHandle(),
                           mw().mapFromGlobal(gv.viewport().mapToGlobal(at(gv, 200, 170))))
    settle(0.3)
    done = take(menu, PLACE)
    names = list(doc.UndoNames)
    check("Place: one undo step, nothing open", done and len(names) == n + 1 and not is_open(doc),
          names)
    made = dims(doc)
    spot = (view.X.Value + made[0].X.Value, view.Y.Value + made[0].Y.Value) if made else None
    check("... where the menu was opened", spot is not None
          and abs(spot[0] - where[0]) < 6 and abs(spot[1] - where[1]) < 6, (spot, where))


def measured(doc):
    """the elements the newest dimension measures: a plain click on the page selects what
    it hit alone, the tool keeps its picks itself"""
    made = dims(doc)
    return sorted(n for _obj, subs in (made[-1].References2D if made else [])
                  for n in ([subs] if isinstance(subs, str) else subs))


def on_a_dimension(doc, view, circle):
    """a right click on the dimension placed; the key as set; a right click beside"""
    made = dims(doc)[0]
    label = (view.X.Value + made.X.Value, view.Y.Value + made.Y.Value)
    got = entries(right_click("P1", *label))
    close_menus()
    check("on a dimension, nothing picked: the tool's menu", got == [EXIT, PAGE], got)
    check("... nothing selected", FreeCADGui.Selection.getSelectionEx("", 0) == [])
    click("P1", *on_edge(view, circle))
    move(page_view("P1"), at(page_view("P1"), *PAPER))
    got = entries(right_click("P1", *label))
    close_menus()
    check("... with a pick: all the tool can do", got == [MODE] * 3 + FULL, got)
    cmd = FreeCADGui.Command.get("TechDraw_NextToolMode")
    cmd.setShortcut("N")
    settle(0.4)
    text = text_of(right_click("P1", *PAPER), NEXT)
    cmd.resetShortcut()
    check("Next shows the key it is set to", text.endswith("\tN"), repr(text))
    gv = page_view("P1")
    window = mw().windowHandle()
    p = gv.viewport().mapToGlobal(at(gv, PAPER[0] - 15, PAPER[1] + 5))
    p = window.mapFromGlobal(p)
    n = len(dims(doc))
    if popup() is not None:
        QtTest.QTest.mousePress(window, Qt.RightButton, Qt.NoModifier, p)
        settle(0.1)
        QtTest.QTest.mouseRelease(window, Qt.RightButton, Qt.NoModifier, p)
        settle(0.8)
    check("a right click beside the menu closes it alone", popup() is None and is_open(doc)
          and len(dims(doc)) == n, (entries(popup()), types(doc)))
    done = take(right_click("P1", *PAPER), CLEAR)
    check("... cleared for the next", done and not is_open(doc))


def take_back(doc, view, low, high):
    n = len(dims(doc))
    first, second = "Edge%d" % low, "Edge%d" % high
    click("P1", *on_edge(view, low))
    click("P1", *on_edge(view, high))
    move(page_view("P1"), at(page_view("P1"), *PAPER))
    check("two edges picked: their distance", len(dims(doc)) == n + 1
          and measured(doc) == sorted([first, second]), (types(doc), measured(doc)))
    done = take(right_click("P1", *PAPER), BACK)
    check("Take Back: the last pick alone, the dimension the first edge's", done
          and len(dims(doc)) == n + 1 and measured(doc) == [first], (types(doc), measured(doc)))
    done = take(right_click("P1", *PAPER), BACK)
    check("Take Back again: nothing picked, nothing open", done and picks() == []
          and len(dims(doc)) == n and not is_open(doc), (picks(), types(doc)))
    click("P1", *on_edge(view, low))
    click("P1", *on_edge(view, high))
    done = take(right_click("P1", *PAPER), CLEAR)
    check("Clear: nothing picked, nothing open", done and picks() == []
          and len(dims(doc)) == n and not is_open(doc), (picks(), types(doc)))
    got = entries(right_click("P1", *PAPER))
    check("... the tool is still on", got == [EXIT, PAGE], got)
    close_menus()


def exit_it(doc, view, circle):
    n, steps = len(dims(doc)), len(doc.UndoNames)
    click("P1", *on_edge(view, circle))
    check("a pick before Exit", len(dims(doc)) == n + 1, types(doc))
    done = take(right_click("P1", *PAPER), EXIT)
    check("Exit: the preview gone, no step, nothing open", done and len(dims(doc)) == n
          and len(doc.UndoNames) == steps and not is_open(doc), (types(doc), doc.UndoNames))
    FreeCADGui.Selection.clearSelection()
    click("P1", *on_edge(view, circle))
    check("... the tool has ended: a click makes no dimension", len(dims(doc)) == n, types(doc))
    got = entries(right_click("P1", *PAPER))
    close_menus()
    check("... and the page has its own menu again", len(got) == 6, got)
    doc.undo()
    settle(0.6)
    check("Undo takes back the dimension placed", len(dims(doc)) == n - 1, types(doc))


def other_window():
    """a page in a window of its own, the main window the active one"""
    VIEW.SetString("DocViewTarget", "Floating")
    doc, view, circle, _low, _high = make("ToolMenuFloating", "P2")
    if not check("the page has a window of its own", mdi_widget("P2").isWindow()):
        return
    start()
    click("P2", *on_edge(view, circle))
    move(page_view("P2"), at(page_view("P2"), *PAPER))
    check("a circle picked there", types(doc) == ["Diameter"], types(doc))
    mw().activateWindow()
    settle(1)
    mine = [v for v in FreeCADGui.getDocument(doc.Name).mdiViewsOfType("TechDrawGui::MDIViewPage")
            if v.getPage().Name == "P2"][0]
    n = len(mine.undoActions()) - (1 if is_open(doc) else 0)
    mine.showMenuAt(*PAPER)
    settle(0.5)
    menu = popup()
    check("a window that is not the active one: the menu from Python",
          entries(menu) == [MODE] * 3 + FULL, entries(menu))
    done = take(menu, NEXT)
    check("... Next there", done and types(doc) == ["Radius"], types(doc))
    mine.showMenuAt(*PAPER)
    settle(0.5)
    done = take(popup(), PLACE)
    check("... Place there: one step, that window's", done and not is_open(doc)
          and len(mine.undoActions()) == n + 1, (n, mine.undoActions()))
    mine.showMenuAt(*PAPER)
    settle(0.5)
    take(popup(), EXIT)


def body():
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    doc, view, circle, low, high = make("ToolMenu", "P1")
    nothing_picked(doc, view)
    circle_menu(doc, view, circle)
    dismissed(doc)
    dragged(doc)
    other_ways(doc)
    place_it(doc, view)
    on_a_dimension(doc, view, circle)
    take_back(doc, view, low, high)
    exit_it(doc, view, circle)
    other_window()


def run():
    try:
        body()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        close_menus()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
