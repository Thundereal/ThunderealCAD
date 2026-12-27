"""What a tool shows while it runs is in no file and no undo step (register 1232).

Several tools put an object into the document to show what they are about to
make, and remove it as they end. Saved in between -- by the user, by the
autosave, or as what a session that crashed is recovered from -- the object
was in the file, and nothing ever removed it there: Draft's was not even in
the tree. Each tool now makes it as a preview (Document.addObject() with
preview=True; what a preview is is tested in Mod/Test/PreviewObjects.py).

Claims, for each tool:
  - as it runs, its object is there, and is a preview;
  - a copy of the document saved then has every object but that one, and so
    has the list of view providers in it;
  - its making is no undo step;
  - ended without a result, it leaves no object and no step, and a document
    that was saved is still unmodified.

Draft's Line and BIM's Leader are run as commands, BIM's cut plane and
covering and CAM's inspection by their panels. BIM's IFC explorer and CAM's
simulator are given what their windows would have given them, as no file
dialog and no job is wanted here: made is what their own code makes.
"""
import os
import re
import time
import traceback
import types
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + ascii(detail) if detail != "" else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def names(doc):
    return [o.Name for o in doc.Objects]


def in_file(path):
    """The names of the objects in it, and of those with a view provider"""
    with zipfile.ZipFile(path) as z:
        doc = z.read("Document.xml").decode("utf-8")
        gui = z.read("GuiDocument.xml").decode("utf-8")
    objects = doc[doc.index("<Objects"):doc.index("</Objects>")]
    return (sorted(set(re.findall(r'<Object type="[^"]*" name="([^"]*)"', objects))),
            sorted(set(re.findall(r'<ViewProvider name="([^"]*)"', gui))))


def draft(command):
    def begin(_doc):
        FreeCADGui.runCommand(command, 0)
        pump(0.4)
        return FreeCAD.activeDraftCommand.finish
    return begin


def cut_plane(doc):
    from bimcommands.BimCutPlane import CutPlaneTaskPanel

    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Box")
    FreeCADGui.Selection.addSelection(doc.Name, "Cutter", "Face1")
    panel = CutPlaneTaskPanel()
    FreeCADGui.Control.showDialog(panel)

    def end():
        panel.reject()
        FreeCADGui.Control.closeDialog()
        FreeCADGui.Selection.clearSelection()
    return end


def covering(doc):
    import ArchCoveringGui

    doc.openTransaction("Create Covering")  # as the command does
    panel = ArchCoveringGui.ArchCoveringTaskPanel()
    FreeCADGui.Control.showDialog(panel)
    return panel.reject


def ifc_explorer(_doc):
    import ifcopenshell
    from bimcommands.BimIfcExplorer import BIM_IfcExplorer

    tool = BIM_IfcExplorer()
    tool.ifc = ifcopenshell.file()
    tool.products, tool.omeshes, tool.mesh, tool.currentmesh = [], {}, None, None
    tool.toggleMesh(True)
    return tool.close


def inspect(doc):
    from Path.Main.Gui import Inspect

    dialog = Inspect.GCodeEditorDialog(doc.Moves)
    dialog.show()
    return lambda: dialog.done(0)


def simulator(doc):
    import PathSimulator
    from Path.Main.Gui import Simulator

    tool = Simulator.PathSimulation()
    tool.isVoxel = True
    tool.voxSim = PathSimulator.PathSim()
    tool.jobs = [types.SimpleNamespace(Stock=doc.Box)]
    combo = types.SimpleNamespace(currentIndex=lambda: 0)
    none = types.SimpleNamespace(count=lambda: 0)
    tool.taskForm = types.SimpleNamespace(
        form=types.SimpleNamespace(comboJobs=combo, listOperations=none))
    tool.SimulateMill()

    def end():  # as cancel() does, but for what is shown in the panel
        tool.RemoveTool()
        tool.RemoveMaterial()
    return end


# the tool, how many previews it has, the objects it has beside them that are
# none: the simulator's cut material stays in the document after OK
TOOLS = [
    ("Draft_Line", draft("Draft_Line"), 1, []),
    ("BIM_Leader", draft("BIM_Leader"), 1, []),
    ("BIM's cut plane", cut_plane, 1, []),
    ("BIM's covering", covering, 1, []),
    ("BIM's IFC explorer", ifc_explorer, 1, []),
    ("CAM's inspection", inspect, 1, []),
    ("CAM's simulator", simulator, 2, ["CutMaterial"]),
]


def with_objects():
    doc = FreeCAD.newDocument("Previews")
    doc.UndoMode = 1
    doc.openTransaction("Objects")
    doc.addObject("Part::Box", "Box")
    cutter = doc.addObject("Part::Box", "Cutter")
    cutter.Placement.Base.x = 5
    moves = doc.addObject("Path::Feature", "Moves")
    import Path

    moves.Path = Path.Path([Path.Command("G0 X0 Y0 Z5"), Path.Command("G1 X9 Y0 Z0 F10")])
    doc.recompute()
    doc.commitTransaction()
    doc.saveAs(os.path.join(OUT, "whole.FCStd"))
    pump(0.4)
    return doc


def one(number, what, begin, count, others):
    doc = with_objects()
    gui = FreeCADGui.getDocument(doc.Name)
    real = names(doc)
    steps = doc.UndoNames
    check("%s: before it, the document is saved" % what, not gui.Modified)
    end = begin(doc)
    pump(0.4)
    new = [o for o in doc.Objects if o.Name not in real and o.Name not in others]
    # getattr: before there was a mark, none is one
    check("%s: running, it shows %d object(s), all previews" % (what, count),
          len(new) == count and all(getattr(o, "Preview", False) for o in new),
          [(o.Name, getattr(o, "Preview", None)) for o in new])
    if not others:
        check("%s: running, it adds no step" % what, doc.UndoNames == steps, doc.UndoNames)
        check("%s: running, the document is still saved" % what, not gui.Modified)
    path = os.path.join(OUT, "copy%d.FCStd" % number)
    doc.saveCopy(path)
    objects, providers = in_file(path)
    want = sorted(real + others)
    check("%s: a copy saved then has all but the previews" % what, objects == want, objects)
    check("%s: and so has its list of view providers" % what, providers == want, providers)
    # saved while it runs: ending the tool is then no change of the file either
    # (a copy alone marks the document as changed)
    doc.save()
    pump(0.2)
    end()
    pump(0.6)
    check("%s: ended, no object is left" % what, names(doc) == real, names(doc))
    if not others:
        check("%s: ended, no step is left" % what, doc.UndoNames == steps, doc.UndoNames)
        check("%s: ended, the document is still saved" % what, not gui.Modified)
    FreeCAD.closeDocument(doc.Name)
    pump(0.3)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Draft").SetBool(
            "ContinueMode", False)
        # BIM's welcome, a modal box, comes with its first use in a new profile
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/BIM").SetBool("FirstTime", False)
        FreeCADGui.activateWorkbench("BIMWorkbench")
        FreeCADGui.activateWorkbench("DraftWorkbench")
        pump(0.5)
        for number, (what, begin, count, others) in enumerate(TOOLS):
            try:
                one(number, what, begin, count, others)
            except Exception:
                check("%s: runs" % what, False, traceback.format_exc())
                FreeCADGui.Control.closeDialog()
                for name in list(FreeCAD.listDocuments().keys()):
                    FreeCAD.closeDocument(name)
                pump(0.3)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
