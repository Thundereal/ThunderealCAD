"""An edit in another document is marked, and what it refuses offers the way to it (register 1123).

The user, 2026-12-25: "there is no obvious hint on what's blocking the
deletion". Agreed with them: a pencil on the document's tab and on its line in
the tree, and a refusal that stays until closed, names who and where, and has
"Go there" and "Finish that edit".

A sketch in edit in the first document, the second one in front; an object of
the second that the sketch reads. Claims:
  - the first document's tab and its line in the tree have another icon than
    before, the second's have not; the line's tool tip names the sketch;
  - a click on that line's icon brings the first document to the front;
  - Delete of the object the sketch reads: refused, with a box that names the
    sketch and its document, is not modal and is there four seconds later;
  - asked for again: one box still;
  - "Go there" closes it, the first document in front, the sketch in edit;
  - "Finish that edit": the sketch is out of edit, the second document in front;
    the icons are the ones from before;
  - with a panel that does not take OK: still in edit, and its document in
    front;
  - Delete refused in the document of the edit itself: no box.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def main_window():
    return FreeCADGui.getMainWindow()


def gui(doc):
    return FreeCADGui.getDocument(doc.Name)


def view_of(doc):
    return gui(doc).mdiViewsOfType("Gui::View3DInventor")[0]


def front(doc):
    main_window().setActiveWindow(view_of(doc))
    FreeCAD.setActiveDocument(doc.Name)
    settle(0.5)


def in_front():
    return FreeCADGui.activeDocument().Document.Name


def tab_icon(doc):
    area = main_window().findChild(QtWidgets.QMdiArea)
    for w in area.subWindowList():
        if w.windowTitle().startswith(doc.Label):
            return w.windowIcon().pixmap(32, 32).toImage()
    return None


def tree_line(doc):
    """The document's line, under the application's, as an index: PySide lets go
    of a QTreeWidgetItem that belongs to the tree"""
    for tree in main_window().findChildren(QtWidgets.QTreeWidget):
        if not tree.isVisible():
            continue
        model = tree.model()
        for i in range(model.rowCount()):
            top = model.index(i, 0)
            for k in range(model.rowCount(top)):
                index = model.index(k, 0, top)
                if str(index.data()).startswith(doc.Label):
                    return tree, index
    return None, None


def line_icon(doc):
    _tree, index = tree_line(doc)
    return index.data(QtCore.Qt.DecorationRole).pixmap(32, 32).toImage() if index else None


def line_tip(doc):
    return str(tree_line(doc)[1].data(QtCore.Qt.ToolTipRole))


def click_icon(doc):
    tree, index = tree_line(doc)
    rect = tree.visualRect(index)
    at = QtCore.QPointF(rect.left() + 6, rect.center().y())
    glob = QtCore.QPointF(tree.viewport().mapToGlobal(at.toPoint()))
    for kind, buttons in ((QtCore.QEvent.MouseButtonPress, QtCore.Qt.LeftButton),
                          (QtCore.QEvent.MouseButtonRelease, QtCore.Qt.NoButton)):
        QtWidgets.QApplication.sendEvent(tree.viewport(), QtGui.QMouseEvent(
            kind, at, glob, QtCore.Qt.LeftButton, buttons, QtCore.Qt.NoModifier))
    settle(0.6)


def boxes():
    return [w for w in QtWidgets.QApplication.topLevelWidgets()
            if w.objectName() == "EditInTheWay" and w.isVisible()]


def button(text):
    found = [b for b in boxes()[0].buttons() if b.text().replace("&", "") == text] \
        if boxes() else []
    return found[0] if found else None


def delete(obj):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(obj.Document.Name, obj.Name)
    settle(0.3)
    FreeCADGui.runCommand("Std_Delete", 0)
    settle(0.6)


class Stubborn:
    """A panel that does not take OK"""

    def __init__(self):
        self.form = QtWidgets.QLabel("no")

    def accept(self):
        return False

    def reject(self):
        FreeCADGui.ActiveDocument.resetEdit()
        return True


class StubbornProvider:
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        pass

    def setEdit(self, _vobj, _mode=0):
        FreeCADGui.Control.showDialog(Stubborn())
        return True

    def unsetEdit(self, _vobj, _mode=0):
        FreeCADGui.Control.closeDialog()
        return True


def claims(A, B, sk):
    def in_edit(obj=sk):
        vp = gui(A).getInEdit()
        return vp is not None and vp.Object == obj

    front(B)
    before = tab_icon(A), tab_icon(B), line_icon(A), line_icon(B)
    if not check("the tabs and the lines are found", None not in before,
                 [i is not None for i in before]):
        return
    front(A)
    gui(A).setEdit(sk)
    settle(0.8)
    front(B)
    now = tab_icon(A), tab_icon(B), line_icon(A), line_icon(B)
    check("the edit's document is marked on its tab and in the tree, the other is not",
          [x != y for x, y in zip(before, now)] == [True, False, True, False],
          [x != y for x, y in zip(before, now)])
    # Seen, not only different: an icon as the tab shows it, 16 pixels, with
    # enough of the colour the theme gives a row in edit
    small = tree_line(A)[1].data(QtCore.Qt.DecorationRole).pixmap(16, 16).toImage()
    packed = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/TreeView").GetUnsigned(
        "TreeEditColor", 0x929200FF)
    hue = QtGui.QColor(packed >> 24, packed >> 16 & 255, packed >> 8 & 255).hsvHue()
    pixels = [small.pixelColor(x, y) for x in range(small.width()) for y in range(small.height())]
    of_it = sum(1 for c in pixels if c.alpha() > 200 and c.hsvSaturation() > 120
                and abs(c.hsvHue() - hue) < 15)
    check("... with a mark that is seen at 16 pixels", of_it >= 0.12 * len(pixels),
          (of_it, len(pixels), hue))
    check("the line's tool tip names what is in edit",
          "Outline" in line_tip(A), line_tip(A))
    main_window().grab().save(os.path.join(OUT, "marked.png"))
    click_icon(A)
    check("a click on the line's icon goes there", in_front() == A.Name, in_front())
    front(B)

    delete(B.Read)
    if not check("a refused Delete shows a box, which names the edit and its document",
                 B.getObject("Read") is not None and len(boxes()) == 1
                 and "Outline" in boxes()[0].text() and A.Label in boxes()[0].text(),
                 [w.text() for w in boxes()]):
        return
    settle(4)
    check("... it is not modal and it stays", len(boxes()) == 1 and not boxes()[0].isModal())
    boxes()[0].grab().save(os.path.join(OUT, "box.png"))
    delete(B.Read)
    check("... asked for again, there is one", len(boxes()) == 1, len(boxes()))
    button("Go there").click()
    settle(0.6)
    check("Go there: the box goes, the edit's document is in front, the sketch in edit",
          not boxes() and in_front() == A.Name and in_edit(), (len(boxes()), in_front()))
    front(B)
    delete(B.Read)
    button("Finish that edit").click()
    settle(1)
    check("Finish that edit: out of edit, and back in the document one was in",
          not in_edit() and in_front() == B.Name and not boxes(), (in_edit(), in_front()))
    now = tab_icon(A), tab_icon(B), line_icon(A), line_icon(B)
    check("... and the marks are gone", before == now, [x == y for x, y in zip(before, now)])

    front(A)
    gui(A).setEdit(A.Stubborn)
    settle(0.6)
    check("an edit whose panel does not take OK is open", in_edit(A.Stubborn))
    front(B)
    delete(B.Read)
    end = button("Finish that edit")
    if end is not None:
        end.click()
    settle(1)
    check("Finish that edit there: the edit goes on, and its document is in front",
          end is not None and in_edit(A.Stubborn) and in_front() == A.Name,
          (end is not None, in_edit(A.Stubborn), in_front()))
    delete(A.Block)
    check("refused in the edit's own document: no box", A.getObject("Block") is not None
          and not boxes(), len(boxes()))


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(1)
        A = FreeCAD.newDocument("First")
        B = FreeCAD.newDocument("Second")
        A.saveAs(os.path.join(OUT, "First.FCStd"))
        B.saveAs(os.path.join(OUT, "Second.FCStd"))
        B.addObject("Part::Box", "Read")
        A.addObject("Part::Box", "Block")
        sk = A.addObject("Sketcher::SketchObject", "Sketch")
        sk.Label = "Outline"
        stubborn = A.addObject("App::FeaturePython", "Stubborn")
        StubbornProvider(stubborn.ViewObject)
        for o in (sk, stubborn):
            o.addProperty("App::PropertyXLink", "From")
            o.From = B.Read
        for d in (B, A):
            d.recompute()
            d.save()
        settle(0.5)
        claims(A, B, sk)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            gui(FreeCAD.getDocument(name)).resetEdit()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, main_window().close)


QtCore.QTimer.singleShot(2000, run)
