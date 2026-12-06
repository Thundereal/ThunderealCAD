"""A Python task panel's getStandardButtons gives the buttons it names.

Five panels returned int() of a QDialogButtonBox enum. On PySide6 that enum
is a Flag, which int() refuses ("int() argument must be ... not
'StandardButton'"): the panel's getStandardButtons raised, TaskDialogPython
reported it and fell back to OK and Cancel. The panels return the enum now,
which the reader (TaskDialogPython::getStandardButtons, PythonWrapper's
toEnum) takes by its value. Each panel opened once by script, its button
box read:

  - the attachment editor (PartGui.AttachmentEditor.editAttachment): OK,
    Cancel and Apply -- Apply was missing;
  - OpenSCAD's Add OpenSCAD Element and Mesh Boolean panels: Close and
    nothing else -- they had OK and Cancel;
  - TemplatePyMod's example TaskPanel (loaded from the source tree: the
    module is not built): OK alone -- it had Cancel too;
  - none of them reports a getStandardButtons error.

SandboxForms' panel returns OK | Cancel, which is the fallback too, so its
buttons cannot tell; it runs in the sandbox guest, whose own enum is plain
ints, and its gate (GT_UT_MOD=SandboxForms) is the check there.
"""

import importlib.util
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SB = QtWidgets.QDialogButtonBox.StandardButton
NAMES = ("Ok", "Cancel", "Apply", "Close")

reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if "getStandardButtons" in msg or "StandardButton'" in msg:
        reported.append(msg.strip().splitlines()[-1][:200] if msg.strip() else msg)


def settle(ms=300):
    timer = QtCore.QElapsedTimer()
    timer.start()
    while timer.elapsed() < ms:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)


def buttons():
    """The names of the standard buttons of the open dialog's box"""
    mw = FreeCADGui.getMainWindow()
    for box in mw.findChildren(QtWidgets.QDialogButtonBox):
        if not box.isVisible():
            continue
        got = [n for n in NAMES if box.button(getattr(SB, n)) is not None]
        if got:
            return got
    return None


def shown(what, opener, expect):
    reported.clear()
    try:
        opener()
    except Exception:
        check("%s opens" % what, False, traceback.format_exc().replace("\n", " | "))
        return
    settle()
    got = buttons()
    check("%s has %s" % (what, " and ".join(expect)), got == list(expect), got)
    check("%s reports no getStandardButtons error" % what, not reported, reported[:2])
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
    settle()


def run():
    doc = FreeCAD.newDocument("StandardButtons")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    settle()

    def attachment():
        import AttachmentEditor.Commands as AEC
        AEC.editAttachment(box)

    shown("the attachment editor", attachment, ("Ok", "Cancel", "Apply"))

    import OpenSCADCommands as OSC
    shown("OpenSCAD's Add OpenSCAD Element panel",
          lambda: FreeCADGui.Control.showDialog(OSC.AddSCADTask()), ("Close",))
    shown("OpenSCAD's Mesh Boolean panel",
          lambda: FreeCADGui.Control.showDialog(OSC.OpenSCADMeshBooleanTask()), ("Close",))

    def template():
        src = os.path.join(REPO, "src", "Mod", "TemplatePyMod")
        spec = importlib.util.spec_from_file_location(
            "TemplatePyModTaskPanel", os.path.join(src, "TaskPanel.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        panel = mod.TaskPanel()
        panel.ui = os.path.join(src, "TaskPanel.ui")
        FreeCADGui.Control.showDialog(panel)

    shown("TemplatePyMod's example TaskPanel", template, ("Ok",))


def main():
    FreeCAD.Console.AttachObserver(observe)
    try:
        run()
    except Exception:
        note("FAIL the test stopped: " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            FreeCAD.Console.DetachObserver(observe)
        except Exception:
            pass
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
