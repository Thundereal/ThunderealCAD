"""A class or a function a file names, found in the program and its addons.

A document, or a file imported, names by module and name what is made or
called for an object of it (register 1353). Four places:

  - an IFC file with an object's FreeCAD properties, from the IFC explorer: the
    class of its Proxy;
  - a BIM reinforcement bar: the module whose dialog edits it;
  - a CAM operation: the page of its panel;
  - a CAM job's stock: the function that opens its editor.

Each with a name as the program writes it.

  scripts/gui-test.sh tests/gui/names-in-a-file.py /tmp/names
"""

import json
import os
import re
import sys
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
V = App.Vector

ADDON = """
import names_noted
def editDialog(vobj):
    names_noted.seen.append("its dialog")
"""


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=400):
    timer = QtCore.QElapsedTimer()
    timer.start()
    while timer.elapsed() < ms or Gui.isBuildingVisuals():
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def modules():
    """The folder of an addon, where Python looks"""
    addon = os.path.join(OUT, "Addon")
    os.makedirs(addon, exist_ok=True)
    for name, text in (("names_bar", ADDON), ("names_noted", "seen = []\n")):
        with open(os.path.join(addon, name + ".py"), "w") as f:
            f.write(text)
    sys.path.insert(0, addon)
    App.__ModDirs__.append(addon)
    import names_noted
    return names_noted.seen


def shut():
    if Gui.ActiveDocument:
        Gui.ActiveDocument.resetEdit()
    settle(200)
    if Gui.Control.activeDialog():
        Gui.Control.closeDialog()
        settle(200)


def bar(seen):
    import Arch
    doc = App.newDocument("Bar")
    rebar = Arch.makeRebar(diameter=10, amount=1)
    if rebar is None:
        rebar = doc.addObject("Part::FeaturePython", "Rebar")
        import ArchRebar
        ArchRebar._Rebar(rebar)
        ArchRebar._ViewProviderRebar(rebar.ViewObject)
    settle()
    del seen[:]
    rebar.ViewObject.RebarShape = "names_bar"
    Gui.ActiveDocument.setEdit(rebar)
    settle()
    check("a bar, an addon's shape: its dialog is opened", seen == ["its dialog"], seen)
    shut()
    App.closeDocument(doc.Name)


def ifc(_):
    import Arch
    import ifcopenshell
    from importers import exportIFC, importIFC
    arch = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Arch")
    arch.SetBool("IfcExportFreeCADProperties", True)
    arch.SetBool("IfcImportFreeCADProperties", True)
    arch.SetBool("ifcShowDialog", False)
    doc = App.newDocument("Wall")
    wall = Arch.makeWall(None, length=1000, width=200, height=500)
    doc.recompute()
    settle()
    path = os.path.join(OUT, "wall.ifc")
    exportIFC.export([wall], path)
    App.closeDocument(doc.Name)
    with open(path) as f:
        text = f.read()
    names = re.findall(r"<class ''[\w.]+''>", text)
    if not check("an IFC file: it names the wall's classes",
                 "<class ''ArchWall._Wall''>" in names, names):
        return

    def walls():
        return [o for o in App.ActiveDocument.Objects if o.isDerivedFrom("Part::FeaturePython")
                and o.Name.startswith("Wall")]

    def read(file):
        if App.ActiveDocument:
            App.closeDocument(App.ActiveDocument.Name)
        doc = App.newDocument("Read")
        # As the IFC explorer does, with the file it has open: a file by its
        # name goes to the importer for many cores, which reads none of this
        importIFC.insert(ifcopenshell.open(file), doc.Name)

    read(path)
    settle()
    made = walls()
    check("an IFC file, as written: the wall has its class",
          len(made) == 1 and type(made[0].Proxy).__name__ == "_Wall",
          [(o.Name, o.TypeId, type(getattr(o, "Proxy", None))) for o in App.ActiveDocument.Objects])
    App.closeDocument(App.ActiveDocument.Name)


def cam(_):
    from Path.Main.Gui import Job as PathJobGui
    import Path.Op.Gui.Profile as PathProfileGui
    Gui.activateWorkbench("CAMWorkbench")
    settle()
    doc = App.newDocument("Cam")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    job = PathJobGui.Create([box], openTaskPanel=False)
    doc.recompute()
    settle()
    from Path.Op import Profile
    from Path.Op.Gui import Base as PathOpGui
    op = Profile.Create("Profile", parentJob=job)
    op.ViewObject.Proxy = PathOpGui.ViewProvider(op.ViewObject, PathProfileGui.Command.res)
    op.ViewObject.Proxy.deleteOnReject = False
    doc.recompute()
    settle()

    def saved(proxy):
        """What the document has of it, read back"""
        proxy.loads(json.loads(json.dumps(proxy.dumps())))

    def opened(within=0):
        timer = QtCore.QElapsedTimer()
        timer.start()
        while not Gui.Control.activeDialog() and timer.elapsed() < within:
            settle(100)
        return bool(Gui.Control.activeDialog())

    saved(op.ViewObject.Proxy)
    Gui.ActiveDocument.setEdit(op)
    settle()
    check("an operation, as saved: its panel is open", opened(5000))
    shut()

    stock = job.Stock.ViewObject
    saved(stock.Proxy)
    Gui.ActiveDocument.setEdit(job.Stock)
    settle()
    check("a stock, as saved: the job's panel is open", opened(5000))
    shut()
    App.closeDocument(doc.Name)


def run():
    seen = modules()
    Gui.activateWorkbench("BIMWorkbench")
    settle(1500)
    for case in (bar, ifc, cam):
        try:
            case(seen)
        except Exception:
            check("%s: the case ran" % case.__name__, False,
                  traceback.format_exc()[-700:].replace("\n", " / "))
            shut()


def start():
    try:
        run()
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc())
    note("DONE")
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    Gui.getMainWindow().close()
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(2500, start)
