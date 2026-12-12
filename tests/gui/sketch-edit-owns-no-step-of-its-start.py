"""A sketch's edit counts no step of its own start as its own (314).

An edit counts as its own every step a change to its object is made in
while a step is pending (Gui::Document::slotChangedObject), and its Cancel
takes those back. Since the sketch's solver state became properties
(SolverDoF, SolverStatus, ...), every solve wrote and touched them -- the
solve the edit starts with too, which runs while the step that put the
sketch in its edit (its TempoVis written) is still pending. That made the
edit's start a step of the edit's own. The Cancel's clean-up writes
TempoVis again, before the Cancel takes its steps back: the start's step
then could not be taken back, and the Cancel asked the user ("Cancel cannot
take back ... on its own"), a modal box -- GuiSketchEditTwoViews and
GuiTdEditTwoPages hung on it. Found by a dump of the log's rows around the
Cancel.

Claims, for a sketch and for a 3D sketch put in edit with the log on:
  - the edit's steps (Gui.Document._editStepsOf) hold none of the rows its
    start made;
and for the sketch:
  - a step made in the edit (Delete all geometry) is one of the edit's;
  - its Cancel takes the step back and asks nothing.
And, for the record (INFO), what the properties and the solver's members
hold between an edit's end and a recompute (Sketcher's auto recompute off,
the default): the properties the last recompute's, the members the last
solve's; the recompute then writes the properties.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
asked = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def click_later(text, button):
    """Click `button` in the message box saying `text` once it is up"""

    def click():
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QMessageBox) and w.isVisible() and w.text() == text:
                for b in w.buttons():
                    if b.text().replace("&", "") == button:
                        b.click()
                        return
        QtCore.QTimer.singleShot(100, click)

    QtCore.QTimer.singleShot(200, click)


def watch_boxes():
    """Any other message box that comes up is noted and closed, so a
    question no row expects fails the row instead of hanging the run"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible() \
                and w.text() != "Delete all geometry and constraints?":
            asked.append((w.objectName(), w.text()))
            w.reject()
    QtCore.QTimer.singleShot(200, watch_boxes)


def last_seq(doc):
    rows = doc.getTransactionLog()
    return max(r["seq"] for r in rows) if rows else 0


def rows_after(doc, seq):
    return [(r["seq"], r["kind"], r["name"], r["id"]) for r in doc.getTransactionLog()
            if r["seq"] > seq]


def square(doc):
    import Part
    import Sketcher

    V = FreeCAD.Vector
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    pts = [V(0, 0, 0), V(10, 0, 0), V(10, 10, 0), V(0, 10, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]), False)
    for i in range(4):
        sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10))
    return sk


def path3d(doc):
    import Part
    import Sketcher

    V = FreeCAD.Vector
    sk = doc.addObject("Sketcher::Sketch3DObject", "Sketch3D")
    line = sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 1, 2)))
    sk.addConstraint(Sketcher.Constraint("AlongX", line))
    return sk


def start_owns_nothing(name, make):
    doc = FreeCAD.newDocument(name)
    sk = make(doc)
    doc.recompute()
    gdoc = FreeCADGui.getDocument(doc.Name)
    before = last_seq(doc)
    gdoc.setEdit(sk.Name)
    pump(1.5)
    check(name + ": in edit", gdoc.getInEdit() is not None)
    start = rows_after(doc, before)
    steps = gdoc._editStepsOf(sk)
    check(name + ": the edit's steps hold none of the rows its start made",
          not ({r[3] for r in start} & set(steps)), (start, steps))
    return doc, gdoc, sk


def run():
    try:
        watch_boxes()
        doc, gdoc, sk = start_owns_nothing("EditStart", square)
        # a step made in the edit is the edit's, and its Cancel takes it back
        before = last_seq(doc)
        click_later("Delete all geometry and constraints?", "Yes")
        FreeCADGui.runCommand("Sketcher_DeleteAllGeometry")
        pump(1.0)
        check("the command deleted the geometry", len(sk.Geometry) == 0, len(sk.Geometry))
        made = rows_after(doc, before)
        steps = gdoc._editStepsOf(sk)
        check("its step is one of the edit's",
              any(r[3] in steps for r in made if r[1] == "user"), (made, steps))
        del asked[:]
        FreeCADGui.Control.activeTaskDialog().reject()
        pump(1.5)
        check("the Cancel asked nothing", asked == [], asked)
        check("and took the step back", len(sk.Geometry) == 4, len(sk.Geometry))
        check("and ended the edit", gdoc.getInEdit() is None)
        FreeCAD.closeDocument(doc.Name)
        pump(0.5)

        doc, gdoc, sk = start_owns_nothing("EditStart3D", path3d)
        gdoc.resetEdit()
        pump(0.5)
        FreeCAD.closeDocument(doc.Name)
        pump(0.5)

        # between the edit's end and a recompute
        doc = FreeCAD.newDocument("EditEnd")
        sk = square(doc)
        doc.recompute()
        gdoc = FreeCADGui.getDocument(doc.Name)
        gdoc.setEdit(sk.Name)
        pump(1.5)
        doc.openTransaction("Horizontal")
        import Sketcher

        sk.addConstraint(Sketcher.Constraint("Horizontal", 0))
        doc.commitTransaction()
        pump(0.5)
        gdoc.resetEdit()
        pump(0.5)
        auto = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Sketcher").GetBool(
            "AutoRecompute", False)
        note("INFO the edit ended (auto recompute %s), no recompute since: SolverDoF %s, "
             "DoF %s, SolverStatus %s, Touched %s"
             % (auto, sk.SolverDoF, sk.DoF, sk.SolverStatus, "Touched" in sk.State))
        doc.recompute()
        pump(0.5)
        check("after the recompute the properties hold the last solve's state",
              (sk.SolverDoF, sorted(sk.SolverConflicting), sorted(sk.SolverRedundant))
              == (sk.DoF, sorted(sk.ConflictingConstraints), sorted(sk.RedundantConstraints)),
              (sk.SolverDoF, sk.DoF, sk.SolverStatus))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            try:
                FreeCADGui.getDocument(name).resetEdit()
            except Exception:
                pass
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
