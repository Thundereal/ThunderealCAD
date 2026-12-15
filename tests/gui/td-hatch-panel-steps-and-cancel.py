"""The hatch panels make the undo steps the other TechDraw edits make, and Cancel leaves nothing of
them (register 396; g1pro: creating a hatch and changing its rotation once made two undo steps,
Cancel left the hatch, both steps and the hatch touched; editing one made three steps for one
change, and Cancel kept them).

A part of two boxes side by side, a page, a view from the top (Face0, Face1). Claims, with each
change of an edit a step of its own (View/EditStepEachChange on, the default) and with the
panel holding one transaction to OK (off); PerViewEdit off, so the setting alone decides:
  - the Hatch command on Face0, the rotation typed, Cancel: no hatch, no undo step, the view
    not touched;
  - again, the rotation and the scale typed, OK: the hatch with them, one undo step -- a
    creation is one step whatever the setting; one undo takes the hatch away, redo brings it;
  - the hatch's edit, the rotation and the scale typed, OK: both kept; two undo steps with each
    change a step, one without;
  - its edit again, the rotation typed, Cancel: the rotation as before, no undo step left, the
    hatch not touched;
  - a geometric hatch on Face1, its edit, the same two claims.
Values are typed (keys, then Enter), as the user does: a step is named for a user event.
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


def hatches(doc):
    return [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawHatch")]


def setup():
    doc = FreeCAD.newDocument("HatchSteps")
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


def plain(doc, view, leg, each):
    # created and cancelled
    before = (len(hatches(doc)), doc.UndoCount)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, "Face0")
    FreeCADGui.runCommand("TechDraw_Hatch")
    settle(2)
    p = panel("TechDrawGui::TaskHatch")
    if not check("%s: the Hatch command's panel open" % leg, p is not None):
        return None
    type_into(p, "dsbRotation", "30")
    check("%s: Cancel pressed" % leg, press(QtWidgets.QDialogButtonBox.Cancel))
    doc.recompute()
    settle(1)
    check("%s: created, the rotation typed, Cancel: no hatch, no undo step, the view not "
          "touched" % leg,
          (len(hatches(doc)), doc.UndoCount) == before and "Touched" not in view.State,
          ((len(hatches(doc)), doc.UndoCount), before, view.State, list(doc.UndoNames)[:3]))

    # created and kept
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, "Face0")
    FreeCADGui.runCommand("TechDraw_Hatch")
    settle(2)
    p = panel("TechDrawGui::TaskHatch")
    if not check("%s: the Hatch command's panel open again" % leg, p is not None):
        return None
    type_into(p, "dsbRotation", "30")
    type_into(p, "sbScale", "2")
    check("%s: OK pressed" % leg, press(QtWidgets.QDialogButtonBox.Ok))
    doc.recompute()
    settle(1)
    made = hatches(doc)
    hatch = made[-1] if len(made) == before[0] + 1 else None
    names = list(doc.UndoNames)[:3]
    check("%s: created, rotation and scale typed, OK: the hatch with them, one undo step" % leg,
          hatch is not None and abs(hatch.ViewObject.HatchRotation - 30) < 1e-6
          and abs(hatch.ViewObject.HatchScale - 2) < 1e-6 and doc.UndoCount == before[1] + 1,
          (len(made), hatch and (hatch.ViewObject.HatchRotation, hatch.ViewObject.HatchScale),
           before[1], doc.UndoCount, names))
    if hatch is None:
        return None
    name = hatch.Name
    doc.undo()
    settle(1)
    check("%s: one undo takes the hatch away" % leg, doc.getObject(name) is None,
          [o.Name for o in hatches(doc)])
    doc.redo()
    doc.recompute()
    settle(1)
    hatch = doc.getObject(name)
    if not check("%s: redo brings it" % leg, hatch is not None):
        return None
    return hatch


def edited(doc, obj, cls, leg, what, rotation):
    """its edit: rotation and scale typed, OK; then the rotation typed again, Cancel"""
    vo = obj.ViewObject
    rot = (lambda: obj.PatternRotation) if what == "geometric" else (lambda: vo.HatchRotation)
    scale = (lambda: obj.ScalePattern) if what == "geometric" else (lambda: vo.HatchScale)
    undo = doc.UndoCount
    vo.doubleClicked()
    settle(2)
    p = panel(cls)
    if not check("%s: the %s hatch's edit open" % (leg, what), p is not None):
        return
    type_into(p, "dsbRotation", str(rotation))
    type_into(p, "sbScale", "3")
    check("%s: OK pressed" % leg, press(QtWidgets.QDialogButtonBox.Ok))
    doc.recompute()
    settle(1)
    want = undo + (2 if leg.startswith("each") else 1)
    names = list(doc.UndoNames)[:4]
    check("%s: the %s hatch edited, rotation and scale typed, OK: both kept, %d undo step(s)"
          % (leg, what, want - undo),
          abs(rot() - rotation) < 1e-6 and abs(scale() - 3) < 1e-6 and doc.UndoCount == want,
          ((rot(), scale()), undo, doc.UndoCount, names))
    undo = doc.UndoCount
    vo.doubleClicked()
    settle(2)
    p = panel(cls)
    if not check("%s: the %s hatch's edit open again" % (leg, what), p is not None):
        return
    type_into(p, "dsbRotation", str(rotation + 15))
    check("%s: Cancel pressed" % leg, press(QtWidgets.QDialogButtonBox.Cancel))
    settle(1)
    check("%s: the %s hatch, the rotation typed, Cancel: as before, no undo step left, not "
          "touched" % (leg, what),
          abs(rot() - rotation) < 1e-6 and doc.UndoCount == undo and "Touched" not in obj.State,
          (rot(), undo, doc.UndoCount, obj.State, list(doc.UndoNames)[:4]))


def scenario(leg, each):
    VIEW.SetBool("EditStepEachChange", each)
    VIEW.SetBool("PerViewEdit", False)
    doc, view = setup()
    hatch = plain(doc, view, leg, each)
    if hatch is not None:
        edited(doc, hatch, "TechDrawGui::TaskHatch", leg, "plain", 45)
    doc.openTransaction("Make a geometric hatch")
    geom = doc.addObject("TechDraw::DrawGeomHatch", "GeomHatch")
    geom.Source = (view, ["Face1"])
    doc.commitTransaction()
    doc.recompute()
    settle(2)
    edited(doc, geom, "TechDrawGui::TaskGeomHatch", leg, "geometric", 45)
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
