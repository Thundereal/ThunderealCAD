"""The sketch's grid, and its automatic spacing, are one switch for every sketch (1636).

Each sketch had its own, stored in the document, and the setting was read when one was made and
never again: switched off in the preferences, the grid stayed. The distance of its lines is
still the sketch's own, as points snap to them.

Claims:
  - switched in the settings, the grid goes and comes in the sketch in edit of each of two
    documents; the entry taken away, as a reset does, is a change to the default;
  - the tool bar's button switches the setting, so both, and writes nothing into a document: no
    step to undo, not changed;
  - the box in the button's menu does the same with the automatic spacing;
  - a sketch stored with its own switched off shows the grid all the same, and the distance
    each sketch has is kept;
  - the two entries are still there for other versions, but not listed, and that is not
    written into the file.
"""
import os
import re
import tempfile
import time
import traceback
import zipfile

import FreeCAD as App
import FreeCADGui as Gui
import Part
from pivy import coin
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
GRID = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Sketcher/General")


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def settle(ms):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def grid(doc):
    """the grid node in the document's view, None when there is none"""
    view = Gui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")[0]
    for root in (view.getSceneGraph(), view.getAuxSceneGraph()):
        if root is None:
            continue
        search = coin.SoSearchAction()
        search.setType(coin.SoType.fromName("SoFCGrid"))
        search.setSearchingAll(True)
        search.setInterest(coin.SoSearchAction.FIRST)
        search.apply(root)
        if search.getPath():
            return search.getPath().getTail()
    return None


def field(doc, name):
    node = grid(doc)
    return None if node is None else float(node.getField(name).get().getString().replace(
        "TRUE", "1").replace("FALSE", "0"))


def shown(docs):
    settle(400)
    return [grid(d) is not None for d in docs]


def edited(name, spacing, own):
    """a document with a sketch in edit, whose own switches say `own`"""
    doc = App.newDocument(name)
    doc.UndoMode = 1
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(30, 20, 0)))
    sketch.ViewObject.GridSize = spacing
    sketch.ViewObject.ShowGrid = own
    sketch.ViewObject.GridAuto = own
    doc.recompute()
    Gui.getDocument(doc.Name).setEdit(sketch)
    settle(700)
    return doc


def listed(sketch):
    """the names the property view shows for the sketch"""
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(sketch)
    settle(900)
    names = set()

    def walk(model, parent):
        for row in range(model.rowCount(parent)):
            index = model.index(row, 0, parent)
            names.add(str(index.data()).replace(" ", ""))
            walk(model, index)

    for view in Gui.getMainWindow().findChildren(QtWidgets.QTreeView):
        if view.metaObject().className() == "Gui::PropertyEditor::PropertyEditor":
            walk(view.model(), QtCore.QModelIndex())
    return names


def menu_box():
    """the menu's box for the automatic spacing, by its button in the tool bar"""
    button = next(b for bar in Gui.getMainWindow().findChildren(QtWidgets.QToolBar)
                  for a in bar.actions() if a.objectName() == "Sketcher_Grid"
                  for b in [bar.widgetForAction(a)] if b and b.menu())
    found = []

    def look():
        menu = button.menu()
        found.extend(w for w in menu.findChildren(QtWidgets.QCheckBox) if w.isVisible())
        if found:
            found.append(found[0].isChecked())
            QTest.mouseClick(found[0], QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                             QtCore.QPoint(8, found[0].height() // 2))
        QtCore.QTimer.singleShot(200, menu.close)

    QtCore.QTimer.singleShot(600, look)
    button.showMenu()
    settle(500)
    return found[1] if found else None


def run():
    GRID.SetBool("ShowGrid", True)
    GRID.SetBool("GridAuto", True)
    docs = [edited("GridOne", 10, True), edited("GridTwo", 2.5, False)]
    check("both sketches in edit have the grid, one stored with its own switched off too",
          shown(docs) == [True, True], shown(docs))
    check("both are spaced automatically", [field(d, "autoLevels") for d in docs] == [1, 1],
          [field(d, "autoLevels") for d in docs])
    check("and each has its own distance", [field(d, "spacing") for d in docs] == [10, 2.5],
          [field(d, "spacing") for d in docs])

    GRID.SetBool("ShowGrid", False)
    check("switched off in the settings, it is gone from both", shown(docs) == [False, False],
          shown(docs))
    GRID.RemBool("ShowGrid")
    check("the entry taken away is the default again: shown", shown(docs) == [True, True],
          shown(docs))

    steps = [d.UndoCount for d in docs]
    folder = tempfile.mkdtemp(dir=os.environ["GT_OUT"])
    for d in docs:
        d.saveAs(os.path.join(folder, d.Name + ".FCStd"))
    check("saved, neither document is changed",
          not any(Gui.getDocument(d.Name).Modified for d in docs))
    own = [(d.Sketch.ViewObject.ShowGrid, d.Sketch.ViewObject.GridAuto) for d in docs]
    Gui.runCommand("Sketcher_Grid")
    check("the button switches the setting", GRID.GetBool("ShowGrid", True) is False)
    check("and with it both sketches", shown(docs) == [False, False], shown(docs))
    Gui.runCommand("Sketcher_Grid")
    check("... back as well", shown(docs) == [True, True] and GRID.GetBool("ShowGrid", False))

    was = menu_box()
    check("the menu's box shows the automatic spacing on", was is True, was)
    check("and switches the setting", GRID.GetBool("GridAuto", True) is False)
    check("and both sketches", [field(d, "autoLevels") for d in docs] == [0, 0],
          [field(d, "autoLevels") for d in docs])
    check("nothing of it is a step to undo", [d.UndoCount for d in docs] == steps,
          [d.UndoCount for d in docs])
    check("or a change of a document", not any(Gui.getDocument(d.Name).Modified for d in docs))
    check("or of the sketches' own entries", own == [
        (d.Sketch.ViewObject.ShowGrid, d.Sketch.ViewObject.GridAuto) for d in docs])

    for d in docs:
        Gui.getDocument(d.Name).resetEdit()
        settle(300)
    names = listed(docs[0].Sketch)
    check("the property view lists the distance and not the two switches",
          "GridSize" in names and not names & {"ShowGrid", "GridAuto"},
          sorted(n for n in names if "Grid" in n))
    docs[1].save()
    with zipfile.ZipFile(docs[1].FileName) as z:
        text = z.read("GuiDocument.xml").decode("utf-8", "replace")
    tags = re.findall(r'<Property name="(?:ShowGrid|GridAuto)"[^>]*>', text)
    check("the file has both entries, without a mark that they are hidden",
          len(tags) == 2 and not any("status" in t for t in tags), tags)


def main():
    try:
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
