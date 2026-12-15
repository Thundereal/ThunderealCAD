"""Replacing a face's hatch and then cancelling keeps the old hatch (476).

Hatch on a face already hatched asks "Some Faces in selection are already
hatched. Replace?"; Yes took the face off the old hatch -- removing the
hatch when it had no face left -- in a step of its own, "Remove old
Hatch", committed before the panel opened. The panel's Cancel aborted
only its own step: the face was left with no hatch at all, and the undo
list kept the removal. Now the removal is in the panel's one step.

Claims, by the user's steps on a made view (Face0 hatched by the command
and OK, its rotation set; then Face0 selected again, the command, Yes to
the question, the rotation changed, then Cancel or OK):
  - Cancel: the old hatch is back -- the same object, on Face0, with its
    rotation -- the undo list is as before the command, nothing touched;
  - OK: the new hatch on Face0, exactly one new undo step, named as a
    hatch made on a bare face is ("Create Hatch", not "Remove old
    Hatch": register 478), nothing touched; undoing it brings the old
    hatch back on Face0 with its rotation, and the new one goes.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ASKED = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    tail = (" | %s" % (detail,)) if detail != "" else ""
    note("%s %s%s" % ("PASS" if cond else "FAIL", name, tail))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.005)


def press(which):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible():
            b = box.button(which)
            if b is not None and b.isVisible():
                b.click()
                settle(1.0)
                return True
    return False


def rotate(to):
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDoubleSpinBox, "dsbRotation"):
        if w.isVisible():
            w.setValue(to)
            settle(0.6)
            return True
    return False


def touched(doc):
    return sorted(o.Name for o in doc.Objects if "Touched" in o.State)


def hatches(doc):
    return [o for o in doc.Objects if o.TypeId == "TechDraw::DrawHatch"]


def on_face(doc):
    """the hatches carrying Face0, with their rotation"""
    return sorted((h.Name, h.ViewObject.HatchRotation) for h in hatches(doc)
                  if "Face0" in list(h.Source[1]))


def lines(doc):
    end = time.monotonic() + 20
    while time.monotonic() < end and any(
            hasattr(o, "waitingForResult") and o.waitingForResult() for o in doc.Objects):
        settle(0.05)
    settle(0.5)


def hatch_face(doc, dvp, rotation, answer_yes=False):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, dvp.Name, "Face0")
    settle(0.3)
    del ASKED[:]
    FreeCADGui.runCommand("TechDraw_Hatch")
    settle(1.5)
    rotate(rotation)
    return FreeCADGui.Control.activeDialog()


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1500, 950)
        doc = FreeCAD.newDocument("HatchReplace")
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Box")
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                     "A4_LandscapeTD.svg")
        page.Template = tmpl
        dvp = doc.addObject("TechDraw::DrawViewPart", "View")
        dvp.Source = [box]
        dvp.Direction = FreeCAD.Vector(0, 0, 1)
        page.addView(dvp)
        doc.recompute()
        lines(doc)
        page.ViewObject.doubleClicked()
        settle(2.0)

        # the face hatched: the command, a rotation, OK
        if not check("the first hatch's panel opens", hatch_face(doc, dvp, 15.0)):
            return
        press(QtWidgets.QDialogButtonBox.Ok)
        doc.recompute()
        lines(doc)
        plain_name = doc.UndoNames[0] if doc.UndoNames else None
        old = on_face(doc)
        if not check("the face carries one hatch, rotated 15", len(old) == 1 and old[0][1] == 15.0,
                     old):
            return

        # replaced, then Cancel
        undo = list(doc.UndoNames)
        opened = hatch_face(doc, dvp, 50.0)
        check("Replace asked and answered Yes; the panel opens", bool(ASKED) and opened,
              (ASKED, opened))
        press(QtWidgets.QDialogButtonBox.Cancel)
        lines(doc)
        check("replaced, Cancel: the old hatch is back on the face, as it was",
              on_face(doc) == old, (on_face(doc), old))
        check("replaced, Cancel: the undo list as before the command",
              list(doc.UndoNames) == undo, list(doc.UndoNames)[:4])
        check("replaced, Cancel: nothing touched", not touched(doc), touched(doc))

        # replaced, then OK
        doc.recompute()
        lines(doc)
        if on_face(doc) != old:
            note("INFO the old hatch is not back after Cancel: the OK rows run on what is left")
        before = on_face(doc)
        undo = len(doc.UndoNames)
        hatch_face(doc, dvp, 70.0)
        press(QtWidgets.QDialogButtonBox.Ok)
        lines(doc)
        now = on_face(doc)
        check("replaced, OK: one hatch on the face, the new one, rotated 70",
              len(now) == 1 and now[0][1] == 70.0 and now != before, now)
        check("replaced, OK: exactly one new undo step", len(doc.UndoNames) - undo == 1,
              list(doc.UndoNames)[:4])
        check("replaced, OK: the step named as a hatch made on a bare face is",
              doc.UndoNames[:1] == [plain_name], (doc.UndoNames[:1], plain_name))
        check("replaced, OK: nothing touched", not touched(doc), touched(doc))
        FreeCADGui.runCommand("Std_Undo")
        settle(1.0)
        doc.recompute()
        lines(doc)
        check("undoing that step brings the old hatch back on the face, the new one gone",
              on_face(doc) == before, (on_face(doc), before))
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            FreeCADGui.Control.closeDialog()
        except Exception:
            pass
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


def watchdog():
    """the question Hatch asks of a face already hatched: said, answered Yes"""
    dlg = QtWidgets.QApplication.activeModalWidget()
    if dlg is not None:
        text = dlg.text()[:120] if hasattr(dlg, "text") else ""
        ASKED.append(text)
        yes = dlg.button(QtWidgets.QMessageBox.Yes) if hasattr(dlg, "button") else None
        if yes is not None:
            yes.click()
        else:
            dlg.reject() if hasattr(dlg, "reject") else dlg.close()


WATCH = QtCore.QTimer()
WATCH.setInterval(300)
WATCH.timeout.connect(watchdog)
WATCH.start()
QtCore.QTimer.singleShot(2000, run)
