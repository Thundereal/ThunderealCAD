"""Reattach with one reference and none selected takes that one; with several, all of them.

The user, 2026-12-10 (register 305): editing a dimension on a section view
with one reference row ("Edge13", none current), Reattach said "Select the
reference to reattach first." -- "ok, so the change should be, if there is
only one item, there is no need for the prompt".

Two boxes side by side seen from above; a page with two views of them. On
the first view: "One", a distance on a horizontal edge (one row); "Two", a
distance between two vertices (two rows); a hatch on a face (one row, the
reference list of the hatch's panel). Claims:
  - One, edited, no row current: Reattach goes down without a box, the
    next edge picked on the view repoints it, and OK leaves one undo step,
    which undone puts it back;
  - Two, edited, no row current: no box -- with no row selected Reattach
    walks them all (register 369), and goes down;
  - the hatch, edited, no row current: Reattach goes down without a box,
    the next face picked repoints it.
  - a pick on the other view leaves the reference and Reattach as they
    were, and the status bar says what Reattach waits for.
Observed, said as an INFO line (register 305 (b)): what a pick on the other
view does. Register 305 (a), an edge selected before Reattach is pressed, is
taken at once since register 369 (GuiTdReattachArmedFeedback claims it); the
selection is cleared here before the press.
"""
import glob
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ReattachOneRow"

state = {"done": False, "boxes": []}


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
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def panel(cls):
    for w in mw().findChildren(QtWidgets.QWidget):
        if w.isVisible() and w.metaObject().className() == cls:
            return w
    return None


def press(role):
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if not box.isVisible():
            continue
        button = box.button(role)
        if button is not None and button.isVisible():
            button.click()
            settle(1.5)
            return True
    return False


def action_label():
    """the status bar's message, as MainWindow::showMessage() writes it:
    its action label (SB_ActionLabel, actionLabel once the status bar has
    it among its items)"""
    return next((w for w in mw().statusBar().findChildren(QtWidgets.QLabel)
                 if w.objectName() in ("actionLabel", "SB_ActionLabel")), None)


def watch_boxes():
    """a message box that comes up is read and closed, as its user would
    close it; what it said is kept"""
    def look():
        w = QtWidgets.QApplication.activeModalWidget()
        if isinstance(w, QtWidgets.QMessageBox):
            state["boxes"].append(w.text())
            w.done(QtWidgets.QMessageBox.Ok)
    timer = QtCore.QTimer(mw())
    timer.timeout.connect(look)
    timer.start(200)
    return timer


def edges(view, horizontal):
    found = []
    n = 0
    while True:
        try:
            e = view.getEdgeByIndex(n)
        except Exception:
            break
        a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
        if (abs(a.y - b.y) < 1e-6) == horizontal and e.Length > 1e-6:
            found.append("Edge%d" % n)
        n += 1
    return found


def setup():
    doc = FreeCAD.newDocument(DOC)
    doc.UndoMode = 1
    src = doc.addObject("Part::Feature", "Shape")
    src.Shape = Part.Compound([Part.makeBox(10, 10, 10),
                               Part.makeBox(20, 10, 10, FreeCAD.Vector(30, 0, 0))])
    templates = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                       "Templates", "**", "*A4*Landscape*.svg"), recursive=True)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    if templates:
        tmpl.Template = templates[0]
    page.Template = tmpl
    views = []
    for name, x in (("View", 90), ("Other", 200)):
        view = doc.addObject("TechDraw::DrawViewPart", name)
        page.addView(view)
        view.Source = [src]
        view.Direction = (0.0, 0.0, 1.0)
        view.X, view.Y = x, 120
        views.append(view)
    doc.recompute()
    settle(4)
    view = views[0]
    flat = edges(view, True)
    one = doc.addObject("TechDraw::DrawViewDimension", "One")
    one.Type = "Distance"
    one.References2D = [(view, flat[0])]
    page.addView(one)
    two = doc.addObject("TechDraw::DrawViewDimension", "Two")
    two.Type = "DistanceX"
    two.References2D = [(view, ["Vertex0", "Vertex1"])]
    page.addView(two)
    hatch = doc.addObject("TechDraw::DrawHatch", "Hatch")
    hatch.Source = (view, ["Face0"])
    doc.recompute()
    settle(3)
    page.ViewObject.doubleClicked()
    settle(3)
    return doc, views, flat, one, two, hatch


def sub(dim):
    return list(dim.References2D[0][1])


def one_row(doc, views, flat, one):
    view, other = views
    start, target = flat[0], flat[1]
    undo_before = doc.UndoCount
    one.ViewObject.doubleClicked()
    settle(2)
    p = panel("TechDrawGui::TaskDimension")
    if not check("One: its panel open", p is not None):
        return
    lw = p.findChild(QtWidgets.QListWidget, "lwReferences")
    button = p.findChild(QtWidgets.QPushButton, "pbReattach")
    check("One: one row, none current, as the user had it",
          lw is not None and lw.count() == 1 and lw.currentRow() == -1,
          (lw.count(), lw.currentRow()) if lw is not None else None)

    FreeCADGui.Selection.clearSelection()
    settle(0.5)
    del state["boxes"][:]
    button.click()
    settle(1.0)
    check("One: Reattach goes down, no box", button.isChecked() and not state["boxes"],
          (button.isChecked(), state["boxes"]))
    check("One: the one row is the one being replaced (bold)", lw.item(0).font().bold(),
          lw.item(0).font().bold())

    # register 305 (b): a pick on the other view
    label = action_label()
    if label is not None:
        label.setText("")
    FreeCADGui.Selection.addSelection(doc.Name, other.Name, target)
    settle(1.0)
    said = label.text() if label is not None else ""
    note("INFO 305 (b): a pick on the other view -- reference %s, Reattach %s, boxes %s, "
         "status bar %r" % (sub(one), "still down" if button.isChecked() else "up",
                            state["boxes"], said))
    check("One: a pick on the other view is waited past, and the status bar says what "
          "is waited for", sub(one) == [start] and button.isChecked()
          and "Reattach" in said and view.Label in said, (sub(one), said))
    FreeCADGui.Selection.clearSelection()
    settle(0.3)

    FreeCADGui.Selection.addSelection(doc.Name, view.Name, target)
    settle(1.5)
    check("One: the next edge picked on its view repoints it", sub(one) == [target],
          (sub(one), target))
    # a distance on one edge may become one between two: still armed (the user,
    # 2026-12-13, picks gathered into a set)
    check("One: Reattach still down for a second element", button.isChecked())
    check("One: OK pressed", press(QtWidgets.QDialogButtonBox.Ok))
    settle(1)
    check("One: one undo step", doc.UndoCount == undo_before + 1,
          (undo_before, doc.UndoCount, doc.UndoNames[:3]))
    doc.undo()
    doc.recompute()
    settle(1)
    check("One: undone, back on its edge", sub(one) == [start], (sub(one), start))


def several_rows(doc, two):
    before = sub(two)
    two.ViewObject.doubleClicked()
    settle(2)
    p = panel("TechDrawGui::TaskDimension")
    if not check("Two: its panel open", p is not None):
        return
    lw = p.findChild(QtWidgets.QListWidget, "lwReferences")
    button = p.findChild(QtWidgets.QPushButton, "pbReattach")
    check("Two: two rows, none current",
          lw is not None and lw.count() == 2 and lw.currentRow() == -1,
          (lw.count(), lw.currentRow()) if lw is not None else None)
    del state["boxes"][:]
    button.click()
    settle(1.0)
    check("Two: no box -- none selected walks them all (register 369)",
          not state["boxes"], state["boxes"])
    check("Two: Reattach goes down, both rows being replaced (bold)",
          button.isChecked() and lw.item(0).font().bold() and lw.item(1).font().bold(),
          button.isChecked())
    check("Two: its references as they were", sub(two) == before, sub(two))
    check("Two: Cancel pressed", press(QtWidgets.QDialogButtonBox.Cancel))


def hatch_row(doc, views, hatch):
    view = views[0]
    hatch.ViewObject.doubleClicked()
    settle(2)
    p = panel("TechDrawGui::TaskHatch")
    if not check("hatch: its panel open", p is not None):
        return
    lw = p.findChild(QtWidgets.QListWidget, "lwReferences")
    button = p.findChild(QtWidgets.QPushButton, "pbReattach")
    if not check("hatch: one row, none current",
                 lw is not None and button is not None and lw.count() == 1
                 and lw.currentRow() == -1,
                 (lw.count(), lw.currentRow()) if lw is not None else None):
        press(QtWidgets.QDialogButtonBox.Cancel)
        return
    del state["boxes"][:]
    button.click()
    settle(1.0)
    check("hatch: Reattach goes down, no box", button.isChecked() and not state["boxes"],
          (button.isChecked(), state["boxes"]))
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, "Face1")
    settle(2)
    check("hatch: the next face picked repoints it", list(hatch.Source[1]) == ["Face1"],
          hatch.Source[1])
    check("hatch: OK pressed", press(QtWidgets.QDialogButtonBox.Ok))


def run():
    try:
        timer = watch_boxes()
        doc, views, flat, one, two, hatch = setup()
        note("INFO horizontal edges %s, step mode %s" % (flat, FreeCAD.ParamGet(
            "User parameter:BaseApp/Preferences/View").GetBool("EditStepEachChange", True)))
        if not check("two horizontal edges on the view", len(flat) >= 2, flat):
            return
        one_row(doc, views, flat, one)
        several_rows(doc, two)
        hatch_row(doc, views, hatch)
        timer.stop()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
