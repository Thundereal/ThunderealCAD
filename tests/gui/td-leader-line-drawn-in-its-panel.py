"""A leader line is drawn on the page in its panel, and its points are edited there.

Register 1465: that panel asks for the page, the view and the line each time instead
of keeping them. Claims:
  - the command opens the panel; three clicks on the page and OK make a line with its
    points, on the page and at the view;
  - its points put into edit and saved, or given up: the panel stays, and then closes;
  - the same with the line taken off its page while its points are in edit, which
    ended the program before.
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
Qt = QtCore.Qt
Box = QtWidgets.QDialogButtonBox


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def button(name):
    found = Gui.getMainWindow().findChildren(QtWidgets.QPushButton, name)
    return [b for b in found if b.isVisible()][0]


def press(role):
    for box in Gui.getMainWindow().findChildren(Box):
        if box.isVisible() and box.button(role):
            box.button(role).click()
            return True
    return False


def panel():
    return bool(Gui.Control.activeDialog())


def template():
    # a real one: the page has its size from it
    for root, _dirs, files in os.walk(App.getResourceDir() + "Mod/TechDraw/Templates"):
        for name in sorted(files):
            if name.startswith("A4_Landscape") and name.endswith(".svg"):
                return os.path.join(root, name)
    raise RuntimeError("no A4 template")


def steps():
    doc = App.newDocument("Lead")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    page.Template.Template = template()
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    view.Source = [box]
    view.Scale = 4
    page.addView(view)
    doc.recompute()
    yield 300
    page.ViewObject.doubleClicked()
    yield 1500

    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, "View")
    Gui.runCommand("TechDraw_LeaderLine")
    yield 600
    check("the command opens the panel", panel())
    button("pbTracker").click()
    yield 400
    views = Gui.getMainWindow().findChildren(QtWidgets.QGraphicsView)
    port = [v for v in views if v.isVisible() and v.width() > 300][0].viewport()
    for dx, dy in ((0, 0), (40, -40), (90, -40)):
        at = port.rect().center() + QtCore.QPoint(dx, dy)
        # to the window's handle: the desktop's own pointer never moves
        top = port.window()
        QTest.mouseMove(top.windowHandle(), top.mapFromGlobal(port.mapToGlobal(at)))
        yield 100
        QTest.mouseClick(port, Qt.LeftButton, Qt.NoModifier, at)
        # no double click of two
        yield 500
    button("pbTracker").click()
    yield 400
    check("OK pressed", press(Box.Ok))
    yield 600
    made = [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawLeaderLine")]
    check("one line is made, on the page and at the view",
          len(made) == 1 and made[0] in page.Views and made[0].LeaderParent == view,
          [o.Name for o in doc.Objects])
    line = made[0]
    check("with the three points", len(line.WayPoints) == 3, line.WayPoints)
    check("the panel is closed", not panel())

    for dropped in (False, True):
        for saved in (True, False):
            what = "%s%s" % ("off its page, " if dropped else "", "saved" if saved else "given up")
            if line not in page.Views:
                page.addView(line)
                yield 400
            Gui.ActiveDocument.setEdit(line)
            yield 500
            button("pbTracker").click()
            yield 400
            check(what + ": the points are in edit", "Save" in button("pbTracker").text(),
                  button("pbTracker").text())
            if dropped:
                page.removeView(line)
                yield 400
            button("pbTracker" if saved else "pbCancelEdit").click()
            yield 400
            check(what + ": the panel stays", panel())
            check(what + ": pressed", press(Box.Ok if saved else Box.Cancel))
            yield 600
            check(what + ": the panel is closed",
                  not panel() and not Gui.ActiveDocument.getInEdit())
            check(what + ": the points are there", len(line.WayPoints) == 3, line.WayPoints)
    App.closeDocument(doc.Name)
    yield 200


running = steps()


def finish():
    note("DONE")
    QtCore.QTimer.singleShot(200, Gui.getMainWindow().close)


def step():
    try:
        wait = next(running)
    except StopIteration:
        finish()
        return
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
        finish()
        return
    QtCore.QTimer.singleShot(wait, step)


QtCore.QTimer.singleShot(3000, step)
