# SPDX-License-Identifier: LGPL-2.1-or-later
"""The menu of an item on a page does its extras there and then (register 375).

A right click on a page opened the page's menu wherever it was. Now it opens the
menu of what is under the pointer, with the page's menu below it. Each entry is
taken by a right click on the item, as a hand makes it, and is one undo step,
undone and redone here. Claims:
  - a dimension: Increase and Decrease Decimal Places, Flip Arrows with a tick;
    on one of two selected, both change in one step; on one that is not selected,
    it is selected and it alone changes; one whose text names no places has no
    entry for them;
  - a view: Lock Position with a tick, for several at once, all locked first;
    not for the front view of a projection group, which always stays locked;
  - a line: Style, a list with samples; Hide This Line; and on its view Unhide All
    Lines, which brings back what was hidden so; an edge behind the part, drawn in
    the hidden line style, has no Style; an edge of the part has no Delete;
  - Delete: a dimension, a balloon, a cosmetic line -- the line alone, though an
    edge of the part is selected with it, whose view the Delete key would take;
  - empty paper: the page's menu as it was, and the same six below an item's;
  - the menu key opens the menu of the item selected; a finger held on an item
    opens it too, a finger that moves does not;
  - on a page whose window is not the active one, opened from Python: the step is
    that page's window's, not the active one's;
  - with a task panel open, the page's menu alone.
GT_RENDERER=1 draws the page with the 3D renderer, else Qt draws it.
"""
import os
import re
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
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MORE, FEWER = "TechDraw_ExtensionIncreaseDecimal", "TechDraw_ExtensionDecreaseDecimal"
LOCK, DELETE = "TechDraw_ExtensionLockUnlockView", "Std_Delete"
# first where a face is under the pointer (1109)
DIMENSION = "TechDraw_Dimension"
PAGE_ENTRIES = 6
S = {"done": False, "boxes": [], "held": False}
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General").SetBool(
    "PageRendererVg", os.environ.get("GT_RENDERER") == "1")
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView").SetString(
    "DocViewTarget", "Tab")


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


def page_view(name):
    for w in mw().findChildren(QtWidgets.QWidget, name):
        if w.metaObject().className() == "TechDrawGui::MDIViewPage":
            return w.findChildren(QtWidgets.QGraphicsView)[0]
    return None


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


def send(port, event):
    """the event, and the menu it opens closed again where it holds the event until
    then, as the page's did before: the claims fail, the run goes on"""
    S["held"] = True

    def let_go():
        if S["held"] and popup() is not None:
            popup().close()

    QtCore.QTimer.singleShot(700, let_go)
    QtWidgets.QApplication.sendEvent(port, event)
    S["held"] = False


def right_click(name, x, y):
    """a right click there, as a hand makes it: the menu it opens"""
    close_menus()
    gv = page_view(name)
    port, p = gv.viewport(), at(gv, x, y)
    QtTest.QTest.mouseMove(port, p + QtCore.QPoint(5, 5))
    settle(0.05)
    QtTest.QTest.mouseMove(port, p)
    settle(0.1)
    QtTest.QTest.mousePress(port, Qt.RightButton, Qt.NoModifier, p)
    settle(0.05)
    QtTest.QTest.mouseRelease(port, Qt.RightButton, Qt.NoModifier, p)
    if popup() is None:
        # the test's events come from no system, which brings the menu's own
        ev = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, p, port.mapToGlobal(p))
        QtCore.QTimer.singleShot(0, lambda: send(port, ev))
    for _ in range(40):
        settle(0.05)
        if popup() is not None:
            break
    settle(0.1)
    return popup()


def entries(menu):
    """an open menu's entries: object name, or text for one with none"""
    if menu is None:
        return []
    return [a.objectName() or (a.menu().objectName() if a.menu() else "") or a.text()
            for a in menu.actions() if not a.isSeparator()]


def entry(menu, name):
    for a in menu.actions() if menu is not None else []:
        if a.objectName() == name or (a.menu() and a.menu().objectName() == name):
            return a
    return None


def take(menu, name, sub=None):
    """an entry of an open menu taken; False where it is not there"""
    a = entry(menu, name)
    if a is not None and sub is not None:
        a = sub(a.menu())
    if a is None:
        close_menus()
        return False
    a.trigger()
    close_menus()
    settle(0.6)
    return True


def select(*items):
    FreeCADGui.Selection.clearSelection()
    for it in items:
        obj, sub = it if isinstance(it, tuple) else (it, "")
        FreeCADGui.Selection.addSelection(obj.Document.Name, obj.Name, sub)
    settle(0.3)


def selected():
    return sorted((s.ObjectName, tuple(s.SubElementNames))
                  for s in FreeCADGui.Selection.getSelectionEx("", 0))


def step(what, doc, act, read, want):
    """an entry taken: what it makes, in one undo step, undone and redone"""
    before, n = read(), len(doc.UndoNames)
    done = act()
    got = read()
    names = list(doc.UndoNames)[:len(doc.UndoNames) - n]
    if not check("%s" % what, done and got == want, (got, "" if done else "no such entry")):
        return False
    check("... one undo step", len(names) == 1, names)
    doc.undo()
    settle(0.5)
    check("... undone", read() == before, read())
    doc.redo()
    settle(0.5)
    return check("... redone", read() == want, read())


def middle(view, edge):
    e = view.getEdgeByIndex(edge)
    p = e.valueAt((e.FirstParameter + e.LastParameter) / 2)
    return view.X.Value + p.x, view.Y.Value + p.y


def edge_at(view, test):
    for i in range(len(view.getEdgeNames())):
        try:
            b = view.getEdgeByIndex(i).BoundBox
        except Exception:
            continue
        if test(b):
            return i
    return None


def new_page(doc, name):
    page = doc.addObject("TechDraw::DrawPage", name)
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", name + "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    return page


def new_view(doc, page, name, src, x, y, direction=(0, 0, 1)):
    view = doc.addObject("TechDraw::DrawViewPart", name)
    page.addView(view)
    view.Source = [src]
    view.Direction = direction
    view.ScaleType = "Custom"
    view.Scale = 1.0
    view.X, view.Y = x, y
    return view


def dimension(doc, page, view, name, edge, x, y):
    dim = doc.addObject("TechDraw::DrawViewDimension", name)
    dim.Type = "Distance"
    dim.References2D = [(view, "Edge%d" % edge)]
    dim.FormatSpec = "%.2f"
    page.addView(dim)
    dim.X, dim.Y = x, y
    return dim


def place(view, dim):
    return view.X.Value + dim.X.Value, view.Y.Value + dim.Y.Value


def boxes():
    """a question a command asks: said, and answered Yes"""
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        S["boxes"].append(w.text())
        yes = w.button(QtWidgets.QMessageBox.Yes)
        (yes.click if yes else w.reject)()
    if not S["done"]:
        QtCore.QTimer.singleShot(100, boxes)


def dimensions(doc, a, d1, d2):
    spec = lambda: (d1.FormatSpec, d2.FormatSpec)
    select()
    menu = right_click("P1", *place(a, d1))
    check("a dimension: its menu", entries(menu) == [MORE, FEWER, "FlipArrows", DELETE, "Page"],
          entries(menu))
    check("... and it is selected", selected() == [(d1.Name, ())], selected())
    page = entry(menu, "Page")
    check("... the page's menu below", page is not None
          and len(entries(page.menu())) == PAGE_ENTRIES,
          entries(page.menu()) if page else None)
    step("Increase Decimal Places", doc, lambda: take(menu, MORE), spec, ("%.3f", "%.2f"))
    select(d1, d2)
    step("Decrease on one of two selected: both", doc,
         lambda: take(right_click("P1", *place(a, d1)), FEWER), spec, ("%.2f", "%.1f"))
    check("... the two still selected", len(selected()) == 2, selected())
    select(d1)
    step("Increase on one not selected: it alone", doc,
         lambda: take(right_click("P1", *place(a, d2)), MORE), spec, ("%.2f", "%.2f"))
    check("... it is selected", selected() == [(d2.Name, ())], selected())
    flips = lambda: (d1.ViewObject.FlipArrowheads, d2.ViewObject.FlipArrowheads)
    select(d1, d2)
    step("Flip Arrows on both", doc,
         lambda: take(right_click("P1", *place(a, d2)), "FlipArrows"), flips, (True, True))
    menu = right_click("P1", *place(a, d2))
    flip = entry(menu, "FlipArrows")
    check("... ticked after", flip is not None and flip.isChecked())
    close_menus()
    d2.FormatSpec = "about"
    doc.recompute()
    settle(0.5)
    select()
    got = entries(right_click("P1", *place(a, d2)))
    check("a text that names no decimal places: no entry for them",
          got == ["FlipArrows", DELETE, "Page"], got)
    close_menus()
    d2.FormatSpec = "%.2f"
    doc.recompute()
    settle(0.5)


def views(doc, a, b, group):
    locks = lambda: (a.LockPosition, b.LockPosition)
    spot = lambda v: (v.X.Value - 22, v.Y.Value - 12)   # on its face, off its lines
    select()
    menu = right_click("P1", *spot(a))
    check("a view: its menu", entries(menu) == [DIMENSION, LOCK, DELETE, "Page"], entries(menu))
    step("Lock Position", doc, lambda: take(menu, LOCK), locks, (True, False))
    select(a, b)
    menu = right_click("P1", *spot(b))
    lock = entry(menu, LOCK)
    check("two selected, one locked: no tick", lock is not None and not lock.isChecked())
    check("... the right click left both selected", len(selected()) == 2, selected())
    step("... the entry locks both", doc, lambda: take(menu, LOCK), locks, (True, True))
    menu = right_click("P1", *spot(b))
    lock = entry(menu, LOCK)
    check("both locked: a tick", lock is not None and lock.isChecked())
    step("... the entry unlocks both", doc, lambda: take(menu, LOCK), locks, (False, False))
    front = group.getItemByLabel("Front")
    right = group.getItemByLabel("Right")
    x, y = group.X.Value, group.Y.Value
    select()
    got = entries(right_click("P1", x + front.X.Value - 8, y + front.Y.Value - 3))
    close_menus()
    check("a projection group's front view: no Lock Position", got == [DIMENSION, DELETE, "Page"], got)
    got = entries(right_click("P1", x + right.X.Value - 4, y + right.Y.Value - 3))
    close_menus()
    check("... its other views have it", got == [DIMENSION, LOCK, DELETE, "Page"], got)


def lines(doc, a, cosmetic):
    top = edge_at(a, lambda b: abs(b.YLength) < 1e-6 and abs(b.XLength - 60) < 1e-6 and b.YMin > 1)
    names = lambda: sorted(a.getEdgeNames())
    shown = lambda: tuple(i for i in range(len(a.getEdgeNames())) if drawn(a, i))
    select()
    menu = right_click("P1", *middle(a, top))
    check("an edge of the part: its menu, no Delete",
          entries(menu) == ["TechDraw_Dimension", "LineStyle", "HideLine", "Page"], entries(menu))
    style = entry(menu, "LineStyle")
    acts = style.menu().actions() if style else []
    check("... Style: a list of the standard's lines", len(acts) > 5
          and [x.data() for x in acts] == sorted({x.data() for x in acts}), len(acts))
    if style:
        ink = sample_contrast(style.menu(), 0)
        check("... each with a sample that can be read", ink >= 3.0, ink)
    third = lambda m: next(x for x in m.actions() if x.data() == 3)
    step("Style: the third line of the standard", doc,
         lambda: take(menu, "LineStyle", third), lambda: looks(a).get(top, (1, True))[0], 3)
    everything = shown()
    step("Hide This Line", doc, lambda: take(right_click("P1", *middle(a, top)), "HideLine"),
         shown, tuple(i for i in everything if i != top))
    check("... and nothing is left selected", selected() == [], selected())
    menu = right_click("P1", a.X.Value - 22, a.Y.Value - 12)
    check("its view then has Unhide All Lines",
          entries(menu) == [DIMENSION, LOCK, "UnhideAllLines", DELETE, "Page"], entries(menu))
    step("Unhide All Lines", doc, lambda: take(menu, "UnhideAllLines"), shown, everything)

    # a cosmetic line, an edge of the part selected with it
    line = edge_at(a, lambda b: abs(b.XLength) < 1e-6 and abs(b.YLength - 20) < 1e-6
                   and abs(b.XMin - 24) < 1e-3)
    if not check("the cosmetic line is in the view", line is not None):
        return
    select((a, "Edge%d" % line))
    got = entries(right_click("P1", *middle(a, line)))
    close_menus()
    check("a cosmetic line: its menu, with Delete",
          got == ["TechDraw_Dimension", "LineStyle", "HideLine", DELETE, "Page"], got)
    n = len(names())
    select((a, "Edge%d" % line), (a, "Edge%d" % top))
    step("Delete on it, an edge of the part selected too: the line alone goes", doc,
         lambda: take(right_click("P1", *middle(a, line)), DELETE),
         lambda: (len(names()), a.Name in [o.Name for o in doc.Objects]), (n - 1, True))


def looks(view):
    """each line's own look by its edge number: (line number, shown), as stored"""
    out = {}
    body = bytes(view.dumpPropertyContent("GeomFormats", Compression=0)).decode("utf-8", "replace")
    for block in re.findall(r"<GeomFormat\b(.*?)</GeomFormat>", body, re.S):
        look = dict(re.findall(r'<(GeomIndex|LineNumber|Visible) value="([^"]*)"', block))
        out[int(look["GeomIndex"])] = (int(look["LineNumber"]), look["Visible"] == "1")
    return out


def drawn(view, i):
    """whether the page shows an edge: its item, by its place under the pointer"""
    return looks(view).get(i, (1, True))[1]


def sample_contrast(menu, row):
    """the most a row's right half, where its sample is, stands out from the menu, as
    it paints itself"""
    img = menu.grab().toImage()
    r = menu.actionGeometry(menu.actions()[row])
    ratio = img.devicePixelRatio()
    count = {}
    for x in range(int((r.right() - 60) * ratio), int((r.right() - 20) * ratio)):
        for y in range(int((r.top() + 3) * ratio), int((r.bottom() - 3) * ratio)):
            c = img.pixelColor(x, y)
            count[c.rgb()] = count.get(c.rgb(), 0) + 1
    ground = light(QtGui.QColor(max(count, key=count.get)))
    best = 1.0
    for rgb in count:
        a, b = sorted((light(QtGui.QColor(rgb)), ground))
        best = max(best, (b + 0.05) / (a + 0.05))
    return round(best, 2)


def light(c):
    part = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * part(c.redF()) + 0.7152 * part(c.greenF()) + 0.0722 * part(c.blueF())


def others(doc, a, balloon, d1):
    balloons = lambda: [o.Name for o in doc.Objects if o.TypeId == "TechDraw::DrawViewBalloon"]
    x, y = a.X.Value + balloon.X.Value, a.Y.Value + balloon.Y.Value
    select()
    menu = right_click("P1", x, y)
    check("a balloon: its menu", entries(menu) == [LOCK, DELETE, "Page"], entries(menu))
    step("Delete on it", doc, lambda: take(menu, DELETE), balloons, [])
    menu = right_click("P1", 15, 100)
    check("empty paper: the page's menu alone", len(entries(menu)) == PAGE_ENTRIES, entries(menu))
    close_menus()

    # the menu key
    select(d1)
    gv = page_view("P1")
    gv.setFocus()
    ev = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Keyboard, QtCore.QPoint(3, 3),
                                 gv.viewport().mapToGlobal(QtCore.QPoint(3, 3)))
    send(gv.viewport(), ev)
    settle(0.4)
    got = entries(popup())
    close_menus()
    check("the menu key: the menu of the dimension selected", got[:2] == [MORE, FEWER], got)

    # a finger
    device = QtTest.QTest.createTouchDevice()
    port, p = gv.viewport(), at(gv, *place(a, d1))
    hold = QtWidgets.QApplication.styleHints().mousePressAndHoldInterval() / 1000.0 + 0.4
    QtTest.QTest.touchEvent(port, device).press(0, p, port).commit()
    settle(hold)
    got = entries(popup())
    QtTest.QTest.touchEvent(port, device).release(0, p, port).commit()
    settle(0.3)
    check("a finger held on a dimension: its menu", got[:2] == [MORE, FEWER], got)
    check("... still open when the finger lets go", popup() is not None)
    close_menus()
    was = (d1.X.Value, d1.Y.Value)
    QtTest.QTest.touchEvent(port, device).press(0, p, port).commit()
    settle(0.1)
    for i in range(1, 6):
        QtTest.QTest.touchEvent(port, device).move(0, p + QtCore.QPoint(6 * i, 0), port).commit()
        settle(0.05)
    settle(hold)
    got = entries(popup())
    QtTest.QTest.touchEvent(port, device).release(0, p + QtCore.QPoint(30, 0), port).commit()
    settle(0.5)
    close_menus()
    check("a finger that moves drags, no menu", got == [] and d1.X.Value != was[0],
          (got, was, d1.X.Value))


def other_page(doc, a, d1, c, d3):
    """on P2, its window not the active one"""
    gdoc = FreeCADGui.getDocument(doc.Name)
    pages = {v.getPage().Name: v for v in gdoc.mdiViewsOfType("TechDrawGui::MDIViewPage")}
    mw().setActiveWindow(pages["P1"])
    settle(0.5)
    if not hasattr(pages["P2"], "showMenuAt"):
        check("a page's window opens its menu from Python", False)
        return
    n1 = list(pages["P1"].undoActions())
    for name, act, read, want in (
            ("Increase", MORE, lambda: d3.FormatSpec, "%.3f"),
            ("Flip Arrows", "FlipArrows", lambda: d3.ViewObject.FlipArrowheads, True)):
        select()
        n2 = len(pages["P2"].undoActions())
        pages["P2"].showMenuAt(*place(c, d3))
        settle(0.4)
        done = take(popup(), act)
        check("%s on a page that is not the active one" % name, done and read() == want, read())
        check("... its step is that page's window's", len(pages["P2"].undoActions()) == n2 + 1,
              pages["P2"].undoActions())
        check("... and not the active one's", list(pages["P1"].undoActions()) == n1,
              pages["P1"].undoActions())
    n2 = len(pages["P2"].undoActions())
    pages["P2"].showMenuAt(*place(c, d3))
    settle(0.4)
    gone = d3.Name
    done = take(popup(), DELETE)
    check("Delete there", done and doc.getObject(gone) is None)
    check("... that page's window's step", len(pages["P2"].undoActions()) == n2 + 1
          and list(pages["P1"].undoActions()) == n1,
          (pages["P2"].undoActions(), pages["P1"].undoActions()))


def body():
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    QtCore.QTimer.singleShot(100, boxes)
    doc = FreeCAD.newDocument("ItemMenu")
    src = doc.addObject("Part::Feature", "Shape")
    src.Shape = Part.makeBox(60, 40, 20)
    small = doc.addObject("Part::Feature", "Small")
    small.Shape = Part.makeBox(30, 16, 14)
    p1, p2 = new_page(doc, "P1"), new_page(doc, "P2")
    a = new_view(doc, p1, "ViewA", src, 80, 140)
    b = new_view(doc, p1, "ViewB", src, 80, 60)
    c = new_view(doc, p2, "ViewC", src, 100, 120)
    doc.recompute()
    p1.ViewObject.doubleClicked()
    settle(2)
    p2.ViewObject.doubleClicked()
    settle(2)
    level = lambda bb: abs(bb.YLength) < 1e-6
    upright = lambda bb: abs(bb.XLength) < 1e-6
    d1 = dimension(doc, p1, a, "Wide", edge_at(a, level), 0, 30)
    d2 = dimension(doc, p1, a, "High", edge_at(a, upright), 45, 0)
    d3 = dimension(doc, p2, c, "Other", edge_at(c, level), 0, 30)
    a.makeCosmeticLine(V(24, -10, 0), V(24, 10, 0))
    balloon = doc.addObject("TechDraw::DrawViewBalloon", "Balloon")
    balloon.SourceView = a
    balloon.OriginX, balloon.OriginY = -30, -20
    balloon.Text = "1"
    p1.addView(balloon)
    balloon.X, balloon.Y = -45, -30
    group = doc.addObject("TechDraw::DrawProjGroup", "Group")
    p1.addView(group)
    group.Source = [small]
    group.addProjection("Front")
    group.Anchor.Direction = V(0, -1, 0)
    group.Anchor.XDirection = V(1, 0, 0)
    group.addProjection("Right")
    group.ScaleType = "Custom"
    group.Scale = 1.0
    group.X, group.Y = 180, 140
    doc.recompute()
    settle(3)
    pages = {v.getPage().Name: v
             for v in FreeCADGui.getDocument(doc.Name).mdiViewsOfType("TechDrawGui::MDIViewPage")}
    mw().setActiveWindow(pages["P1"])
    settle(1)
    page_view("P1").fitInView(page_view("P1").scene().itemsBoundingRect(), Qt.KeepAspectRatio)
    settle(1)
    page_view("P1").grab().save(os.path.join(OUT, "page.png"))
    doc.UndoMode = 1
    doc.clearUndos()
    dimensions(doc, a, d1, d2)
    views(doc, a, b, group)
    lines(doc, a, None)
    others(doc, a, balloon, d1)
    other_page(doc, a, d1, c, d3)
    # with a task panel open the selection is the panel's
    mw().setActiveWindow(pages["P1"])
    select((a, "Edge0"))
    FreeCADGui.runCommand("TechDraw_DecorateLine")
    settle(1)
    got = entries(right_click("P1", *place(a, d1)))
    close_menus()
    check("a task panel open: the page's menu alone",
          bool(FreeCADGui.Control.activeDialog()) and len(got) == PAGE_ENTRIES, got)
    FreeCADGui.Control.closeDialog()
    settle(0.5)
    check("no question was asked", S["boxes"] == [], S["boxes"])


def run():
    try:
        body()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        S["done"] = True
        close_menus()
        try:
            FreeCADGui.Control.closeDialog()
        except Exception:
            pass
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
