"""A Body made by the way of another command is marked active in the tree.

The user, 2026-12-25: "create a new body explicitly by 'Create body' command will
make the body active. however, when create the body implicit by click any
primitive feature without a body does not make it active". It was active, but
its line in the tree was not marked: the line did not exist yet when the Body
was made active, though the tree is asked for it there and then.

Claims, in a new document, for Create body, for an additive box, a cylinder and a
sketch made with no Body there, and for a script that makes a Body and
activates it at once:
  - the Body is the view's active one, and its line is marked as Create body's:
    bold, with the active object's ground;
  - still so when the panel is closed with OK;
  - a second feature goes into it, nothing asked;
  - let go, the Body's line is not marked any more.
And for another that needs the tree at once: a box made, put in a part container
and selected in one go is selected by its way through the container, as it is a
moment later.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ASKED = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def close_modals():
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        ASKED.append(w.windowTitle())
        w.reject() if hasattr(w, "reject") else w.close()


def press(which):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            settle(0.8)
            return True
    return False


def line(label):
    """(bold, the ground's colour) of the line of that name in the tree"""
    for tree in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if not tree.isVisible():
            continue
        model = tree.model()
        todo = [model.index(i, 0) for i in range(model.rowCount())]
        while todo:
            index = todo.pop()
            if str(index.data()) == label:
                font = index.data(QtCore.Qt.FontRole)
                ground = index.data(QtCore.Qt.BackgroundRole)
                return (bool(font is not None and font.bold()),
                        ground.color().name() if hasattr(ground, "color") else None)
            todo += [model.index(i, 0, index) for i in range(model.rowCount(index))]
    return None


def by_script(doc):
    body = doc.addObject("PartDesign::Body", "Body")
    FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", body, "")


WAYS = (
    ("Create body", lambda doc: FreeCADGui.runCommand("PartDesign_Body", 0)),
    ("an additive box", lambda doc: FreeCADGui.runCommand("PartDesign_CompPrimitiveAdditive", 0)),
    ("a cylinder", lambda doc: FreeCADGui.runCommand("PartDesign_CompPrimitiveAdditive", 1)),
    ("a sketch", lambda doc: FreeCADGui.runCommand("PartDesign_NewSketch", 0)),
    ("a script", by_script),
)


def selected_at_once():
    doc = FreeCAD.newDocument("Selected")
    settle(0.6)
    part = doc.addObject("App::Part", "Part")
    box = doc.addObject("Part::Box", "Box")
    part.addObject(box)
    ways = []
    for wait in (0, 0.8):
        settle(wait) if wait else None
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(box)
        ways.append([(s.Object.Name, tuple(s.SubElementNames))
                     for s in FreeCADGui.Selection.getSelectionEx("", 0)])
    check("a new box in a container, selected at once: by its way through it",
          ways[0] == [("Part", ("Box.",))] and ways[0] == ways[1], ways)
    FreeCADGui.Selection.clearSelection()
    FreeCAD.closeDocument(doc.Name)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        timer = QtCore.QTimer()
        timer.timeout.connect(close_modals)
        timer.start(500)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(1)
        like = None
        for name, make in WAYS:
            doc = FreeCAD.newDocument("Made")
            settle(0.6)
            make(doc)
            settle(1)
            view = FreeCADGui.ActiveDocument.ActiveView
            bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
            if not check("%s: there is one Body, active" % name,
                         len(bodies) == 1 and view.getActiveObject("pdbody") == bodies[0],
                         (len(bodies), view.getActiveObject("pdbody"))):
                FreeCADGui.ActiveDocument.resetEdit()
                FreeCAD.closeDocument(doc.Name)
                continue
            body = bodies[0]
            seen = line(body.Label)
            like = like or seen
            check("%s: its line is marked active" % name,
                  bool(seen and seen[0] and seen[1]) and seen == like, (seen, like))
            if FreeCADGui.Control.activeDialog():
                press(QtWidgets.QDialogButtonBox.Ok)
                check("%s: still, its panel closed with OK" % name, line(body.Label) == like,
                      line(body.Label))
            FreeCADGui.ActiveDocument.resetEdit()
            settle(0.3)
            if name != "a sketch":
                del ASKED[:]
                FreeCADGui.runCommand("PartDesign_CompPrimitiveAdditive", 0)
                settle(1)
                press(QtWidgets.QDialogButtonBox.Ok)
                check("%s: a feature after it goes into it, nothing asked" % name,
                      not ASKED and body.Tip is not None and body.Tip.TypeId.endswith("Box")
                      and len([o for o in doc.Objects if o.TypeId == "PartDesign::Body"]) == 1,
                      (ASKED, body.Tip and body.Tip.Name))
            view.setActiveObject("pdbody", None)
            settle(0.4)
            check("%s: let go, its line is not marked" % name, line(body.Label) != like,
                  line(body.Label))
            FreeCAD.closeDocument(doc.Name)
            settle(0.3)
        selected_at_once()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCADGui.getDocument(name).resetEdit()
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
