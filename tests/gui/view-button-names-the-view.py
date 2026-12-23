"""The view cell's menu button says what the cell shows while the cursor is on it.

Register 962: "think of a way to let user find out easily which page is shown in the
view", then "only when mouse over the menu button, the button expand with the page
label".

Claims, for a cell with a 3D view, one with a TechDraw page, and the same one with a
spreadsheet after it:
  - at rest the button is its small square, and says nothing;
  - with the cursor on it, it is wider, stays in its corner and within the cell, and
    says "3D view", the page's label, the spreadsheet's label;
  - the page given another label meanwhile, it says that one;
  - a label longer than the cell is cut short with an ellipsis and stays clear of the
    zone in the cell's other corner;
  - a click on the name, away from the three lines, opens the cell's menu;
  - with the cursor gone it is the small square again;
  - its tool tip says what a click does.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
OPEN_VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
Qt = QtCore.Qt
KINDS = {"Gui::View3DInventor": "3D", "SpreadsheetGui::SheetView": "sheet",
         "TechDrawGui::MDIViewPage": "page"}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec_()


def buttons():
    """kind of the view -> the menu button of its cell"""
    res = {}
    for button in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget, "ViewAreaMenuButton"):
        cell = button.parentWidget()
        if not cell.isVisible():
            continue
        for w in cell.findChildren(QtWidgets.QMainWindow):
            if w.metaObject().className() in KINDS:
                res[KINDS[w.metaObject().className()]] = button
    return res


def hover(button, on):
    pos = QtCore.QPointF(4, 4)
    if on:
        event = QtGui.QEnterEvent(pos, pos, QtCore.QPointF(button.mapToGlobal(QtCore.QPoint(4, 4))))
    else:
        event = QtCore.QEvent(QtCore.QEvent.Leave)
    QtWidgets.QApplication.sendEvent(button, event)
    settle(50)


def says(button):
    return button.property("shownLabel") or ""


def click_opens_menu(button, pos):
    """The entries of the menu a click at pos opens, dismissed again"""
    seen = []

    def look():
        menu = QtWidgets.QApplication.activePopupWidget()
        if isinstance(menu, QtWidgets.QMenu):
            seen.extend(a.text() for a in menu.actions() if not a.isSeparator())
            menu.close()

    QtCore.QTimer.singleShot(400, look)
    for what, held in ((QtCore.QEvent.MouseButtonPress, Qt.LeftButton),
                       (QtCore.QEvent.MouseButtonRelease, Qt.NoButton)):
        QtWidgets.QApplication.sendEvent(button, QtGui.QMouseEvent(
            what, QtCore.QPointF(pos), QtCore.QPointF(button.mapToGlobal(pos)),
            Qt.LeftButton, held, Qt.NoModifier))
    settle(100)
    return seen


def scenario():
    doc = FreeCAD.newDocument("ButtonNames")
    doc.addObject("Part::Box", "Box")
    sheet = doc.addObject("Spreadsheet::Sheet", "Numbers")
    sheet.Label = "Cut list"
    page = doc.addObject("TechDraw::DrawPage", "Drawing")
    page.Label = "Front plate"
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    doc.recompute()
    gui = FreeCADGui.getDocument(doc.Name)
    gui.getObject("Drawing").show()
    settle(800)
    for kind, label in (("3D", "3D view"), ("page", "Front plate"), ("sheet", "Cut list")):
        if kind == "sheet":
            # it opens in the page's cell, in the page's place
            gui.getObject("Numbers").doubleClicked()
            settle(800)
        found = buttons()
        if not check(f"{kind}: is shown in a cell", kind in found, sorted(found)):
            continue
        button = found[kind]
        rest = button.geometry()
        check(f"{kind}: at rest the button is small and says nothing",
              rest.width() <= 20 and not says(button), (rest, says(button)))
        hover(button, True)
        wide = button.geometry()
        check(f"{kind}: with the cursor on it, it says what the cell shows",
              says(button) == label, says(button))
        check(f"{kind}: ... as wide as the name takes", wide.width()
              >= button.fontMetrics().horizontalAdvance(label) + rest.width(), (rest, wide))
        check(f"{kind}: ... in its corner still, within the cell",
              wide.topLeft() == rest.topLeft()
              and button.parentWidget().rect().contains(wide), (rest, wide))
        button.window().grab(QtCore.QRect(
            button.parentWidget().mapTo(button.window(), QtCore.QPoint(0, 0)),
            QtCore.QSize(260, 60))).save(os.path.join(OUT, f"button-{kind}.png"))
        if kind != "3D":
            entries = click_opens_menu(button, QtCore.QPoint(wide.width() - 6, wide.height() // 2))
            check(f"{kind}: a click on the name opens the cell's menu", label in entries, entries)
            hover(button, True)
        if kind == "page":
            page.Label = "Back plate"
            settle()
            check("page: renamed, it says the new label", says(button) == "Back plate", says(button))
            page.Label = "A page with a label that has no end " * 8
            settle()
            wide = button.geometry()
            zones = [w.geometry() for w in button.parentWidget().children()
                     if w.metaObject().className() == "Gui::ViewAreaZone" and w.isVisible()]
            check("page: a label too long is cut short, clear of the corner zones",
                  says(button).startswith("A page") and says(button) != page.Label
                  and button.parentWidget().rect().contains(wide)
                  and len(zones) == 2 and not any(z.intersects(wide) for z in zones),
                  (says(button), wide, zones))
            page.Label = "Front plate"
            settle()
        hover(button, False)
        check(f"{kind}: with the cursor gone it is as it was",
              button.geometry() == rest and not says(button), (rest, button.geometry()))
        tip = button.toolTip().replace("\n", " ")
        check(f"{kind}: the tool tip says what a click does",
              tip == "Click to choose what this view shows, or to split, maximize or close it.", tip)


def run():
    try:
        import TechDrawGui  # noqa: F401
        import SpreadsheetGui  # noqa: F401
        OPEN_VIEW.SetInt("MinimumCellSize", 200)
        scenario()
    except Exception:
        note("FAIL ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        OPEN_VIEW.RemInt("MinimumCellSize")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
