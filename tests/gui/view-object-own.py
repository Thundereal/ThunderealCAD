"""An object made by copying another's properties keeps its own view object.

DocumentObject.ViewObject is a property in this fork (it carries expression
binding of view properties); upstream it is an attribute, never listed. A
loop copying every listed property from one object to another handed the
target the source's view provider: BIM's covering panel copied its hidden
template's onto each covering it made, and the template's view provider was
gone with it -- the covering's ViewObject was a dead wrapper, a texture set
on it raised "Cannot access attribute 'RootNode' of deleted object" and
never showed. ViewObject is now not in Python's PropertiesList, and Python
cannot assign it. Claims, through the commands a user runs:
  - BIM_Covering on a face, OK: the covering's ViewObject is live and is its
    own; a texture set on it reaches its own scene; no ReferenceError;
  - the same with Continue ticked;
  - undo takes the covering away and redo brings it back, its ViewObject
    live and its own, and a texture still reaches it;
  - BIM_Unclone on a component cloned from a wall, a face of it selected:
    the command runs to its end (Part's shape cache, which the selection
    gives the clone, is not in PropertiesList for its copy loop to meet);
    the wall made in its place has its own view object, not the original
    wall's, sits in the clone's parent, takes its label and placement, and
    the clone is gone;
  - CAM's copy of a tool controller (Controller.copyTC): the copy has its
    own view object, not the original controller's;
  - what ViewObject is a property for still works: an expression reads
    Box.ViewObject.Transparency, and reads its change when recomputed.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
IMAGE = os.path.join(FreeCAD.getResourceDir(), "Mod", "BIM", "Resources", "icons", "banner.png")
if not os.path.exists(IMAGE):
    IMAGE = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "src", "Mod",
                         "BIM", "Resources", "icons", "banner.png")

reported = []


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


failed = []


def observe(notifier, msg, level):
    if "Running the Python command 'BIM_Unclone' failed" in msg:
        failed.append(msg.strip()[:200])
    if "ReferenceError" in msg or "deleted object" in msg:
        reported.append(msg.strip().splitlines()[-1][:200] if msg.strip() else msg)


def ok_button():
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(QtWidgets.QDialogButtonBox.Ok)
        if b is not None and b.isVisible():
            return b
    return None


def own(obj):
    """(live, its own): the object's ViewObject answers, and is the view
    provider the Gui document keeps for it"""
    v = obj.ViewObject
    try:
        v.RootNode
        live = True
    except ReferenceError:
        live = False
    gv = FreeCADGui.getDocument(obj.Document.Name).getObject(obj.Name)
    return live, v is gv


def textured(obj):
    import pivy.coin as coin

    gv = FreeCADGui.getDocument(obj.Document.Name).getObject(obj.Name)
    sw = gv.SwitchNode
    for i in range(sw.getNumChildren()):
        c = sw.getChild(i)
        if c.getName().getString() == "FlatRoot":
            return any(isinstance(c.getChild(k), coin.SoTexture2)
                       for k in range(c.getNumChildren()))
    return False


def coverings(doc, before):
    return [o for o in doc.Objects if o.Name not in before
            and getattr(o, "Proxy", None) is not None
            and type(o.Proxy).__name__ == "_Covering" and o.ViewObject is not None
            and o.Label != "CoveringTemplate"]


def covering_round(doc, box, face, cont, tag):
    before = {o.Name for o in doc.Objects}
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(box, face)
    FreeCADGui.runCommand("BIM_Covering")
    pump(1.0)
    if cont:
        boxes = [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QCheckBox)
                 if w.isVisible() and "ontinue" in w.text()]
        check(tag + ": the Continue box is there", len(boxes) == 1, len(boxes))
        for w in boxes:
            w.setChecked(True)
    b = ok_button()
    if not check(tag + ": the task dialog's OK is there", b is not None):
        return None
    b.click()
    pump(1.0)
    made = coverings(doc, before)
    if not check(tag + ": one covering made", len(made) == 1, [o.Name for o in made]):
        return None
    cov = made[0]
    live, mine = own(cov)
    check(tag + ": its ViewObject is live and its own", live and mine, (live, mine))
    cov.TextureImage = IMAGE
    doc.recompute()
    pump(0.3)
    check(tag + ": a texture set on it reaches its own scene", textured(cov))
    return cov


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/BIM").SetBool(
            "FirstTime", False)
        FreeCAD.Console.AttachObserver(observe)
        FreeCADGui.activateWorkbench("BIMWorkbench")
        check("the texture image is there", os.path.exists(IMAGE), IMAGE)
        doc = FreeCAD.newDocument("ViewObjectOwn")
        box = doc.addObject("Part::Box", "Box")
        box.Length = box.Width = 2000
        doc.recompute()
        pump(0.5)

        cov = covering_round(doc, box, "Face6", False, "covering")
        covering_round(doc, box, "Face1", True, "covering, Continue")
        FreeCADGui.Control.closeDialog()
        pump(0.5)

        # undo and redo the first covering's making
        if cov is not None:
            name = cov.Name
            while doc.UndoCount and doc.getObject(name) is not None:
                doc.undo()
                pump(0.3)
            check("undo takes the covering away", doc.getObject(name) is None,
                  doc.UndoNames)
            while doc.RedoCount and doc.getObject(name) is None:
                doc.redo()
                pump(0.3)
            back = doc.getObject(name)
            if check("redo brings it back", back is not None, doc.RedoNames):
                live, mine = own(back)
                check("... its ViewObject live and its own", live and mine, (live, mine))
                back.TextureImage = ""
                doc.recompute()
                back.TextureImage = IMAGE
                doc.recompute()
                pump(0.3)
                check("... a texture still reaches its own scene", textured(back))

        # BIM_Unclone: a component cloned from a wall becomes a wall
        import Arch
        import ArchCommands

        wall = Arch.makeWall(length=3000, width=200, height=2500)
        doc.recompute()
        clone = ArchCommands.cloneComponent(wall)
        clone.Placement.Base = FreeCAD.Vector(0, 5000, 0)
        level = doc.addObject("App::DocumentObjectGroup", "Level")
        level.addObject(clone)
        doc.recompute()
        pump(0.3)
        cname, clabel, cplace = clone.Name, clone.Label, FreeCAD.Placement(clone.Placement)
        before = {o.Name for o in doc.Objects}
        FreeCADGui.Selection.clearSelection()
        # a face of it, as a click picks: its shape asked with a subname
        # gives it Part's shape cache, which the unclone's copy loop met
        FreeCADGui.Selection.addSelection(clone, "Face1")
        FreeCADGui.runCommand("BIM_Unclone")
        pump(0.5)
        made = [o for o in doc.Objects if o.Name not in before]
        check("BIM_Unclone runs to its end, no failure on the console", not failed, failed[:2])
        if check("BIM_Unclone makes a wall in the clone's place", len(made) == 1,
                 [o.Name for o in made]):
            new = made[0]
            live, mine = own(new)
            check("... its ViewObject is its own, not the original wall's",
                  live and mine and new.ViewObject is not wall.ViewObject, (live, mine))
            live, mine = own(wall)
            check("... the original wall keeps its own", live and mine, (live, mine))
            check("... the clone's parent now holds the new wall",
                  new in level.Group, [o.Name for o in level.Group])
            check("... and the clone is removed", doc.getObject(cname) is None,
                  [o.Name for o in level.Group])
            check("... the new wall takes the clone's label", new.Label == clabel,
                  (new.Label, clabel))
            check("... and its placement", new.Placement.isSame(cplace, 1e-7),
                  (new.Placement, cplace))

        # CAM: a tool controller copied into a job
        import Path.Main.Job as PathJob
        from Path.Tool import Controller

        job = PathJob.Create("Job", [box])
        doc.recompute()
        pump(0.5)
        tcs = list(job.Tools.Group) if hasattr(job, "Tools") else []
        if not tcs:
            tc = Controller.Create("TC")
            job.Proxy.addToolController(tc)
            tcs = [tc]
        tc = tcs[0]
        copy = Controller.copyTC(tc, job)
        doc.recompute()
        pump(0.5)
        live, mine = own(copy)
        check("CAM's copy of a tool controller has its own ViewObject",
              live and mine and copy.ViewObject is not tc.ViewObject, (live, mine))
        live, mine = own(tc)
        check("... the original controller keeps its own", live and mine, (live, mine))

        # what the property is for: an expression reads a view's property
        # through it (C++ still finds it by name). A change of the view's
        # property does not itself mark the reader for recompute -- the same
        # on main before this, a matter of its own -- so the reader is
        # touched to read it again.
        reader = doc.addObject("App::FeaturePython", "Reader")
        reader.addProperty("App::PropertyFloat", "Seen", "Test")
        reader.setExpression("Seen", "Box.ViewObject.Transparency")
        box.ViewObject.Transparency = 40
        doc.recompute()
        check("an expression reading Box.ViewObject.Transparency reads it",
              abs(reader.Seen - 40) < 1e-9, reader.Seen)
        box.ViewObject.Transparency = 15
        reader.touch()
        doc.recompute()
        check("... and reads its change", abs(reader.Seen - 15) < 1e-9, reader.Seen)

        pump(0.5)
        check("no ReferenceError of a deleted view object on the console", not reported,
              reported[:4])
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        FreeCAD.Console.DetachObserver(observe)
        FreeCADGui.Control.closeDialog()
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
