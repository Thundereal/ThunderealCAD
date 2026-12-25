# SPDX-License-Identifier: LGPL-2.1-or-later
"""The menu of a page's item begins with Insert Dimension where edges or vertices
are picked (register 956).

The user, 2026-12-23: "add a context menu for insert dimension when
edge(s)/vertex(es) is(are) selected", and "just insert the smart dimension
command into menu shall do". The item menu (375) had nothing for a dimension,
and a right click on one of two picked vertices, or on the paper between the
lines, selected the whole view and lost the picks. Claims, each by a right
click as a hand makes it:
  - on a picked edge, on one of two picked vertices, on an edge picked together
    with a vertex, on the paper of the view they are in: Insert Dimension is
    the menu's first entry, with the command's text and icon, and the picks are
    as they were;
  - it starts the dimension tool with the picks: one click places a dimension
    that has exactly them for references, taken back by one undo;
  - on an edge or a vertex that is not picked: it alone is, and the entry is
    there;
  - on a face with no edge or vertex of its view picked (the user, 2026-12-25:
    "right click a face should also include 'insert dimension'"): the face is
    picked, as a click on it does, and Insert Dimension comes first; it makes the
    face's area dimension. On a face that is picked already the same, on one that
    a hatch fills, and on the cut of a section, whose area is the cut's; a click
    on another face then places the dimension, and picks nothing;
  - with whole views selected, a face of one of them: they stay selected, Lock
    Position is for all of them, and Insert Dimension is of that face alone;
  - on the paper between the lines of a wire, which has no face, there is no such
    entry;
  - the view's own entries work from that menu on the view;
  - a finger held on a picked vertex opens the same menu.
GT_RENDERER=1 draws the page with the 3D renderer, else Qt draws it.
"""
import os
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
DIMENSION, LOCK = "TechDraw_Dimension", "TechDraw_ExtensionLockUnlockView"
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


def corner(view, test):
    """the number and the place on the page of a vertex of the part"""
    for i in range(40):
        try:
            p = view.getVertexByIndex(i).Point
        except Exception:
            continue
        if test(p):
            return i, (view.X.Value + p.x, view.Y.Value + p.y)
    return None, None


def picks():
    return sorted("%s.%s" % (s.ObjectName, n) for s in FreeCADGui.Selection.getSelectionEx("", 0)
                  for n in (s.SubElementNames or ("",)))


def dims(doc):
    return [o for o in doc.Objects if o.TypeId == "TechDraw::DrawViewDimension"]


def references(dim):
    return sorted("%s.%s" % (obj.Name, n) for obj, names in dim.References2D
                  for n in (names if isinstance(names, (tuple, list)) else (names,)) if n)


def first_entry(what, menu, want):
    got = entries(menu)
    a = entry(menu, DIMENSION)
    check("%s: Insert Dimension comes first" % what, got[:1] == [DIMENSION], got)
    check("... with the command's text and icon", a is not None and "imension" in a.text()
          and not a.icon().isNull(), a.text() if a else None)
    return check("... the picks as they should be", picks() == want, (picks(), want))


def place_it(what, doc, menu, want, spot):
    """the entry taken, and the click that places what the tool made of the picks"""
    before, n = [d.Name for d in dims(doc)], len(doc.UndoNames)
    if not check("%s: the entry is taken" % what, take(menu, DIMENSION)):
        return
    gv = page_view("P1")
    port, p = gv.viewport(), at(gv, *spot)
    for d in (30, 15, 5, 0):
        QtTest.QTest.mouseMove(port, p + QtCore.QPoint(d, d))
        settle(0.1)
    QtTest.QTest.mouseClick(port, Qt.LeftButton, Qt.NoModifier, p)
    settle(1)
    for _ in range(2):  # the tool goes on for the next one
        QtTest.QTest.keyClick(port, Qt.Key_Escape)
        settle(0.5)
    new = [d for d in dims(doc) if d.Name not in before]
    check("%s: one dimension" % what, len(new) == 1, [d.Name for d in new])
    if new:
        check("... of the picks and nothing else", references(new[0]) == want,
              (new[0].Type, references(new[0]), want))
    check("... one undo step", len(doc.UndoNames) == n + 1,
          list(doc.UndoNames)[:len(doc.UndoNames) - n])
    doc.undo()
    settle(0.7)
    check("... taken back by one undo", [d.Name for d in dims(doc)] == before,
          [d.Name for d in dims(doc)])


def area_of(what, doc, menu, spot, want):
    """the entry taken and the dimension placed: the area it says; taken back"""
    before = [d.Name for d in dims(doc)]
    if not check("%s: the entry is taken" % what, take(menu, DIMENSION)):
        return
    gv = page_view("P1")
    port, p = gv.viewport(), at(gv, *spot)
    for d in (30, 15, 5, 0):
        QtTest.QTest.mouseMove(port, p + QtCore.QPoint(d, d))
        settle(0.1)
    QtTest.QTest.mouseClick(port, Qt.LeftButton, Qt.NoModifier, p)
    settle(1)
    for _ in range(2):
        QtTest.QTest.keyClick(port, Qt.Key_Escape)
        settle(0.5)
    new = [d for d in dims(doc) if d.Name not in before]
    check("... it makes the area dimension of that face", len(new) == 1 and new[0].Type == "Area"
          and abs(new[0].getRawValue() - want) < 1e-3,
          [(d.Type, d.getRawValue(), references(d)) for d in new] + [want])
    if new:
        doc.undo()
        settle(0.7)


def boxes():
    """a question a command asks: said, and answered Yes"""
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        S["boxes"].append(w.text())
        yes = w.button(QtWidgets.QMessageBox.Yes)
        (yes.click if yes else w.reject)()
    if not S["done"]:
        QtCore.QTimer.singleShot(100, boxes)


def body():
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    QtCore.QTimer.singleShot(100, boxes)
    doc = FreeCAD.newDocument("MenuDimension")
    src = doc.addObject("Part::Feature", "Shape")
    src.Shape = Part.makeBox(60, 40, 20)
    p1 = new_page(doc, "P1")
    a = new_view(doc, p1, "ViewA", src, 80, 140)
    b = new_view(doc, p1, "ViewB", src, 180, 140)
    # a section through a block with a hole, and a wire that has no face
    holed = doc.addObject("Part::Feature", "Holed")
    holed.Shape = Part.makeBox(60, 40, 20).cut(Part.makeCylinder(5, 20, V(30, 20, 0)))
    base = new_view(doc, p1, "Base", holed, 80, 70)
    cut = doc.addObject("TechDraw::DrawViewSection", "Cut")
    p1.addView(cut)
    cut.BaseView = base
    cut.Source = base.Source
    cut.Direction = cut.SectionNormal = (0, -1, 0)
    cut.XDirection = (1, 0, 0)
    cut.SectionOrigin = V(30, 20, 10)
    cut.ScaleType = "Custom"
    cut.Scale = 1.0
    cut.X, cut.Y = 180, 70
    bent = doc.addObject("Part::Feature", "Bent")
    bent.Shape = Part.makePolygon([V(0, 0, 0), V(40, 0, 0), V(40, 30, 0)])
    wire = new_view(doc, p1, "Wire", bent, 250, 140)
    filled = new_view(doc, p1, "Filled", src, 250, 70)
    hatch = doc.addObject("TechDraw::DrawHatch", "Hatch")
    hatch.Source = (filled, ["Face0"])
    doc.recompute()
    p1.ViewObject.doubleClicked()
    settle(2.5)
    page_view("P1").fitInView(page_view("P1").scene().itemsBoundingRect(), Qt.KeepAspectRatio)
    settle(1)
    page_view("P1").grab().save(os.path.join(OUT, "page.png"))
    doc.UndoMode = 1
    doc.clearUndos()

    low = edge_at(a, lambda bb: abs(bb.YLength) < 1e-6 and bb.YMin < 0)
    left = edge_at(a, lambda bb: abs(bb.XLength) < 1e-6 and bb.XMin < 0)
    v1, at1 = corner(a, lambda p: p.x < 0 and p.y > 0)
    v2, at2 = corner(a, lambda p: p.x > 0 and p.y > 0)
    if not check("precondition: the view's edges and corners are found",
                 None not in (low, left, v1, v2), (low, left, v1, v2)):
        return
    e_low, e_left = "Edge%d" % low, "Edge%d" % left
    n1, n2 = "Vertex%d" % v1, "Vertex%d" % v2
    A, B = "ViewA.", "ViewB."
    paper = (a.X.Value + 4, a.Y.Value + 6)

    select((a, e_low))
    menu = right_click("P1", *middle(a, low))
    first_entry("a picked edge", menu, [A + e_low])
    check("... then the line's own entries", "LineStyle" in entries(menu), entries(menu))
    if menu is not None:
        menu.grab().save(os.path.join(OUT, "menu-edge.png"))
    place_it("a picked edge", doc, menu, [A + e_low], (80, 105))

    select((a, n1), (a, n2))
    menu = right_click("P1", *at1)
    first_entry("one of two picked vertices", menu, sorted([A + n1, A + n2]))
    place_it("two picked vertices", doc, menu, sorted([A + n1, A + n2]), (80, 175))

    select((a, e_low), (a, n1))
    menu = right_click("P1", *middle(a, low))
    first_entry("an edge picked with a vertex", menu, sorted([A + e_low, A + n1]))
    place_it("an edge and a vertex", doc, menu, sorted([A + e_low, A + n1]), (35, 140))

    select((a, n1), (a, n2))
    menu = right_click("P1", *paper)
    first_entry("the paper of their view", menu, sorted([A + n1, A + n2]))
    place_it("from the paper", doc, menu, sorted([A + n1, A + n2]), (80, 175))

    select((a, e_low))
    menu = right_click("P1", *middle(a, left))
    first_entry("an edge that is not picked", menu, [A + e_left])
    close_menus()
    menu = right_click("P1", *at2)
    first_entry("a vertex that is not picked", menu, [A + n2])
    close_menus()

    select((a, n1), (a, n2))
    menu = right_click("P1", b.X.Value + 4, b.Y.Value + 6)
    first_entry("a face of another view", menu, [B + "Face0"])
    check("... then the view's own entries", LOCK in entries(menu) and "Std_Delete" in entries(menu),
          entries(menu))
    if menu is not None:
        menu.grab().save(os.path.join(OUT, "menu-face.png"))
    place_it("a face of another view", doc, menu, [B + "Face0"], (180, 150))
    select()
    menu = right_click("P1", *paper)
    first_entry("a face, nothing picked", menu, [A + "Face0"])
    area_of("a face, nothing picked", doc, menu, (80, 150), 60 * 40)
    select((a, "Face0"))
    menu = right_click("P1", *paper)
    first_entry("a face that is picked", menu, [A + "Face0"])
    done = take(menu, LOCK)
    check("Lock Position from a face's menu locks the view", done and a.LockPosition
          and not b.LockPosition, (done, a.LockPosition, b.LockPosition))
    a.LockPosition = False
    doc.recompute()

    select(a, b)
    menu = right_click("P1", *paper)
    first_entry("a face of one of two selected views", menu, [A, B])
    area_of("a face of one of two selected views", doc, menu, (80, 150), 60 * 40)
    select(a, b)
    done = take(right_click("P1", *paper), LOCK)
    check("... Lock Position there is for both", done and a.LockPosition and b.LockPosition,
          (done, a.LockPosition, b.LockPosition))
    a.LockPosition = b.LockPosition = False
    doc.recompute()

    select()
    menu = right_click("P1", filled.X.Value + 4, filled.Y.Value + 6)
    first_entry("a face that a hatch fills", menu, ["Filled.Face0"])
    area_of("a face that a hatch fills", doc, menu, (250, 80), 60 * 40)

    select()
    menu = right_click("P1", cut.X.Value + 20, cut.Y.Value + 6)
    got = picks()
    check("the cut of a section: Insert Dimension comes first", entries(menu)[:1] == [DIMENSION],
          entries(menu))
    check("... and a face of the section is picked", len(got) == 1
          and got[0].startswith("Cut.Face") and got[0] != "Cut.Face-1", got)
    # half of the block with a hole in it: 60 x 20 less the hole's 10. Placed by a
    # click on the cut, and by one on the other half of it
    area_of("the cut of a section", doc, menu, (cut.X.Value + 20, cut.Y.Value + 6), 25 * 20)
    select()
    menu = right_click("P1", cut.X.Value + 20, cut.Y.Value + 6)
    area_of("the cut, placed on another face", doc, menu, (cut.X.Value - 20, cut.Y.Value + 4),
            25 * 20)

    select()
    menu = right_click("P1", wire.X.Value + 4, wire.Y.Value + 6)
    check("the paper of a view with no face there: no such entry",
          DIMENSION not in entries(menu) and menu is not None, entries(menu))
    close_menus()

    select((a, n1), (a, n2))
    menu = right_click("P1", *at1)
    done = take(menu, LOCK)
    check("Lock Position from that menu locks the view", done and a.LockPosition
          and not b.LockPosition, (done, a.LockPosition, b.LockPosition))
    a.LockPosition = False
    doc.recompute()

    # a finger's press selects what it is on, as a click does: one vertex
    select((a, n1))
    gv = page_view("P1")
    device = QtTest.QTest.createTouchDevice()
    port, p = gv.viewport(), at(gv, *at1)
    hold = QtWidgets.QApplication.styleHints().mousePressAndHoldInterval() / 1000.0 + 0.4
    QtTest.QTest.touchEvent(port, device).press(0, p, port).commit()
    settle(hold)
    menu = popup()
    first_entry("a finger held on a picked vertex", menu, [A + n1])
    QtTest.QTest.touchEvent(port, device).release(0, p, port).commit()
    settle(0.3)
    close_menus()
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
