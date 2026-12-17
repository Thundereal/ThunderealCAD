"""The Geometric Hatch command makes a geometric hatch, and its panel's creation is one undo step
that Cancel leaves nothing of (register 401: the geometric hatch command made nothing, the
report view saying the page has no attribute addObject; register 396: a creation is one step
whatever the setting, Cancel aborts it).

A part of two boxes side by side, a page, a view from the top. Claims, with each change of an
edit a step of its own (View/EditStepEachChange on) and with it off; PerViewEdit off:
  - Face0 selected, the Geometric Hatch command: its panel opens on a geometric hatch of Face0;
  - the rotation typed, Cancel: no geometric hatch, no undo step, the view not touched;
  - again, the rotation typed, OK: the hatch with it, one undo step; one undo takes it away;
  - a step made before (the view moved), the command again, Undo with its panel open (register
    586, upstream 024f80c8de): the Undo takes the creation, so the panel closes, not left open on
    a deleted hatch; no geometric hatch, the move kept; a recompute and the next undo as usual.
Values are typed (keys, then Enter), as the user does.
"""
import glob
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets
from PySide.QtCore import Qt
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
state = {"boxes": []}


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
            settle(2)
            return True
    return False


def watch_boxes():
    """a message box that comes up is read and closed; what it said is kept"""
    def look():
        w = QtWidgets.QApplication.activeModalWidget()
        if isinstance(w, QtWidgets.QMessageBox):
            state["boxes"].append(w.text())
            w.done(QtWidgets.QMessageBox.Ok)
    timer = QtCore.QTimer(mw())
    timer.timeout.connect(look)
    timer.start(200)
    return timer


def type_into(p, name, text):
    """`text` typed into the spin box `name` of panel `p`, then Enter: one user event's change"""
    box = p.findChild(QtWidgets.QAbstractSpinBox, name)
    if box is None:
        return False
    box.window().activateWindow()
    box.setFocus()
    settle(0.2)
    line = box.findChild(QtWidgets.QLineEdit)
    line.selectAll()
    QtTest.QTest.keyClicks(line, text)
    QtTest.QTest.keyClick(box, Qt.Key_Return)
    settle(0.5)
    mw().setFocus()
    settle(0.5)
    return True


def geoms(doc):
    return [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawGeomHatch")]


def setup():
    doc = FreeCAD.newDocument("GeomHatchCommand")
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
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [src]
    view.Direction = (0.0, 0.0, 1.0)
    view.X, view.Y = 120, 120
    doc.recompute()
    settle(4)
    page.ViewObject.doubleClicked()
    settle(3)
    return doc, view


def command(doc, view, leg):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, "Face0")
    FreeCADGui.runCommand("TechDraw_GeometricHatch")
    settle(2)
    p = panel("TechDrawGui::TaskGeomHatch")
    made = geoms(doc)
    check("%s: the Geometric Hatch command on Face0: its panel open on a geometric hatch of "
          "Face0" % leg,
          p is not None and len(made) == 1 and list(made[0].Source[1]) == ["Face0"],
          (p is not None, [(o.Name, o.Source) for o in made]))
    return p


def scenario(leg, each):
    VIEW.SetBool("EditStepEachChange", each)
    VIEW.SetBool("PerViewEdit", False)
    doc, view = setup()
    undo = doc.UndoCount
    p = command(doc, view, leg)
    if p is not None:
        type_into(p, "dsbRotation", "30")
        check("%s: Cancel pressed" % leg, press(QtWidgets.QDialogButtonBox.Cancel))
        doc.recompute()
        settle(1)
        check("%s: the rotation typed, Cancel: no geometric hatch, no undo step, the view not "
              "touched" % leg,
              not geoms(doc) and doc.UndoCount == undo and "Touched" not in view.State,
              ([o.Name for o in geoms(doc)], undo, doc.UndoCount, view.State,
               list(doc.UndoNames)[:3]))
    p = command(doc, view, leg)
    if p is not None:
        type_into(p, "dsbRotation", "30")
        check("%s: OK pressed" % leg, press(QtWidgets.QDialogButtonBox.Ok))
        doc.recompute()
        settle(1)
        made = geoms(doc)
        names = list(doc.UndoNames)[:3]
        check("%s: the rotation typed, OK: the geometric hatch with it, one undo step" % leg,
              len(made) == 1 and abs(made[0].PatternRotation - 30) < 1e-6
              and doc.UndoCount == undo + 1,
              ([(o.Name, o.PatternRotation) for o in made], undo, doc.UndoCount, names))
        doc.undo()
        settle(1)
        check("%s: one undo takes it away" % leg, not geoms(doc), [o.Name for o in geoms(doc)])
    doc.openTransaction("Move view")
    view.X = 140
    doc.commitTransaction()
    settle(4)  # past the fold window: the move is a step of its own
    p = command(doc, view, leg)
    if p is not None:
        FreeCADGui.runCommand("Std_Undo")
        settle(2)
        check("%s: Undo with the panel open: the panel closes" % leg,
              panel("TechDrawGui::TaskGeomHatch") is None
              and not FreeCADGui.Control.activeDialog(),
              (panel("TechDrawGui::TaskGeomHatch") is not None,
               FreeCADGui.Control.activeDialog()))
        check("%s: ... no geometric hatch, the move kept" % leg,
              not geoms(doc) and abs(view.X.Value - 140) < 1e-6,
              ([o.Name for o in geoms(doc)], view.X.Value, list(doc.UndoNames)[:2],
               list(doc.RedoNames)[:2]))
        doc.recompute()
        settle(1)
        doc.undo()
        settle(1)
        check("%s: ... a recompute, then the next undo takes the move back" % leg,
              abs(view.X.Value - 120) < 1e-6 and not geoms(doc),
              (view.X.Value, list(doc.UndoNames)[:2]))
    FreeCAD.closeDocument(doc.Name)


def run():
    had_pve = VIEW.GetBool("PerViewEdit") if "PerViewEdit" in VIEW.GetBools() else None
    timer = watch_boxes()
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        mw().showMaximized()
        scenario("each change a step", True)
        scenario("one transaction to OK", False)
        check("no message box came up", not state["boxes"], state["boxes"])
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        timer.stop()
        VIEW.RemBool("EditStepEachChange")
        if had_pve is None:
            VIEW.RemBool("PerViewEdit")
        else:
            VIEW.SetBool("PerViewEdit", had_pve)
        for name in list(FreeCAD.listDocuments().keys()):
            try:
                FreeCADGui.getDocument(name).resetEdit()
            except Exception:
                pass
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
