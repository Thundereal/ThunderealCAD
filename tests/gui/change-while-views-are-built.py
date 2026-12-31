# SPDX-License-Identifier: LGPL-2.1-or-later
"""A change made before a document's views are built counts as one (register 1548).

The view providers of a file just opened are built bit by bit, after the opening. In that time the
document's mark for "changed" was refused, and the end of the building set it to what the opening
had left. A document open in part, for a link to it, that was changed then and opened by itself
was read again, and the change was gone without a word.

The building is held back (View/TestDrainHoldMS), so that all is done before it. Claims, for a part
that a host links to and that is open in part:
  1. changed, then opened by itself at once: the change is there, and the part as it was open;
  2. changed, the views built since: it is marked as changed, and opened by itself it stays;
  3. not changed, neither it nor its host is marked, and opened by itself it is whole;
  4. changed and undone: what the window says is what the document says;
  5. changed, and all is closed before they are built: the question comes and names it.
And for one opened by itself: changed before, it is marked after; saved before, it is not; only
opened, it is not, nor is an older file, whose looks are taken over as the views are built. While
they are not built it says so too, to all who ask: closing all names it, Save All saves it, and
saving an assembly saves its changed part.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
HOLD = 2500
STATE = {"done": False, "boxes": []}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def close_boxes():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            STATE["boxes"].append(w.text())
            yes = w.button(QtWidgets.QMessageBox.Yes)
            if yes:
                yes.click()
            else:
                w.done(int(QtWidgets.QMessageBox.Discard))
    if not STATE["done"]:
        QtCore.QTimer.singleShot(200, close_boxes)


def close_all():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    settle(0.3)


def built():
    """Till the views are"""
    settle(HOLD / 1000 + 2.5)


def marked(doc):
    return FreeCADGui.getDocument(doc.Name).Modified


def files(ext):
    far, host = (os.path.join(OUT, n + ext[1] + ext).replace("\\", "/") for n in ("far", "host"))
    doc = FreeCAD.newDocument("Far")
    doc.addObject("Part::Box", "Target").Length = 5
    doc.addObject("Part::Box", "Other")
    doc.recompute()
    doc.saveAs(far)
    near = FreeCAD.newDocument("Host")
    near.addObject("App::Link", "Link").LinkedObject = doc.Target
    near.recompute()
    near.saveAs(host)
    close_all()
    return far, host


def in_part(ext, far, host):
    def part():
        close_all()
        found = FreeCAD.openDocument(host).Link.LinkedObject.Document
        if not found.Partial:
            raise RuntimeError("the part is open whole")
        return found

    doc = part()
    doc.Target.Length = 7
    again = FreeCAD.openDocument(far)
    check(ext + " 1. changed and opened by itself at once, the change is there",
          again.Target.Length.Value == 7 and again.Partial, (again.Target.Length, again.Partial))
    doc = part()
    doc.Target.Length = 8
    built()
    check(ext + " 2. changed, it is marked once the views are built", marked(doc))
    again = FreeCAD.openDocument(far)
    check(ext + " 2. and opened by itself the change is there", again.Target.Length.Value == 8,
          again.Target.Length)
    doc = part()
    assembly = FreeCAD.ActiveDocument
    early = marked(doc), marked(assembly)
    built()
    late = marked(doc), marked(assembly)
    check(ext + " 3. not changed, it is not marked", not early[0] and not late[0])
    check(ext + " 3. nor is what links to it, only opened", not early[1] and not late[1],
          (assembly.Label, early[1], late[1]))
    again = FreeCAD.openDocument(far)
    check(ext + " 3. and opened by itself it is whole",
          not again.Partial and again.getObject("Other") is not None)
    doc = part()
    doc.UndoMode = 1
    doc.openTransaction("Longer")
    doc.Target.Length = 9
    doc.commitTransaction()
    doc.undo()
    length = doc.Target.Length.Value
    built()
    kept = FreeCAD.openDocument(far).Partial
    check(ext + " 4. changed and undone: marked if, and only if, it is kept as changed",
          length == 5 and marked(FreeCAD.getDocument(doc.Name) if kept else
                                 FreeCAD.openDocument(far)) == kept, (length, kept))
    doc = part()
    doc.Label = "ThePart"
    doc.Target.Length = 6
    STATE["boxes"] = []
    FreeCADGui.runCommand("Std_CloseAllWindows")
    settle(1)
    check(ext + " 5. all closed before the views are built: asked, by its name",
          any("ThePart" in text for text in STATE["boxes"]), STATE["boxes"])


def by_itself(ext, far):
    close_all()
    doc = FreeCAD.openDocument(far)
    doc.Target.Length = 11
    built()
    check(ext + " by itself: changed before the views are built, it is marked", marked(doc))
    close_all()
    doc = FreeCAD.openDocument(far)
    doc.Target.Length = 12
    doc.save()
    built()
    check(ext + " by itself: changed and saved before, it is not", not marked(doc))
    close_all()
    doc = FreeCAD.openDocument(far)
    length = doc.Target.Length.Value
    built()
    check(ext + " by itself: only opened, it is not", length == 12 and not marked(doc), length)


def before_they_are_built(ext, far, host):
    """What is asked while the views of documents open whole are not built"""
    close_all()
    doc = FreeCAD.openDocument(far)
    before = marked(doc)
    doc.Target.Length = 13
    check(ext + " whole: marked at once when changed, not before", marked(doc) and not before,
          (before, marked(doc)))
    label = doc.Label
    STATE["boxes"] = []
    FreeCADGui.runCommand("Std_CloseAllWindows")
    settle(1)
    check(ext + " whole: closing all names it", any("'%s'" % label in t for t in STATE["boxes"]),
          STATE["boxes"])

    def stored():
        close_all()
        # What is saved from the window is a .TStd, beside a file of the format before
        return FreeCAD.openDocument(far[:-len(ext)] + ".TStd").Target.Length.Value

    close_all()
    STATE["boxes"] = []
    FreeCAD.openDocument(far).Target.Length = 14
    FreeCADGui.runCommand("Std_SaveAll")
    length = stored()
    check(ext + " whole: Save All saves it", length == 14, (length, STATE["boxes"]))
    close_all()
    STATE["boxes"] = []
    part = FreeCAD.openDocument(far)
    assembly = FreeCAD.openDocument(host)
    part.Target.Length = 15
    FreeCAD.setActiveDocument(assembly.Name)
    FreeCADGui.runCommand("Std_Save")
    length = stored()
    check(ext + " whole: saving the assembly saves its changed part", length == 15,
          (length, STATE["boxes"]))


def older():
    folder = os.path.dirname(os.path.abspath(os.environ.get("GT_SCRIPT") or __file__))
    for name in ("LooksByUpstream114", "LooksByFork2025"):
        close_all()
        path = os.path.join(folder, "..", "..", "data", "tests", name + ".FCStd")
        doc = FreeCAD.openDocument(os.path.realpath(path).replace("\\", "/"))
        built()
        check("an older file, %s: only opened, it is not marked" % name, not marked(doc),
              len(doc.Objects))


def run():
    try:
        prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        prefs.SetInt("AutoSaveTimeout", 0)
        prefs.SetBool("WarnRecomputeOnRestore", False)
        close_boxes()
        for ext in (".TStd", ".FCStd"):
            VIEW.RemInt("TestDrainHoldMS")
            far, host = files(ext)
            VIEW.SetInt("TestDrainHoldMS", HOLD)
            in_part(ext, far, host)
            by_itself(ext, far)
            before_they_are_built(ext, far, host)
        older()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        STATE["done"] = True
        VIEW.RemInt("TestDrainHoldMS")
        close_all()
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
