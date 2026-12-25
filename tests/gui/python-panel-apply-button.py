"""Apply in a task panel written in Python does what the panel says it does.

Register 886. A panel's clicked(button) was given the button as a plain
number, and the panels ask "button == QDialogButtonBox.Apply". Since PySide
gives that enumeration no number to compare with, the answer was no, always:
Apply did nothing in any panel that asks so -- FEM's solver panels ("Run"),
CAM's operations, the attachment editor, the gear and the sprocket -- with
no error. OK and Cancel go another way and worked.

Claims:
  - a small panel: the value its clicked() is given stands for the button in
    every way panels and add-ons ask: == from both sides with PySide's member
    and with the number, !=, not another button, "in" a tuple, a match, &
    with a member, int(), StandardButton(button), and a dict by number;
  - the CalculiX solver's panel: Run starts the program (a stand-in; no
    solver needed);
  - the involute gear's: Apply writes the panel's fields and rebuilds the
    gear, the panel staying open;
  - the sprocket's: Apply writes the panel's fields;
  - the attachment editor's: Apply writes the offset, and Cancel after it
    keeps it;
  - a CAM operation's: Apply recomputes the operation and is greyed out;
  - CAM's lead in/out dressup's, which asks for Cancel there too: Apply
    writes the field, and Cancel closes the panel once and undoes the edit;
  - the same mistake with a check box, in CAM's machine editor: "Prefer
    Positive" unticked and ticked again is on.
"""
import gc
import os
import stat
import tempfile
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Buttons = QtWidgets.QDialogButtonBox
NUMBER = 0x02000000  # QDialogButtonBox::Apply


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def wait(seconds, until=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        if until is not None and until():
            return True
        time.sleep(0.005)
    return until is None


def apply_button():
    """The open task panel's Apply button. Just after another panel closed,
    findChildren() can hand out a wrapper PySide holds for a deleted widget,
    and any call on it raises: then the list is taken again, for up to 5 s."""
    end = time.monotonic() + 5
    while True:
        boxes = FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox)
        try:
            found = [b.button(Buttons.Apply) for b in boxes if b.isVisible()]
            break
        except RuntimeError as err:
            if "already deleted" not in str(err) or time.monotonic() > end:
                raise
            note("NOTE a deleted button box was listed; taking the list again")
        boxes = None
        gc.collect()
        wait(0.1)
    found = [b for b in found if b is not None]
    return found[0] if len(found) == 1 else None


def press_apply(what):
    button = apply_button()
    if not check("%s: Apply is there and can be pressed" % what,
                 button is not None and button.isEnabled()):
        return False
    button.click()
    wait(0.5)
    return True


def field(name, kind=QtWidgets.QWidget):
    """The widget of this name in the open panel"""
    found = [w for w in FreeCADGui.getMainWindow().findChildren(kind, name)]
    return found[-1] if found else None


def type_quietly(name, value):
    """Sets a field without its change signal: these panels write some fields
    as they change, and what Apply does would not show"""
    spin = field(name)
    spin.blockSignals(True)
    spin.setValue(value)
    spin.blockSignals(False)


class SmallPanel:
    """Notes what each way of asking says of the button it is given"""

    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Small panel")
        self.said = {}

    def getStandardButtons(self):
        return Buttons.Apply | Buttons.Close

    def clicked(self, button):
        def matched():
            match button:
                case QtGui.QDialogButtonBox.Apply:
                    return True
            return False

        member = Buttons.Apply
        for name, ask in (
            ("button == Apply", lambda: button == member),
            ("Apply == button", lambda: member == button),
            ("button == StandardButton.Apply", lambda: button == Buttons.StandardButton.Apply),
            ("button == QtGui's Apply", lambda: button == QtGui.QDialogButtonBox.Apply),
            ("button == the number", lambda: button == NUMBER and NUMBER == button),
            ("not (button != Apply)", lambda: not button != member and not member != button),
            ("button is no other button",
             lambda: button != Buttons.Close and not button == Buttons.Close),
            ("button in (Apply, Close)", lambda: button in (member, Buttons.Close)),
            ("button not in (Close, Ok)", lambda: button not in (Buttons.Close, Buttons.Ok)),
            ("match button", matched),
            ("button & Apply", lambda: bool(button & member) and bool(member & button)),
            ("not (button & Close)", lambda: not button & Buttons.Close),
            ("button & (Apply | Close)", lambda: (button & (member | Buttons.Close)) == member),
            ("button & the number", lambda: bool(button & NUMBER)),
            ("int(button)", lambda: int(button) == NUMBER),
            ("StandardButton(button)", lambda: Buttons.StandardButton(button) == member),
            ("a dict by number", lambda: {NUMBER: "apply"}.get(button) == "apply"),
            ("not None, not a text", lambda: button != None and button != "Apply"),  # noqa: E711
        ):
            try:
                self.said[name] = bool(ask())
            except Exception as e:
                self.said[name] = "%s: %s" % (type(e).__name__, e)

    def reject(self):
        return True


def small_panel():
    panel = SmallPanel()
    FreeCADGui.Control.showDialog(panel)
    wait(0.5)
    try:
        if not press_apply("a small panel"):
            return
        check("a small panel: clicked() is called", bool(panel.said))
        for name, said in panel.said.items():
            check("a small panel: %s" % name, said is True, "" if said is True else said)
    finally:
        FreeCADGui.Control.closeDialog()
        wait(0.3)


def stand_in(runs):
    """A program that writes a line to `runs` and ends"""
    windows = os.name == "nt"
    path = os.path.join(OUT, "ccx-stand-in" + (".cmd" if windows else ""))
    text = ('@echo off\r\necho run>>"%s"\r\n' if windows else '#!/bin/sh\necho run >> "%s"\n') % runs
    with open(path, "w", newline="") as f:
        f.write(text)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


def fem_run(doc):
    import FemGui
    import ObjectsFem
    from femexamples.boxanalysis_static import setup

    runs = os.path.join(OUT, "stand-in-runs.txt")
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Fem/Ccx").SetString(
        "ccxBinaryPath", stand_in(runs))
    FreeCADGui.activateWorkbench("FemWorkbench")
    setup(doc, "ccxtools", test_mode=True)
    doc.removeObject("CalculiXCcxTools")
    solver = ObjectsFem.makeSolverCalculiX(doc, "CalculiX")
    doc.Analysis.addObject(solver)
    doc.recompute()
    FemGui.setActiveAnalysis(doc.Analysis)
    FreeCADGui.getDocument(doc.Name).setEdit(solver)
    wait(1)
    # a folder that is not empty, as after an earlier run
    open(os.path.join(solver.WorkingDirectory, "notes.txt"), "w").close()
    made = len(doc.Objects)
    if press_apply("the CalculiX panel"):
        wait(10, lambda: os.path.exists(runs))
        check("the CalculiX panel: Run starts the program", os.path.exists(runs))
        wait(5, lambda: solver.Tool.process.state() == QtCore.QProcess.ProcessState.NotRunning)
        wait(0.5)
        # the stand-in ends with 0 and leaves no result (register 1119)
        log = field("te_output").toPlainText()
        check("the CalculiX panel: its log says that there is no result",
              "ended without a result" in log and ".frd" in log, log[-200:])
        check("the CalculiX panel: ... and nothing is made in the document",
              not solver.Results and len(doc.Objects) == made, (solver.Results, len(doc.Objects), made))


def gear(doc):
    import InvoluteGearFeature

    obj = InvoluteGearFeature.makeInvoluteGear("Gear")
    doc.recompute()
    FreeCADGui.getDocument(doc.Name).setEdit(obj)
    wait(0.5)
    before = len(obj.Shape.Edges)
    teeth = obj.NumberOfTeeth + 5
    type_quietly("spinBox_NumberOfTeeth", teeth)
    if press_apply("the gear"):
        check("the gear: Apply writes the teeth typed", obj.NumberOfTeeth == teeth,
              (obj.NumberOfTeeth, teeth))
        check("the gear: Apply rebuilds it", len(obj.Shape.Edges) != before,
              (before, len(obj.Shape.Edges)))
        check("the gear: the panel stays open", bool(FreeCADGui.Control.activeDialog()))


def sprocket(doc):
    import SprocketFeature

    obj = SprocketFeature.makeSprocket("Sprocket")
    doc.recompute()
    FreeCADGui.getDocument(doc.Name).setEdit(obj)
    wait(0.5)
    teeth = obj.NumberOfTeeth + 7
    type_quietly("spinBox_NumberOfTeeth", teeth)
    if press_apply("the sprocket"):
        check("the sprocket: Apply writes the panel's fields", obj.NumberOfTeeth == teeth,
              (obj.NumberOfTeeth, teeth))


def attachment(doc):
    from AttachmentEditor import Commands

    base = doc.addObject("Part::Box", "Base")
    top = doc.addObject("Part::Box", "Top")
    doc.recompute()
    top.AttachmentSupport = [(base, "Face6")]
    top.MapMode = "FlatFace"
    doc.recompute()
    z = top.Placement.Base.z
    Commands.editAttachment(top)
    wait(0.5)
    field("attachmentOffsetZ").setProperty("rawValue", 5.0)
    wait(0.3)
    if press_apply("the attachment editor"):
        check("the attachment editor: Apply writes the offset",
              abs(top.AttachmentOffset.Base.z - 5.0) < 1e-6, top.AttachmentOffset.Base)
        cancel = [b.button(Buttons.Cancel) for b in
                  FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox)
                  if b.isVisible() and b.button(Buttons.Cancel) is not None]
        cancel[0].click()
        wait(0.5)
        doc.recompute()
        check("the attachment editor: cancelled after Apply, the object stays where Apply put it",
              abs(top.Placement.Base.z - z - 5.0) < 1e-6, (z, top.Placement.Base.z))


def cam_operation(doc):
    FreeCADGui.activateWorkbench("CAMWorkbench")
    wait(1)
    from Path.Main.Gui import Job as PathJobGui
    import Path.Op.Gui.Base as PathOpGui
    import Path.Op.Gui.MillFace as PathMillFaceGui
    import Path.Op.MillFace as PathMillFace

    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    job = PathJobGui.Create([box], openTaskPanel=False)
    doc.recompute()
    op = PathMillFace.Create("Facing", parentJob=job)
    op.ViewObject.Proxy = PathOpGui.ViewProvider(op.ViewObject, PathMillFaceGui.Command.res)
    doc.recompute()
    FreeCADGui.getDocument(doc.Name).setEdit(op)
    wait(1)
    combo = field("coolantController", QtWidgets.QComboBox)
    if not check("a CAM operation: its panel has a coolant field, and it is off",
                 combo is not None and op.CoolantMode == "None", op.CoolantMode):
        return
    combo.setCurrentIndex((combo.currentIndex() + 1) % combo.count())
    wait(0.3)
    if press_apply("a CAM operation"):
        check("a CAM operation: the field is written and the operation recomputed",
              op.CoolantMode != "None" and "Touched" not in op.State, (op.CoolantMode, op.State))
        check("a CAM operation: Apply is greyed out until the next change",
              not apply_button().isEnabled())


def report():
    views = [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTextEdit)
             if w.metaObject().className() == "Gui::DockWnd::ReportOutput"]
    return views[0].toPlainText() if views else ""


def cam_dressup(doc):
    """A panel that asks for Cancel in clicked() too"""
    from Path.Main.Gui import Job as PathJobGui
    import Path.Dressup.Gui.LeadInOut as LeadInOut
    import Path.Op.Profile as PathProfile

    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    job = PathJobGui.Create([box], openTaskPanel=False)
    op = PathProfile.Create("Profile", parentJob=job)
    doc.recompute()
    dressup = LeadInOut.Create(op, mode=2)
    doc.commitTransaction()
    doc.recompute()
    was = dressup.InvertIn
    FreeCADGui.getDocument(doc.Name).setEdit(dressup)
    wait(1)
    field("chkInvertDirectionIn").setChecked(not was)
    if not press_apply("the lead in/out dressup"):
        return
    check("the lead in/out dressup: Apply writes the field", dressup.InvertIn == (not was),
          dressup.InvertIn)
    before = len(report())
    [b.button(Buttons.Cancel) for b in
     FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox)
     if b.isVisible() and b.button(Buttons.Cancel) is not None][0].click()
    wait(0.5)
    said = report()[before:]
    check("the lead in/out dressup: Cancel closes the panel and undoes the edit",
          not FreeCADGui.Control.activeDialog() and dressup.InvertIn == was,
          (bool(FreeCADGui.Control.activeDialog()), dressup.InvertIn))
    check("the lead in/out dressup: Cancel closes it once, with no complaint",
          "ActiveDialog" not in said and "Traceback" not in said, repr(said[-300:]))


def machine_editor():
    from Machine.models.machine import RotaryAxis
    from Machine.ui.editor.machine_editor import MachineEditorDialog

    dialog = MachineEditorDialog()
    try:
        dialog.machine.rotary_axes["A"] = RotaryAxis(
            name="A", rotation_vector=FreeCAD.Vector(1, 0, 0))
        dialog.update_axes()
        label = [w for w in dialog.findChildren(QtWidgets.QLabel) if w.text() == "Prefer Positive"]
        boxes = [w.parentWidget().layout().labelForField(b) and b for w in label
                 for b in w.parentWidget().findChildren(QtWidgets.QCheckBox)
                 if w.parentWidget().layout().labelForField(b) is w]
        if not check("the machine editor: one 'Prefer Positive' box, ticked",
                     len(boxes) == 1 and boxes[0].isChecked(), len(boxes)):
            return
        boxes[0].click()
        off = dialog.machine.rotary_axes["A"].prefer_positive
        boxes[0].click()
        on = dialog.machine.rotary_axes["A"].prefer_positive
        check("the machine editor: unticked it is off, ticked again it is on",
              off is False and on is True, (off, on))
    finally:
        dialog.deleteLater()


def in_a_document(step):
    doc = FreeCAD.newDocument("Apply")
    try:
        step(doc)
    finally:
        FreeCADGui.Control.closeDialog()
        gdoc = FreeCADGui.getDocument(doc.Name)
        if gdoc.getInEdit():
            gdoc.resetEdit()
        wait(0.3)
        FreeCAD.closeDocument(doc.Name)
        wait(0.3)


def main():
    # what the solver's tool makes goes where the run's own folder is
    tempfile.tempdir = tempfile.mkdtemp(prefix="work-", dir=OUT)
    for name, step in (("small panel", small_panel),
                       ("FEM", lambda: in_a_document(fem_run)),
                       ("gear", lambda: in_a_document(gear)),
                       ("sprocket", lambda: in_a_document(sprocket)),
                       ("attachment", lambda: in_a_document(attachment)),
                       ("CAM operation", lambda: in_a_document(cam_operation)),
                       ("CAM dressup", lambda: in_a_document(cam_dressup)),
                       ("machine editor", machine_editor)):
        try:
            step()
        except Exception:
            note("FAIL ABORT in %s: %s" % (name, traceback.format_exc().replace("\n", " | ")))
    note("DONE")
    QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(2500, main)
