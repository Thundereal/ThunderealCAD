"""An import of a .cfg into the View group keeps every key the file has (558).

Tools > Edit parameters, Import (and Merge) on the View group, with the
renderer type Legacy stored, lost every key the group had before and the
file has too: the import clears the group, the renderer type's observer
read the group while its Render subgroup was cleared, and the group's
index of its children, built by that read, pointed the import's writes at
released nodes. The value still read back; the group, its export and its
save did not have it.

Run with GT_SEED_CFG naming a user.cfg with the renderer type Legacy and
View/ImportKeep = 1, View/ImportOther = 2. A 3D view is open. Claims:
  - Import of a file with ImportKeep = 5 and ImportAdded = 3: the group has
    both, as its contents and as read, its export too, and not ImportOther;
  - a Merge of that file, then an Import of it: the same.
The run's View settings are put back after each, and its document is
closed unsaved.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ParamImport"
VIEW_PATH = "User parameter:BaseApp/Preferences/View"
FILE = """<?xml version="1.0" encoding="UTF-8" standalone="no" ?>
<FCParameters>
  <FCParamGroup Name="Root">
    <FCInt Name="ImportKeep" Value="5"/>
    <FCInt Name="ImportAdded" Value="3"/>
  </FCParamGroup>
</FCParameters>
"""
STEPS = []


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def view():
    return FreeCAD.ParamGet(VIEW_PATH)


def ints(grp):
    return {n: v for t, n, v in (grp.GetContents() or []) if t == "Integer"}


def judge(what):
    v = view()
    kept = ints(v)
    check("%s: the group has ImportKeep 5 and ImportAdded 3" % what,
          kept.get("ImportKeep") == 5 and kept.get("ImportAdded") == 3, kept)
    check("%s: and reads them" % what,
          v.GetInt("ImportKeep", -1) == 5 and v.GetInt("ImportAdded", -1) == 3,
          (v.GetInt("ImportKeep", -1), v.GetInt("ImportAdded", -1)))
    check("%s: ImportOther, not in the file, is gone" % what,
          "ImportOther" not in kept and v.GetInt("ImportOther", -1) == -1, kept)
    exported = os.path.join(OUT, "export-%s.cfg" % what.split()[0].lower())
    v.Export(exported)
    with open(exported) as f:
        text = f.read()
    check("%s: its export has both" % what,
          '<FCInt Name="ImportKeep" Value="5"/>' in text
          and '<FCInt Name="ImportAdded" Value="3"/>' in text,
          " ".join(text.split())[:300])


def file_path():
    path = os.path.join(OUT, "view-import.cfg")
    with open(path, "w") as f:
        f.write(FILE)
    return path


def backup():
    view().Export(os.path.join(OUT, "view-before.cfg"))


def restore():
    view().Import(os.path.join(OUT, "view-before.cfg"))
    FreeCAD.ParamGet(VIEW_PATH + "/Render").SetString("Type", "Legacy")


def start():
    doc = FreeCAD.newDocument(DOC)
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    check("the renderer type is Legacy (seeded)",
          FreeCAD.ParamGet(VIEW_PATH + "/Render").GetString("Type", "") == "Legacy")
    check("the seeded keys are there", ints(view()).get("ImportKeep") == 1
          and ints(view()).get("ImportOther") == 2, ints(view()))
    backup()


def do_import():
    view().Import(file_path())


def look_import():
    judge("Import")
    restore()


def do_merge_import():
    view().Insert(file_path())
    view().Import(file_path())


def look_merge_import():
    judge("Merge then Import")
    restore()


def finish():
    try:
        if DOC in FreeCAD.listDocuments():
            FreeCAD.closeDocument(DOC)
    except Exception:
        note("ABORT close: " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def run_steps():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def go():
        try:
            fn()
        except Exception:
            note("ABORT %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
        run_steps()

    QtCore.QTimer.singleShot(delay, go)


STEPS.extend([
    (3000, start),
    (1000, do_import), (1000, look_import),
    (1000, do_merge_import), (1000, look_merge_import),
])
run_steps()
