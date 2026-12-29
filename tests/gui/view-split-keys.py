"""Splitting, closing and maximizing a view by the keyboard, and the keys told.

Register 964: "make those two handles into commands so user can assign shortcuts. add
tooltips to the command. suggest default shortcuts for the two handles actions."
V, then an arrow: a new view on that side; V, X: close; V, M: maximize and back.

The keys go to the main window's QWindow, the way the system's do: past the shortcut
map first, to the focus widget after.

Claims:
  - with the keyboard in a 3D view, and with it in a TechDraw page, V and each arrow
    make a second cell on the arrow's side, of the view there was; V, X closes the
    active one, V, M gives it all the room, and again brings the other back;
  - in both an arrow by itself splits nothing, and the page still scrolls by it;
  - in a sketch being edited, V, Right splits the view and constrains nothing; V by
    itself still constrains the picked line vertical;
  - in a spreadsheet the typed V starts a cell's text, as ever; the commands work
    there (Std_ViewSplitRight and the others are active, and split);
  - the tool tips of the corner handles, the border and the menu button, and the
    cell's menu, tell the keys in force: the user's own once they are changed, and also
    once the pointer was over the model (1414: Gui::ToolTip's filter, there from the first
    preselection on, answered for them without the keys);
  - each command's tool tip tells the handle that does the same.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
OPEN_VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
SHORTCUT = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Shortcut")
Qt = QtCore.Qt
KINDS = {"Gui::View3DInventor": "3D", "SpreadsheetGui::SheetView": "sheet",
         "TechDrawGui::MDIViewPage": "page"}
ARROWS = {"right": Qt.Key_Right, "left": Qt.Key_Left, "below": Qt.Key_Down, "above": Qt.Key_Up}


# the wrappers handed out: one let go takes those of its children along
KEEP = []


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


def keys(*pressed):
    window = FreeCADGui.getMainWindow().windowHandle()
    for key in pressed:
        QtTest.QTest.keyClick(window, key)
        settle(60)
    settle(700)


def cells():
    """(menu button, view, kind, place on screen) of the cells"""
    res = []
    for button in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget, "ViewAreaMenuButton"):
        cell = button.parentWidget()
        KEEP.extend((button, cell))
        if not cell.isVisible():
            continue
        for w in cell.findChildren(QtWidgets.QMainWindow):
            KEEP.append(w)
            if w.metaObject().className() in KINDS:
                place = QtCore.QRect(cell.mapToGlobal(QtCore.QPoint(0, 0)), cell.size())
                res.append((button, w, KINDS[w.metaObject().className()], place))
                break
    return res


def side_of(old, new):
    if new.left() >= old.right():
        return "right"
    if new.right() <= old.left():
        return "left"
    if new.top() >= old.bottom():
        return "below"
    return "above"


def type_into(view):
    """The keyboard into the view, as a click in it gives it"""
    FreeCADGui.getMainWindow().activateWindow()
    for w in view.findChildren(QtWidgets.QAbstractScrollArea) + [view]:
        KEEP.append(w)
        if w.focusPolicy() & Qt.ClickFocus and w.isVisible():
            w.setFocus(Qt.MouseFocusReason)
            break
    settle(200)
    focus = QtWidgets.QApplication.focusWidget()
    return focus is not None and (focus is view or view.isAncestorOf(focus))


def split_by_keys(what):
    start = cells()
    if not check(f"{what}: one cell to start from", len(start) == 1, len(start)):
        return
    view = start[0][1]
    if not check(f"{what}: the keyboard is in the view", type_into(view),
                 QtWidgets.QApplication.focusWidget()):
        return
    for side, key in ARROWS.items():
        keys(key)
        check(f"{what}: the arrow {side} by itself splits nothing", len(cells()) == 1, len(cells()))
        keys(Qt.Key_V, key)
        now = cells()
        if not check(f"{what}: V and the arrow split the view ({side})", len(now) == 2, len(now)):
            continue
        old = [c for c in now if c[1] is view]
        new = [c for c in now if c[1] is not view]
        check(f"{what}: ... with the new view {side}",
              len(old) == 1 and side_of(old[0][3], new[0][3]) == side,
              [c[3] for c in now])
        if side == "right":
            type_into(view)
            keys(Qt.Key_V, Qt.Key_M)
            check(f"{what}: V, M gives this view all the room",
                  [c[1] for c in cells()] == [view], [c[2] for c in cells()])
            keys(Qt.Key_V, Qt.Key_M)
            check(f"{what}: ... and again brings the other back", len(cells()) == 2, len(cells()))
        type_into(new[0][1])
        keys(Qt.Key_V, Qt.Key_X)
        left = cells()
        check(f"{what}: V, X closes the view the keyboard is in",
              [c[1] for c in left] == [view], [c[2] for c in left])
        type_into(view)


def three_d():
    doc = FreeCAD.newDocument("Keys3D")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    settle(600)
    split_by_keys("3D view")


def drawing_page():
    doc = FreeCAD.newDocument("KeysPage")
    page = doc.addObject("TechDraw::DrawPage", "Drawing")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    doc.recompute()
    FreeCADGui.getDocument(doc.Name).getObject("Drawing").show()
    settle(800)
    # the page alone in the area: the 3D view beside it closed
    for _, view, kind, _ in cells():
        if kind == "3D" and len(cells()) > 1:
            type_into(view)
            FreeCADGui.runCommand("Std_ViewSplitClose")
            settle(500)
    here = [c for c in cells() if c[2] == "page"]
    if not check("page: the drawing page is shown", len(here) == 1, [c[2] for c in cells()]):
        return
    graphics = [w for w in here[0][1].findChildren(QtWidgets.QGraphicsView) if w.isVisible()][0]
    type_into(here[0][1])
    before = graphics.mapToScene(QtCore.QPoint(0, 0))
    keys(Qt.Key_Right)
    after = graphics.mapToScene(QtCore.QPoint(0, 0))
    check("page: an arrow by itself still scrolls the page", before != after, (before, after))
    split_by_keys("page")


def sketch():
    doc = FreeCAD.newDocument("KeysSketch")
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    sk.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(3, 20, 0)), False)
    doc.recompute()
    FreeCADGui.activateWorkbench("SketcherWorkbench")
    FreeCADGui.getDocument(doc.Name).setEdit("Sketch")
    settle(1500)
    view = cells()[0][1]
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Sketch", "Edge1")
    settle()
    type_into(view)
    keys(Qt.Key_V, Qt.Key_Right)
    settle(1500)
    check("sketch: V, Right splits the view", len(cells()) == 2, len(cells()))
    check("sketch: ... and constrains nothing", sk.ConstraintCount == 0, sk.ConstraintCount)
    type_into(view)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Sketch", "Edge1")
    settle()
    keys(Qt.Key_V)
    settle(2000)
    check("sketch: V by itself still constrains the line vertical",
          [c.Type for c in sk.Constraints] == ["Vertical"], [c.Type for c in sk.Constraints])
    FreeCADGui.getDocument(doc.Name).resetEdit()
    settle()


def spreadsheet():
    doc = FreeCAD.newDocument("KeysSheet")
    doc.addObject("Spreadsheet::Sheet", "Numbers")
    doc.recompute()
    FreeCADGui.getDocument(doc.Name).getObject("Numbers").doubleClicked()
    settle(800)
    here = [c for c in cells() if c[2] == "sheet"]
    if not check("sheet: the spreadsheet is shown", len(here) == 1, [c[2] for c in cells()]):
        return
    view = here[0][1]
    table = view.findChildren(QtWidgets.QTableView)[0]
    table.setFocus(Qt.MouseFocusReason)
    table.setCurrentIndex(table.model().index(0, 0))
    settle()
    count = len(cells())
    check("sheet: the keyboard is in the table", table.hasFocus(),
          QtWidgets.QApplication.focusWidget())
    keys(Qt.Key_V, Qt.Key_Right, Qt.Key_Return)
    typed = {name: doc.Numbers.getContents(name) for name in doc.Numbers.getNonEmptyCells()}
    check("sheet: the typed V, and an arrow after it, go into the cell and split nothing",
          len(cells()) == count and typed == {"A1": "v"}, (len(cells()), typed))
    table.setFocus(Qt.MouseFocusReason)
    settle()
    for name in ("Right", "Left", "Down", "Up"):
        check(f"sheet: Std_ViewSplit{name} can be used",
              FreeCADGui.Command.get(f"Std_ViewSplit{name}").isActive())
    place = here[0][3]
    FreeCADGui.runCommand("Std_ViewSplitUp")
    settle(600)
    now = cells()
    check("sheet: Std_ViewSplitUp splits it", len(now) == count + 1, [c[2] for c in now])
    mine = [c[3] for c in now if c[1] is view]
    check("sheet: ... with the new view above",
          mine and mine[0].top() > place.top() and mine[0].bottom() == place.bottom(),
          (place, mine))


def tip_of(widget):
    QtWidgets.QToolTip.hideText()
    settle(500)
    pos = widget.rect().center()
    QtWidgets.QApplication.sendEvent(widget, QtGui.QHelpEvent(
        QtCore.QEvent.ToolTip, pos, widget.mapToGlobal(pos)))
    settle(100)
    return QtWidgets.QToolTip.text() if QtWidgets.QToolTip.isVisible() else ""


def menu_of(button):
    seen = []

    def look():
        menu = QtWidgets.QApplication.activePopupWidget()
        if isinstance(menu, QtWidgets.QMenu):
            seen.extend(a.text() for a in menu.actions() if not a.isSeparator())
            menu.close()

    QtCore.QTimer.singleShot(400, look)
    QtTest.QTest.mouseClick(button, Qt.LeftButton)
    settle(100)
    return seen


def told():
    doc = FreeCAD.newDocument("KeysTold")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    settle()
    FreeCADGui.runCommand("Std_ViewSplitRight")
    settle(600)
    mw = FreeCADGui.getMainWindow()

    def zones():
        return [w for w in cells()[0][0].parentWidget().children()
                if w.metaObject().className() == "Gui::ViewAreaZone"]

    def tips():
        res = {("top" if z.y() < z.parentWidget().height() // 2 else "bottom"): tip_of(z)
               for z in zones()}
        border = [w for w in mw.findChildren(QtWidgets.QSplitterHandle) if w.isVisible()
                  and w.parentWidget().metaObject().className() == "Gui::ViewAreaSplitter"][0]
        res["border"] = tip_of(border)
        res["button"] = tip_of(cells()[0][0])
        return res

    def written(key):
        """The key as this system writes it: signs on macOS"""
        return QtGui.QKeySequence(key).toString(QtGui.QKeySequence.NativeText)

    def holds(tip, *pairs):
        return all(f"{name}: {written(key)}" in tip.split("\n") for name, key in pairs)

    seen = tips()
    check("told: the top right corner's tip has its keys",
          holds(seen["top"], ("Split view right", "V, Right"), ("Split view up", "V, Up"),
                ("Close view", "V, X")), seen["top"])
    check("told: ... the bottom left corner's",
          holds(seen["bottom"], ("Split view left", "V, Left"), ("Split view down", "V, Down"),
                ("Close view", "V, X")), seen["bottom"])
    check("told: ... the border's", holds(seen["border"], ("Close view", "V, X")),
          seen["border"])
    check("told: ... the button's",
          holds(seen["button"], ("Split view right", "V, Right"),
                ("Maximize view", "V, M")), seen["button"])
    FreeCADGui.Selection.setPreselection(doc.Box, "Face1")
    settle()
    FreeCADGui.Selection.clearPreselection()
    settle()
    after = tips()
    for where, tip in seen.items():
        check("told: ... the same once the pointer was over the model: " + where,
              after[where] == tip, after[where])
    entries = menu_of(cells()[0][0])
    check("told: the cell's menu has them beside the entries",
          {f"{name}\t{written(key)}" for name, key in (
              ("Split horizontal", "V, Right"), ("Split vertical", "V, Down"),
              ("Maximize view", "V, M"), ("Close view", "V, X"))} <= set(entries), entries)
    SHORTCUT.SetString("Std_ViewSplitRight", "Ctrl+Alt+J")
    settle()
    seen = tips()
    check("told: a key of the user's own is told instead",
          holds(seen["top"], ("Split view right", "Ctrl+Alt+J"), ("Split view up", "V, Up")),
          seen["top"])
    entries = menu_of(cells()[0][0])
    check("told: ... in the menu too", "Split horizontal\t" + written("Ctrl+Alt+J") in entries, entries)
    SHORTCUT.RemString("Std_ViewSplitRight")
    settle()
    for name, where, how in (("Right", "on the right", "top right corner to the left"),
                             ("Left", "on the left", "bottom left corner to the right"),
                             ("Down", "below", "bottom left corner up"),
                             ("Up", "above", "top right corner down")):
        tip = FreeCADGui.Command.get(f"Std_ViewSplit{name}").getInfo()["toolTip"]
        tip = tip.replace("\n", " ")
        check(f"told: Std_ViewSplit{name}'s tip tells the side and the handle",
              f"with the new view {where}." in tip and f"the view's {how}." in tip, tip)


def run():
    try:
        import TechDrawGui  # noqa: F401
        import SpreadsheetGui  # noqa: F401
        OPEN_VIEW.SetInt("MinimumCellSize", 100)
        for part in (three_d, drawing_page, sketch, spreadsheet, told):
            try:
                part()
            except Exception:
                note(f"FAIL ABORT {part.__name__} " + traceback.format_exc().replace("\n", " | "))
            for name in list(FreeCAD.listDocuments()):
                FreeCAD.closeDocument(name)
            settle()
    finally:
        OPEN_VIEW.RemInt("MinimumCellSize")
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
