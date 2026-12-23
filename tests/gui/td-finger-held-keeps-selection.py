"""A finger held on something selected on a page keeps the whole selection for the menu.

Register 969: an item's menu works on everything selected (375, 956), and a finger
opens it by being held. But the finger's press was a mouse's press to the items, and
selected what it was on at once: of three things picked, one was left. Now only a tap
-- the finger let go -- selects; held, it opens the menu as a right click does.

Claims:
  - a tap on a dimension selects it, when the finger lifts and not before;
  - a finger held on one of two selected dimensions opens their menu with both still
    selected, and its first entry changes both, in one step;
  - held on one of two picked vertices, the menu begins with Insert Dimension and both
    are still picked;
  - held on a dimension that is not selected, it selects that one, for its menu;
  - held on empty paper it opens the page's menu, with nothing selected, as a right
    click there does;
  - a tap on empty paper clears the selection;
  - a finger that moves drags what it was put on, from there, as one step.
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
DIMENSION, MORE = "TechDraw_Dimension", "TechDraw_ExtensionIncreaseDecimal"
S = {"done": False}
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


def finger(name):
    gv = page_view(name)
    port = gv.viewport()
    return gv, port, lambda: QtTest.QTest.touchEvent(port, S["device"])


def hold(x, y):
    """a finger put down and kept there: the menu, and what is selected with it open"""
    gv, port, touch = finger("P1")
    p = at(gv, x, y)
    touch().press(0, p, port).commit()
    settle(QtWidgets.QApplication.styleHints().mousePressAndHoldInterval() / 1000.0 + 0.4)
    menu = popup()
    got = picks()
    touch().release(0, p, port).commit()
    settle(0.3)
    return menu, got


def tap(x, y):
    """what is selected with the finger down, and after it is let go"""
    gv, port, touch = finger("P1")
    p = at(gv, x, y)
    touch().press(0, p, port).commit()
    settle(0.15)
    down = picks()
    touch().release(0, p, port).commit()
    settle(0.8)
    return down, picks()


def dimension(doc, page, view, edge, x, y):
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim%d" % edge)
    dim.Type = "Distance"
    dim.References2D = [(view, "Edge%d" % edge)]
    dim.FormatSpec = "%.2f"
    page.addView(dim)
    dim.X, dim.Y = x, y
    return dim


def body():
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    S["device"] = QtTest.QTest.createTouchDevice()
    doc = FreeCAD.newDocument("FingerHold")
    src = doc.addObject("Part::Feature", "Shape")
    src.Shape = Part.makeBox(60, 40, 20)
    p1 = new_page(doc, "P1")
    a = new_view(doc, p1, "ViewA", src, 110, 110)
    doc.recompute()
    p1.ViewObject.doubleClicked()
    settle(2.5)
    low = edge_at(a, lambda bb: abs(bb.YLength) < 1e-6 and bb.YMin < 0)
    left = edge_at(a, lambda bb: abs(bb.XLength) < 1e-6 and bb.XMin < 0)
    v1, at1 = corner(a, lambda p: p.x < 0 and p.y > 0)
    v2, _ = corner(a, lambda p: p.x > 0 and p.y > 0)
    if not check("precondition: the view's edges and corners are found",
                 None not in (low, left, v1, v2), (low, left, v1, v2)):
        return
    d1 = dimension(doc, p1, a, low, 0, -40)
    d2 = dimension(doc, p1, a, left, -50, 0)
    doc.recompute()
    settle(1)
    page_view("P1").fitInView(page_view("P1").scene().itemsBoundingRect(), Qt.KeepAspectRatio)
    settle(1)
    page_view("P1").grab().save(os.path.join(OUT, "page.png"))
    doc.UndoMode = 1
    doc.clearUndos()
    D1, D2 = d1.Name + ".", d2.Name + "."
    n1, n2 = "Vertex%d" % v1, "Vertex%d" % v2
    on1 = (a.X.Value, a.Y.Value - 40)
    on2 = (a.X.Value - 50, a.Y.Value)
    paper = (250, 180)

    select((d1, ""), (d2, ""))
    down, up = tap(*on1)
    check("a tap: nothing is selected or left out before the finger lifts",
          down == sorted([D1, D2]), down)
    check("... then what it was on is, alone", up == [D1], up)

    select((d1, ""), (d2, ""))
    menu, got = hold(*on1)
    check("held on one of two selected dimensions: both are still selected",
          got == sorted([D1, D2]), got)
    check("... and their menu is open", entries(menu)[:1] == [MORE], entries(menu))
    n = len(doc.UndoNames)
    take(menu, MORE)
    settle(0.5)
    check("... its entry changes both, in one step",
          (d1.FormatSpec, d2.FormatSpec, len(doc.UndoNames) - n) == ("%.3f", "%.3f", 1),
          (d1.FormatSpec, d2.FormatSpec, len(doc.UndoNames) - n))
    close_menus()

    select((a, n1), (a, n2))
    menu, got = hold(*at1)
    check("held on one of two picked vertices: both are still picked",
          got == sorted(["ViewA." + n1, "ViewA." + n2]), got)
    check("... and the menu begins with Insert Dimension", entries(menu)[:1] == [DIMENSION],
          entries(menu))
    close_menus()

    select((d1, ""))
    menu, got = hold(*on2)
    check("held on a dimension that is not selected: it is, alone", got == [D2], got)
    check("... and its menu is open", entries(menu)[:1] == [MORE], entries(menu))
    close_menus()

    select((d1, ""))
    menu, got = hold(*paper)
    check("held on empty paper: nothing is selected", got == [], got)
    check("... and the page's menu is open", menu is not None and MORE not in entries(menu),
          entries(menu))
    close_menus()
    select((d1, ""))
    down, up = tap(*paper)
    check("a tap on empty paper clears the selection", up == [], (down, up))

    gv, port, touch = finger("P1")
    p, was, n = at(gv, *on1), (d1.X.Value, d1.Y.Value), len(doc.UndoNames)
    touch().press(0, p, port).commit()
    settle(0.1)
    for i in range(1, 9):
        touch().move(0, p + QtCore.QPoint(5 * i, 0), port).commit()
        settle(0.05)
    touch().release(0, p + QtCore.QPoint(40, 0), port).commit()
    settle(0.8)
    check("a finger that moves drags the dimension", d1.X.Value > was[0] + 1, (was, d1.X.Value))
    check("... as one step", len(doc.UndoNames) == n + 1, list(doc.UndoNames)[:3])
    check("... and no menu opens", popup() is None)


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
