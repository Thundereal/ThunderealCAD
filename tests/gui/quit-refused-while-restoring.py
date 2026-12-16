"""A quit is refused while a document's objects are still arriving.

Std_Quit was refused for the whole of a load, the visual drain included,
and the main window's close with it (the progress bar's input filter, held
through the drain). Once every object is in, a quit now goes through: the
close is what a load is made to survive by then (drain-claim-quit.py). While
the objects are still arriving it is still refused, by name -- closing the
document under the restore that fills it is not survivable -- and so is the
main window's close, which a sequence owning the GUI thread (the file read)
still swallows.

What is done: a file made by a headless FreeCADCmd holds a few
FeaturePython objects whose proxy (a module written beside the file)
records, in its loads() -- called inside the restore, with the document's
objects still arriving -- what a quit does there: it runs Std_Quit, then
closes the main window. Each is tried once.

What is asserted:
  - the quit was tried inside the restore, with the document loading;
  - Std_Quit was refused there, by name ("Std_Quit was not run: ...");
  - the main window's close there was refused (the window stays, the
    document opens);
  - the document opened with every object.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Scored against the tree before the change: see the commit
message.
"""
import os
import re
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PATH = os.path.join(OUT, "quit-restoring.FCStd")
OBJECTS = 5
GATE = re.compile(r"Std_Quit was not run: (.*)")

PROXY = r'''
import FreeCAD

TRIED = {}


class QuitProbe:
    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        if TRIED or not FreeCAD.GuiUp:
            return None
        import FreeCADGui
        active = FreeCAD.ActiveDocument
        loading = [d.Name for d in FreeCAD.listDocuments().values() if d.LiveImport]
        TRIED["active"] = active.Name if active else None
        TRIED["loading"] = loading
        TRIED["quit"] = True
        FreeCADGui.runCommand("Std_Quit")
        TRIED["after_quit"] = FreeCADGui.getMainWindow().isVisible()
        FreeCADGui.getMainWindow().close()
        TRIED["after_close"] = FreeCADGui.getMainWindow().isVisible()
        return None
'''

MAKER = r"""
import sys
sys.path.insert(0, %r)
import FreeCAD
import quit_probe

doc = FreeCAD.newDocument("QuitRestoring")
for k in range(%d):
    obj = doc.addObject("App::FeaturePython", "Probe%%d" %% k)
    quit_probe.QuitProbe(obj)
doc.recompute()
doc.saveAs(%r)
print("MADE")
"""

said = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    m = GATE.search(msg)
    if m:
        said.append(m.group(1).strip()[:160])


def finish():
    note("DONE")
    QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        with open(os.path.join(OUT, "quit_probe.py"), "w", encoding="utf-8") as f:
            f.write(PROXY)
        sys.path.insert(0, OUT)
        from freecad import hiddenprocess
        script = os.path.join(OUT, "make_quit_restoring.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(MAKER % (OUT, OBJECTS, PATH))
        cmd = FreeCAD.ConfigGet("ExeName") + "Cmd"
        exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd + ".exe")
        if not os.path.exists(exe):
            exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd)
        proc = hiddenprocess.run([exe, script], capture_output=True, text=True, timeout=300)
        if not check("the file was made headless", os.path.exists(PATH),
                     "rc %s %s" % (proc.returncode, proc.stderr[-500:])):
            finish()
            return
        import quit_probe
        FreeCAD.Console.AttachObserver(observe)
        doc = FreeCAD.openDocument(PATH)
        tried = quit_probe.TRIED
        note("INFO inside the restore: %s" % tried)
        check("the quit was tried inside the restore, with the document loading",
              tried.get("quit") and doc.Name in tried.get("loading", []), tried)
        check("Std_Quit was refused there, by name",
              tried.get("after_quit") and any("still loading" in s for s in said), said)
        check("the main window's close there was refused", tried.get("after_close") is True,
              tried.get("after_close"))
        names = [o.Name for o in doc.Objects]
        check("the document opened with every object", len(names) == OBJECTS, names)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


QtCore.QTimer.singleShot(1500, run)
