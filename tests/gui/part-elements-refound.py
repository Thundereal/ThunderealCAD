"""An element whose target is missing is found again only when its panel opens.

The user, 2026-12-13: a recompute never guesses -- if the name (with the
naming history where it traces it to exactly one element) and the geometry
search both fail, the reference is missing and the error says so; the guess
(here the naming history's first answer) happens only when the edit opens,
the red stays until OK, OK recomputes as usual and clears it, Cancel goes
back to before the edit. notes, the same day: the red must hold with the
recompute workers on, a save while the panel is open must never write the
guess as accepted, and OK is one undo step.

A body in an App::Part, an element "Top" of the part on the body's top face;
a slot across the top cuts the face in two, the naming history traces it to
both halves, and no face has its geometry: several answers are a guess a
recompute does not take (the user, 2026-12-13), the element is missing
(TestBodyElement). Then the Elements panel (Part_EditElements) is opened,
twice:
  - OK: on open, the target is the history's first answer and the face is
    measured again (one half of the top), the element stays in error saying
    it was found again and to check it, its row amber and saying what it
    was; a recompute by a worker keeps it in error; a copy saved then is in
    error when recomputed; OK clears the error, in one "Edit elements" step;
  - Cancel: the target is the missing one again, the element in error saying
    it is missing, and no step is left.
The panel does not repeat the recompute error (the user, 2026-12-13): with a
guess, a "Reference guessed" header and the guess note only, in plain words
("one of the faces the old Face6 became"); with nothing found (the top face
cut away), "Reference missing" and one line ending "Pick it again with
Replace, or Cancel to leave it as it was." A label is quoted and trimmed of
spaces and a trailing " -".
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STEP = "Edit elements"
AMBER = QtGui.QColor(0xB0, 0x70, 0x00)

panels = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=250):
    timer = QtCore.QElapsedTimer()
    timer.start()
    while timer.elapsed() < ms:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def press(which):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(which) is not None:
            box.button(which).click()
            settle()
            return True
    return False


def byWorker(doc):
    """Std_Refresh, which hands the recompute to a worker; waited for"""
    pool = FreeCAD.workerPool(doc)
    FreeCADGui.runCommand("Std_Refresh")
    handed = pool.recomputing()
    end = time.time() + 120
    while pool.recomputing() and time.time() < end:
        settle(50)
    settle(500)
    return handed, pool.recomputeInfo()


def inError(obj):
    return "Invalid" in obj.State or "Error" in obj.State


class Run:
    def __init__(self, name, gone=False):
        self.doc = FreeCAD.newDocument(name)
        self.doc.UndoMode = 1
        doc = self.doc
        self.part = doc.addObject("App::Part", "Part")
        self.body = doc.addObject("PartDesign::Body", "Body")
        self.part.addObject(self.body)
        self.box = self.body.newObject("PartDesign::AdditiveBox", "Box")
        doc.recompute()
        self.element = Part.makeElement(self.part, self.body, "Face6", "Top")
        doc.recompute()
        # The label as a user may leave it: spaces and a trailing " -"
        self.body.Label = " Body -"
        cut = self.body.newObject("PartDesign::SubtractiveBox", "Slot")
        if gone:
            # The top cut away: nothing became it
            cut.Placement.Base = FreeCAD.Vector(-1, -1, 5)
            cut.Length = cut.Width = 12
        else:
            # A slot across the top: two faces became it
            cut.Placement.Base = FreeCAD.Vector(4, -1, 8)
            cut.Length, cut.Width, cut.Height = 2, 12, 5
        doc.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle()

    def open(self):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, self.part.Name)
        before = len(panels)
        FreeCADGui.runCommand("Part_EditElements")
        settle(500)
        return panels[-1] if len(panels) > before else None

    def row(self, panel):
        for i in range(panel.list.topLevelItemCount()):
            item = panel.list.topLevelItem(i)
            if item.data(0, QtCore.Qt.UserRole) == self.element.Name:
                return item
        return None


def missingFirst(r, label):
    e = r.element
    why = e.getStatusString()
    check("%s: before the panel, the element is in error, its target missing" % label,
          inError(e) and "?" in e.Target[1][0] and "missing" in why, (e.State, e.Target, why))
    return e.Target[1][0]


def caseOk():
    r = Run("ElementsRefoundOk")
    label = "OK"
    was = missingFirst(r, label)
    r.doc.clearUndos()
    panel = r.open()
    if not check("%s: the command opens the panel" % label, panel is not None):
        return
    e = r.element
    sub = e.Target[1][0]
    why = e.getStatusString()
    check("%s: on open, the target is the naming history's guess" % label,
          "?" not in sub and sub != was, (was, sub))
    check("%s: the face is measured again: one half of the top" % label,
          abs(e.Shape.Area - 40) < 1e-6 and abs(e.Shape.CenterOfMass.z - 10) < 1e-6,
          (e.Shape.Area, e.Shape.CenterOfMass))
    check("%s: the element stays in error, saying in plain words what was guessed" % label,
          inError(e) and why.startswith('Guessed when this edit opened: %s of "Body", one of '
                                        'the faces the old Face6 became.' % sub)
          and "Check it carefully" in why, (e.State, why))
    notice = panel.notice.text()
    check("%s: the panel says \"Reference guessed\" and the guess note only" % label,
          panel.notice.isVisible() and notice.startswith("<b>Reference guessed</b><br>")
          and "one of the faces the old Face6 became" in notice
          and "missing:" not in notice and "Replace" not in notice, notice)
    item = r.row(panel)
    check("%s: its row is amber" % label,
          item is not None and item.foreground(1).color() == AMBER,
          item.foreground(1).color().name() if item else None)
    check("%s: its row says what the target was" % label,
          item is not None and ("the old " + was.replace("?", "")) in item.toolTip(1),
          item.toolTip(1) if item else None)

    # Workers on: a recompute there must keep the red
    e.touch()
    handed, info = byWorker(r.doc)
    check("%s: the recompute was handed to a worker" % label, handed, info)
    check("%s: the element was made by the worker" % label,
          e.Name not in info.get("ExecutedHereNames", []), info)
    check("%s: made by a worker, the element is still in error" % label,
          inError(e) and "Guessed" in e.getStatusString(), (e.State, e.getStatusString()))

    # A save while the panel is open never writes the guess as accepted
    path = os.path.join(OUT, "ElementsRefoundSaved.FCStd")
    r.doc.saveCopy(path)
    copy = FreeCAD.openDocument(path, True)
    ce = copy.getObject(e.Name)
    ce.touch()
    copy.recompute()
    check("%s: the copy saved with the panel open is in error when recomputed" % label,
          inError(ce), (ce.State, ce.getStatusString()))
    FreeCAD.closeDocument(copy.Name)
    FreeCAD.setActiveDocument(r.doc.Name)
    settle()

    press(QtWidgets.QDialogButtonBox.Ok)
    check("%s: OK clears the error" % label, not inError(e), (e.State, e.getStatusString()))
    check("%s: the target is kept" % label, e.Target[1][0] == sub, e.Target)
    undo = list(r.doc.UndoNames)
    check("%s: one \"%s\" step" % (label, STEP), undo == [STEP], undo)
    FreeCAD.closeDocument(r.doc.Name)


def caseCancel():
    r = Run("ElementsRefoundCancel")
    label = "Cancel"
    was = missingFirst(r, label)
    r.doc.clearUndos()
    panel = r.open()
    if not check("%s: the command opens the panel" % label, panel is not None):
        return
    e = r.element
    check("%s: on open, the target is taken from the history" % label,
          "?" not in e.Target[1][0], e.Target)
    press(QtWidgets.QDialogButtonBox.Cancel)
    why = e.getStatusString()
    check("%s: the target is the missing one again" % label, e.Target[1][0] == was,
          (was, e.Target))
    check("%s: the element is in error, saying it is missing" % label,
          inError(e) and "missing" in why, (e.State, why))
    undo = list(r.doc.UndoNames)
    check("%s: no step is left" % label, undo == [], undo)
    FreeCAD.closeDocument(r.doc.Name)


def caseMissing():
    r = Run("ElementsRefoundMissing", gone=True)
    label = "Missing"
    was = missingFirst(r, label)
    r.doc.clearUndos()
    panel = r.open()
    if not check("%s: the command opens the panel" % label, panel is not None):
        return
    e = r.element
    check("%s: nothing is guessed: the target is still the missing one" % label,
          e.Target[1][0] == was and not e.FoundOnEdit, (was, e.Target, e.FoundOnEdit))
    notice = panel.notice.text()
    check("%s: the panel says \"Reference missing\" and one line" % label,
          panel.notice.isVisible()
          and notice == ('<b>Reference missing</b><br>&quot;Top&quot;: Target Face6 of '
                         '&quot;Body&quot; is missing. Pick it again with Replace, or Cancel '
                         'to leave it as it was.'), notice)
    why = e.getStatusString()
    check("%s: the element keeps the recompute error, the label quoted and trimmed" % label,
          inError(e) and why.startswith('Target Face6 of "Body" is missing: no face'),
          (e.State, why))
    press(QtWidgets.QDialogButtonBox.Cancel)
    check("%s: Cancel leaves it as it was" % label,
          e.Target[1][0] == was and inError(e), (e.Target, e.State))
    FreeCAD.closeDocument(r.doc.Name)


def run():
    FreeCADGui.activateWorkbench("PartWorkbench")
    import PartElements.TaskElements as TE
    init = TE.ElementsTaskPanel.__init__

    def made(self, *args, **kwargs):
        init(self, *args, **kwargs)
        panels.append(self)

    TE.ElementsTaskPanel.__init__ = made
    caseOk()
    caseCancel()
    caseMissing()


def main():
    try:
        run()
    except Exception:  # pylint: disable=broad-except
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
