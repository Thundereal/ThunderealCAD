# SPDX-License-Identifier: LGPL-2.1-or-later
"""A right or middle click in a view ends a pick's waiting; a drag keeps it.

Register 468, the user: "also, support exit re-attach mode with non-left
mouse button click too, but only if not dragging. Do the same for
PartDesign selection mode". As Esc ends the waiting of a blinking pick
button (369), a right or a middle click in a view now does; pressed and
dragged past the drag distance -- a pan, a rotation -- it keeps waiting.

Claims, by presses, moves and releases through the window:
  - TechDraw, a dimension's Reattach down, on the page: a right press
    dragged and let go keeps it down, no context menu; so does a middle
    one; a right click (no move) takes it up, the references as they were,
    the panel open, no context menu; pressed again, a middle click takes it
    up;
  - PartDesign, a fillet's "Toggle mode" (a dress-up's pick) blinking
    "Selecting", in the 3D view: the same four;
  - with Toggle mode blinking, a right click in the tree opens the tree's
    menu as ever, and Toggle mode goes on blinking;
  - the click watcher is there only while something waits: there with
    Reattach down or Toggle mode blinking, gone after a click ends the
    waiting, gone when the panel is closed with Reattach down (and a right click on the
    page then opens its menu as ever), gone when the document is closed
    with Toggle mode blinking.
"""
import glob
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
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
state = {"done": False, "boxes": [], "menus": []}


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


def watch():
    """a message box is noted and closed; a popup menu is noted and closed"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            state["boxes"].append(w.text())
            w.reject()
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        state["menus"].append(popup.metaObject().className())
        popup.close()


def menus():
    watch()
    found = state["menus"]
    state["menus"] = []
    return found


def at(widget, frac=(0.5, 0.5)):
    r = widget.rect()
    p = QtCore.QPoint(int(r.width() * frac[0]), int(r.height() * frac[1]))
    return mw().mapFromGlobal(widget.mapToGlobal(p))


def click(widget, button, frac=(0.5, 0.5)):
    p = at(widget, frac)
    QtTest.QTest.mouseMove(win(), p)
    settle(0.1)
    QtTest.QTest.mousePress(win(), button, Qt.NoModifier, p)
    settle(0.1)
    QtTest.QTest.mouseRelease(win(), button, Qt.NoModifier, p)
    settle(0.8)


def drag(widget, button, frac=(0.5, 0.5), dx=60, dy=40):
    p = at(widget, frac)
    QtTest.QTest.mouseMove(win(), p)
    settle(0.1)
    QtTest.QTest.mousePress(win(), button, Qt.NoModifier, p)
    settle(0.05)
    steps = 6
    for i in range(1, steps + 1):
        QtTest.QTest.mouseMove(win(), p + QtCore.QPoint(dx * i // steps, dy * i // steps))
        settle(0.05)
    QtTest.QTest.mouseRelease(win(), button, Qt.NoModifier, p + QtCore.QPoint(dx, dy))
    settle(0.8)


def watcher():
    """whether the click watcher is on the application"""
    app = QtWidgets.QApplication.instance()
    return app.findChild(QtCore.QObject, "ClickEndsArmed") is not None


def rows(tag, view, armed, arm, unchanged):
    """the four rows in a view: armed() whether it waits, arm() to make it
    wait, unchanged() whether the references and panel are as they were"""
    for name, button in (("right", Qt.RightButton), ("middle", Qt.MiddleButton)):
        arm()
        before = armed()
        menus()
        drag(view, button)
        seen = menus()
        check("%s: a %s press dragged and let go keeps it waiting, no menu" % (tag, name),
              before and armed() and not seen, (before, armed(), seen))
    for name, button in (("right", Qt.RightButton), ("middle", Qt.MiddleButton)):
        arm()
        before = armed()
        menus()
        on = watcher()
        click(view, button)
        seen = menus()
        check("%s: a %s click ends the waiting, no menu, the rest as it was" % (tag, name),
              before and not armed() and not seen and unchanged(),
              (before, armed(), seen, unchanged()))
        check("%s: the watcher there while waiting, gone after the %s click" % (tag, name),
              on and not watcher(), (on, watcher()))


# -- TechDraw: a dimension's Reattach ---------------------------------------

def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible():
            return v
    return None


def techdraw():
    doc = FreeCAD.newDocument("ClickEndsTD")
    src = doc.addObject("Part::Box", "Box")
    src.Length, src.Width, src.Height = 30, 10, 10
    templates = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                       "Templates", "**", "*A4*Landscape*.svg"), recursive=True)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    if templates:
        tmpl.Template = templates[0]
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [src]
    view.Direction = (0.0, 0.0, 1.0)
    view.X, view.Y = 140, 120
    doc.recompute()
    settle(3)
    page.ViewObject.show()
    settle(2)
    dim = doc.addObject("TechDraw::DrawViewDimension", "D")
    dim.Type = "Distance"
    dim.References2D = [(view, ["Edge0"])]
    page.addView(dim)
    doc.recompute()
    settle(1.5)
    FreeCADGui.Selection.clearSelection()
    dim.ViewObject.doubleClicked()
    settle(2)
    button = None
    for p in mw().findChildren(QtWidgets.QWidget):
        if p.metaObject().className() == "TechDrawGui::TaskDimension":
            button = p.findChild(QtWidgets.QPushButton, "pbReattach")
    gv = page_view()
    if check("TechDraw: the dimension's panel and its Reattach, the page shown",
             button is not None and gv is not None, (button, gv)):
        refs = list(dim.References2D[0][1])

        def arm():
            if not button.isChecked():
                button.click()
                settle(0.6)

        rows("TechDraw Reattach", gv.viewport(), button.isChecked, arm,
             lambda: list(dim.References2D[0][1]) == refs
             and FreeCADGui.Control.activeDialog())

        # the panel closed with Reattach down: the watcher gone, the page's
        # menu as ever
        arm()
        on = button.isChecked() and watcher()
        FreeCADGui.Control.closeDialog()
        settle(1)
        gone = not watcher()
        menus()
        click(gv.viewport(), Qt.RightButton, (0.1, 0.1))
        seen = menus()
        check("TechDraw: the panel closed with Reattach down: the watcher gone, "
              "a right click on the page opens its menu", on and gone and bool(seen),
              (on, gone, seen))
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    settle(1)
    FreeCAD.closeDocument(doc.Name)
    settle(1)


# -- PartDesign: a fillet's Toggle mode -------------------------------------

def texts(widget, seconds=1.2):
    seen = []
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        t = widget.text()
        if not seen or seen[-1] != t:
            seen.append(t)
        time.sleep(0.05)
    return seen


def partdesign():
    doc = FreeCAD.newDocument("ClickEndsPD")
    name = doc.Name
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (box, ["Edge1"])
    fillet.Radius = 1
    doc.recompute()
    gdoc = FreeCADGui.getDocument(doc.Name)
    FreeCADGui.Selection.clearSelection()
    gdoc.setEdit(fillet.Name)
    settle(3)
    # the dress-up's pick: the "Toggle mode" check box (btnAdd is the
    # fillet's segment button)
    add = [b for b in mw().findChildren(QtWidgets.QAbstractButton, "buttonRefAdd")
           if b.isVisible()]
    add = add[0] if add else None
    gl = gdoc.mdiViewsOfType("Gui::View3DInventor")[0].graphicsView().viewport()
    if check("PartDesign: the fillet's panel and its Toggle mode", add is not None, add):
        base = (fillet.Base[0].Name, list(fillet.Base[1]))

        def armed():
            return add.isChecked() and "Selecting" in texts(add)

        def arm():
            if not armed():
                add.click()
                settle(0.5)

        rows("PartDesign fillet Toggle mode", gl, armed, arm,
             lambda: (fillet.Base[0].Name, list(fillet.Base[1])) == base
             and FreeCADGui.Control.activeDialog() and gdoc.getInEdit() is not None)

        # a right click in the tree: its menu as ever, still waiting
        trees = [t for t in mw().findChildren(QtWidgets.QTreeWidget)
                 if t.isVisible() and "TreeWidget" in t.metaObject().className()]
        if check("the tree shown", bool(trees), trees):
            arm()
            before = armed()
            menus()
            click(trees[0].viewport(), Qt.RightButton, (0.3, 0.1))
            seen = menus()
            check("a right click in the tree: its menu opens as ever, "
                  "Toggle mode still waiting",
                  before and bool(seen) and armed(), (before, seen, armed()))

        # the document closed with Toggle mode blinking: the watcher gone
        arm()
        on = armed() and watcher()
        FreeCAD.closeDocument(name)
        settle(1.5)
        check("PartDesign: the document closed with Toggle mode blinking: the watcher gone",
              on and not watcher(), (on, watcher()))
    if name not in FreeCAD.listDocuments():
        return
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    gdoc.resetEdit()
    settle(1)
    FreeCAD.closeDocument(doc.Name)
    settle(1)


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(watch)
    timer.start(300)
    try:
        mw().showNormal()
        mw().setGeometry(QtGui.QGuiApplication.primaryScreen().availableGeometry())
        settle(1.0)
        for f in (techdraw, partdesign):
            try:
                f()
            except Exception:
                note("ABORT %s: %s" % (f.__name__, traceback.format_exc().replace("\n", " | ")))
                try:
                    FreeCADGui.Control.closeDialog()
                except Exception:
                    pass
                settle(1)
        check("no message box", not state["boxes"], state["boxes"])
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        timer.stop()
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
