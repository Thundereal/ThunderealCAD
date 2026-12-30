"""An import is an undo step with what it brought in it, and a crash after it loses nothing (1485).

File > Import marks the document as one being restored while the file is read, and what is written
to such a document was recorded nowhere: the undo of "Import" left all its objects there, a
version restored from before it kept them, and the log had no row that made them -- so a crash
before the next save lost them without a word. A glTF or an IGES opened was lost in the same way.
Claims:
  - STEP, IGES, glTF, BREP, STL, OBJ and CSG by Import: undo takes away what came and only that,
    redo gives it back as it was: names, labels, volumes, colours, groups, placements;
  - what an importer puts into a Part and a group that were there, with objects of their own, is
    out of them after the undo and in them after the redo;
  - a version restored from before the import, and a branch without it, are without it;
  - an import that fails midway is one step too, its half goes with one undo, and the next edit
    is a step of its own; a file that gives nothing leaves no step;
  - the program ended hard after an import, also into a container, after an edit that followed one,
    and after STEP, IGES or glTF by Open: recovered, each document is what it was;
  - ended hard in the middle of an import: what was there before it is there.
"""
import json
import os
import subprocess
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from freecad import hiddenprocess
from PySide import QtCore, QtWidgets

OUT = os.environ.get("IMPORT_STEP_OUT") or os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PREFERENCES = "User parameter:BaseApp/Preferences/"
RED = (1.0, 0.0, 0.0)

HALF = '''# Brings one box and fails, or ends the program there; or brings nothing, or all into containers
import os
import FreeCAD

def insert(path, name):
    if "nothing" in path:
        raise RuntimeError("nothing in it")
    if "within" in path:
        doc = FreeCAD.getDocument(name)
        doc.Holder.addObject(doc.addObject("Part::Box", "New"))
        doc.Folder.addObject(doc.addObject("Part::Cylinder", "Round"))
        return
    FreeCAD.getDocument(name).addObject("Part::Box", "Half")
    if "ends" in path:
        os._exit(0)
    raise RuntimeError("the second half is missing")
'''


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + ascii(detail) if detail != "" else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def path(name):
    return os.path.join(OUT, name).replace("\\", "/")


def close():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    pump(0.3)


def content(doc):
    """{name: what an object is}"""
    found = {}
    for obj in doc.Objects:
        shape = getattr(obj, "Shape", None)
        volume = 0
        if shape is not None and not shape.isNull():
            volume = round(shape.Volume, 3)
        mesh = getattr(obj, "Mesh", None)
        if mesh is not None:
            volume = round(mesh.Volume, 3)
        place = getattr(obj, "Placement", FreeCAD.Placement()).Base
        looks = getattr(obj.ViewObject, "ShapeAppearance", ())
        colours = sorted({tuple(round(c, 2) for c in look.DiffuseColor[:3]) for look in looks})
        group = [o.Name for o in getattr(obj, "Group", ())]
        found[obj.Name] = [obj.Label, obj.TypeId, volume, list(place), colours, group]
    return json.loads(json.dumps(found))


def compare(what, got, wanted):
    if got == wanted:
        return check(what, True)
    names = sorted(set(got) ^ set(wanted))
    other = [(n, got[n], wanted[n]) for n in got if n in wanted and got[n] != wanted[n]]
    return check(what, False, ("there or not", names, "other", other[:3]))


def ours(name="Ours"):
    doc = FreeCAD.newDocument(name)
    doc.UndoMode = 1
    doc.recompute()
    pump(0.5)
    doc.openTransaction("Mine")
    doc.addObject("Part::Box", "Mine")
    doc.recompute()
    doc.commitTransaction()
    pump(0.3)
    return doc


def files():
    import ImportGui
    import Mesh
    import Part

    doc = FreeCAD.newDocument("Source")
    boxes = []
    for i in range(3):
        box = doc.addObject("Part::Box", "Box%d" % i)
        box.Label = "Part number %d" % i
        box.Placement.Base.x = 20 * i
        box.ViewObject.ShapeColor = RED if i else (0.0, 0.0, 1.0)
        boxes.append(box)
    doc.recompute()
    pump(0.5)
    made = []
    for name in ("three.step", "three.iges", "three.glb"):
        ImportGui.export(boxes, path(name))
        made.append(path(name))
    Part.makeCompound([box.Shape for box in boxes]).exportBrep(path("three.brep"))
    made.append(path("three.brep"))
    for name in ("three.stl", "three.obj"):
        Mesh.export(boxes, path(name))
        made.append(path(name))
    with open(path("two.csg"), "w") as f:
        f.write("group() { cube(size = [10, 10, 10], center = false); sphere(r = 3); }\n")
    made.append(path("two.csg"))
    close()
    return made


def module():
    folder = os.path.join(OUT, "modules")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "halfway.py"), "w", encoding="utf-8") as f:
        f.write(HALF)
    sys.path.insert(0, folder)
    FreeCAD.addImportType("Test (*.halfway)", "halfway")
    for name in ("fails", "nothing", "ends", "within"):
        with open(path(name + ".halfway"), "w") as f:
            f.write("\n")


def containers(name="Ours"):
    """A document with a Part, the active one, and a group, each holding an object"""
    doc = ours(name)
    doc.openTransaction("Containers")
    doc.addObject("App::Part", "Holder").addObject(doc.addObject("Part::Box", "Held"))
    doc.addObject("App::DocumentObjectGroup", "Folder").addObject(doc.Mine)
    doc.recompute()
    doc.commitTransaction()
    FreeCADGui.getDocument(doc.Name).ActiveView.setActiveObject("part", doc.Holder)
    pump(0.5)
    return doc


def boxes_away():
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QMessageBox):
        if box.isVisible():
            box.accept()


def steps(made):
    for file in made:
        name = os.path.basename(file)
        doc = ours()
        before = content(doc)
        FreeCADGui.insert(file, doc.Name)
        pump(0.7)
        after = content(doc)
        check(name + ": something came", len(after) > len(before), len(after))
        check(name + ": its step", doc.UndoNames[:1] == ["Import"], doc.UndoNames)
        doc.undo()
        pump(0.3)
        compare(name + ": undone, ours alone is there", content(doc), before)
        doc.redo()
        pump(0.3)
        compare(name + ": redone, all as it was", content(doc), after)
        close()

    doc = containers()
    before = content(doc)
    FreeCADGui.insert(path("within.halfway"), doc.Name)
    pump(0.7)
    after = content(doc)
    held = [o.Name for o in doc.Holder.Group], [o.Name for o in doc.Folder.Group]
    check("into containers: in them", held == (["Held", "New"], ["Mine", "Round"]), held)
    check("into containers: one step", doc.UndoNames[:2] == ["Import", "Containers"], doc.UndoNames)
    doc.undo()
    pump(0.3)
    compare("into containers: undone, they hold what they held", content(doc), before)
    doc.redo()
    pump(0.3)
    compare("into containers: redone", content(doc), after)
    close()

    doc = ours()
    doc.saveAs(path("versions.TStd"))
    pump(1.0)
    before = content(doc)
    version = doc.snapshotTransactionLog()
    here = doc.getTransactionBranches()[0]["name"]
    doc.createTransactionBranch("side")
    FreeCADGui.insert(made[0], doc.Name)
    pump(1.0)
    after = content(doc)
    doc.switchTransactionBranch(here)
    pump(1.0)
    compare("a branch without the import", content(doc), before)
    doc.switchTransactionBranch("side")
    pump(1.0)
    compare("the branch with it", content(doc), after)
    doc.restoreTransactionVersion(version)
    pump(1.0)
    compare("the version before it, restored", content(doc), before)
    close()

    doc = ours()
    before = content(doc)
    FreeCADGui.insert(path("fails.halfway"), doc.Name)
    pump(0.3)
    boxes_away()
    check("failed midway: the half is there", doc.getObject("Half") is not None)
    doc.openTransaction("Mine too")
    doc.addObject("Part::Box", "Later")
    doc.commitTransaction()
    named = ["Mine too", "Import", "Mine"]
    check("failed midway: the next edit is its own step", doc.UndoNames == named, doc.UndoNames)
    doc.undo()
    doc.undo()
    compare("failed midway: undone", content(doc), before)
    FreeCADGui.insert(path("nothing.halfway"), doc.Name)
    pump(0.3)
    check("a file that gives nothing: no step", doc.UndoNames == ["Mine"], doc.UndoNames)
    close()


def crash(made):
    """In a program of its own: imports, tells what is there, and ends in the middle of one"""
    module()
    told = {}

    def tell(what, doc):
        told[what] = {"dir": doc.TransientDir, "content": content(doc)}

    for file in made[:3] + [made[4]]:
        name = os.path.basename(file)
        doc = ours("Imported")
        doc.saveAs(path("imported %d.TStd" % len(told)))
        FreeCADGui.insert(file, doc.Name)
        pump(1.0)
        tell(name + " imported", doc)
    doc = containers("Within")
    doc.saveAs(path("within.TStd"))
    FreeCADGui.insert(path("within.halfway"), doc.Name)
    pump(1.0)
    doc.recompute()
    tell("an import into containers", doc)
    doc = ours("Edited")
    doc.saveAs(path("edited.TStd"))
    FreeCADGui.insert(made[0], doc.Name)
    pump(1.0)
    doc.openTransaction("Longer")
    doc.Mine.Length = 20
    doc.recompute()
    doc.commitTransaction()
    tell("an edit after an import", doc)
    for file in made[:3]:
        old = set(FreeCAD.listDocuments())
        FreeCADGui.open(file)
        pump(1.5)
        new = set(FreeCAD.listDocuments()) - old
        tell(os.path.basename(file) + " opened", FreeCAD.getDocument(new.pop()))
    doc = ours("Middle")
    doc.saveAs(path("middle.TStd"))
    tell("in the middle of an import", doc)
    with open(path("told.json"), "w", encoding="utf-8") as f:
        json.dump(told, f)
    # what the log has to write is on the disk by then (CrashRecovery's measure: 0.1 s and more)
    pump(5.0)
    FreeCADGui.insert(path("ends.halfway"), doc.Name)


def recovered():
    home = os.path.join(OUT, "home of the crash")
    temp = os.path.join(home, "temp")
    os.makedirs(temp)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GT_")}
    env.pop("FREECAD_USER_DATA", None)
    env.update(FREECAD_USER_HOME=home, FREECAD_USER_TEMP=temp, TEMP=temp, TMP=temp, TMPDIR=temp)
    env["IMPORT_STEP_OUT"] = OUT
    program = QtCore.QCoreApplication.applicationFilePath()
    quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    run = hiddenprocess.Popen([program, os.path.abspath(__file__)], env=env, **quiet)
    end = time.monotonic() + 200
    while run.poll() is None and time.monotonic() < end:
        pump(0.2)
    if run.poll() is None:
        run.kill()
        check("the program that is to crash ended", False)
    if not check("it had told what it had", os.path.exists(path("told.json"))):
        return
    with open(path("told.json"), encoding="utf-8") as f:
        told = json.load(f)
    for what, was in told.items():
        doc = FreeCAD.recoverDocument(was["dir"])
        pump(1.0)
        compare("a crash, " + what + ": all is back", content(doc), was["content"])
        close()


def main():
    FreeCAD.ParamGet(PREFERENCES + "Document").SetInt("TransactionLog", 2)
    if "IMPORT_STEP_OUT" in os.environ:
        names = ("three.step", "three.iges", "three.glb", "three.brep", "three.stl")
        crash([path(name) for name in names])
        return
    made = files()
    module()
    steps(made)
    recovered()


def run():
    try:
        main()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    note("DONE")
    os._exit(0)


QtCore.QTimer.singleShot(1500, run)
