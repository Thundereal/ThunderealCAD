"""The drawing panels close when an object they stand on is deleted (1473).

As panel-closes-with-its-objects.py has it for New Detail View, claimed here for one panel after
another: opened by its command, and then the view, the page or the object it has made deleted, by
the Delete command or by a script. The panel closes by itself, no edit and no undo step is left
open, what it had made is not left behind, and nothing it kept is followed to freed memory
(MALLOC_PERTURB_). The same for the edit of a hatch, a geometric hatch and a projection group, with
a step for each change and with one held to OK; the object in edit itself goes as its edit ends.
And the projection group's panel stays when it takes one of its own views away.
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
Box = QtWidgets.QDialogButtonBox


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def panel():
    return bool(Gui.Control.activeDialog())


def press(role):
    # in a turn of its own: what it throws is the program's to tell, not this script's
    for box in Gui.getMainWindow().findChildren(Box):
        if box.isVisible() and box.button(role):
            QtCore.QTimer.singleShot(0, box.button(role).click)
            return True
    return False


def answer():
    """Yes to the question whether a page that is not empty is to go"""
    for box in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(box, QtWidgets.QMessageBox) and box.isVisible():
            yes = box.button(QtWidgets.QMessageBox.Yes)
            (yes.click if yes else box.close)()


asked = QtCore.QTimer()
asked.timeout.connect(answer)
asked.start(300)


def template():
    for root, _dirs, files in os.walk(App.getResourceDir() + "Mod/TechDraw/Templates"):
        for name in sorted(files):
            if name.startswith("A4_Landscape") and name.endswith(".svg"):
                return os.path.join(root, name)
    raise RuntimeError("no A4 template")


def drawing():
    """a page with a view of a box, a line to cut along, a leader line and a dimension"""
    doc = App.newDocument("Closes")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    line = doc.addObject("Part::Line", "Profile")
    line.X1, line.Y1, line.Z1, line.X2, line.Y2, line.Z2 = -5, 5, 5, 15, 5, 5
    page = doc.addObject("TechDraw::DrawPage", "Page")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    page.Template.Template = template()
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    view.Source = [box]
    page.addView(view)
    leader = doc.addObject("TechDraw::DrawLeaderLine", "Leader")
    leader.LeaderParent = view
    leader.WayPoints = [App.Vector(0, 0, 0), App.Vector(20, 20, 0)]
    page.addView(leader)
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "Distance"
    dim.References2D = [(view, "Edge0")]
    page.addView(dim)
    doc.recompute()
    doc.clearUndos()
    yield 300
    page.ViewObject.doubleClicked()
    yield 1000
    return doc


def click(name):
    """the button of that name in the panel, in a turn of its own"""
    for button in Gui.getMainWindow().findChildren(QtWidgets.QAbstractButton, name):
        if button.isVisible():
            QtCore.QTimer.singleShot(0, button.click)
            return True
    return False


def gone(doc, name, by_hand):
    """Deleted, and so it stays. A script's deletion is part of the step the panel holds open, if
    it holds one: that is taken back whole, and the object with it."""
    return doc.getObject(name) is None or (not by_hand and not doc.UndoNames)


VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")

# command; what is selected for it; the button that makes its object, if a change does;
# the object it makes, as its name begins; what is deleted
PANELS = (
    ("TechDraw_SectionView", [("View", "")], "pbUp", "SectionView", ("View", "Page", "made")),
    ("TechDraw_ComplexSection", [("View", ""), ("Profile", "")], None, "ComplexSection",
     ("View", "Page", "Profile")),
    ("TechDraw_ProjectionGroup", [("Box", "")], None, "ProjGroup", ("Page", "made")),
    ("TechDraw_Hatch", [("View", "Face0")], None, "Hatch", ("View", "Page")),
    ("TechDraw_GeometricHatch", [("View", "Face0")], None, "GeomHatch", ("View", "Page", "made")),
    ("TechDraw_RichTextAnnotation", [("View", "")], None, "RichTextAnnotation", ("View", "Page")),
    ("TechDraw_ActiveView", [("Page", "")], None, "ActiveView", ("Page",)),
    ("TechDraw_WeldSymbol", [("Leader", "")], None, "WeldSymbol", ("Leader",)),
    ("TechDraw_SurfaceFinishSymbols", [("View", "")], None, "SurfaceSymbol", ("View",)),
    ("TechDraw_2PointCosmeticLine", [("View", "Vertex0"), ("View", "Vertex1")], None, None,
     ("View",)),
    ("TechDraw_CosmeticCircle", [("View", "Vertex0")], None, None, ("View",)),
    ("TechDraw_FaceCenterLine", [("View", "Face0")], None, None, ("View", "Page")),
    ("TechDraw_LeaderLine", [("View", "")], None, None, ("View", "Page")),
    ("TechDraw_LinkDimension", [("Box", "Edge1")], None, None, ("Box", "Page")),
    ("TechDraw_DimensionRepair", [("Dim", "")], None, None, ("Dim", "View")),
    ("TechDraw_ExtensionCustomizeFormat", [("Dim", "")], None, None, ("Dim", "Page")),
)


def closed(doc, label):
    check(label + ": the panel is closed, no edit and no step left open",
          not panel() and not Gui.getDocument(doc.Name).getInEdit()
          and not doc.HasPendingTransaction,
          (panel(), bool(Gui.getDocument(doc.Name).getInEdit()), doc.HasPendingTransaction))
    # a change with no step of its own would go into one left open; one with a step is a step
    before = doc.UndoNames
    there = {o.Name for o in doc.Objects}
    doc.openTransaction("Next")
    doc.addObject("App::FeaturePython", "Next")
    doc.commitTransaction()
    named = doc.UndoNames
    doc.undo()
    check(label + ": what is done next is a step of its own",
          named == ["Next"] + before and doc.UndoNames == before
          and {o.Name for o in doc.Objects} == there, (named, before, doc.UndoNames))


def leave(doc):
    if panel():
        Gui.Control.closeDialog()
        yield 200
    App.closeDocument(doc.Name)
    yield 200


def made(doc, before, begins):
    return [o.Name for o in doc.Objects if o.Name not in before and o.Name.startswith(begins)]


def opened(doc, command, selected, button):
    Gui.Selection.clearSelection()
    for name, sub in selected:
        Gui.Selection.addSelection(doc.Name, name, sub)
    QtCore.QTimer.singleShot(0, lambda: Gui.runCommand(command))
    yield 900
    check(command + ": the panel is open", panel())
    if button:
        check(command + ": the button is there", click(button))
        yield 900


def one(command, selected, button, begins, name, by_hand):
    label = "%s, %s deleted %s" % (command, name, "by hand" if by_hand else "by a script")
    doc = yield from drawing()
    before = {o.Name for o in doc.Objects}
    yield from opened(doc, command, selected, button)
    if not panel():
        yield from leave(doc)
        return
    if name == "made":
        names = made(doc, before, begins)
        check(label + ": it has made one", len(names) == 1, names)
        if not names:
            yield from leave(doc)
            return
        name = names[0]
    if by_hand:
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, name)
        QtCore.QTimer.singleShot(0, lambda: Gui.runCommand("Std_Delete"))
    else:
        doc.removeObject(name)
    yield 1200
    if (command, name, by_hand) == ("TechDraw_SectionView", "View", True):
        # Delete refuses a view with a section of it
        check(label + ": refused, and the panel stays", doc.getObject(name) and panel())
        yield from leave(doc)
        return
    check(label + ": it is gone, and stays so", gone(doc, name, by_hand), doc.UndoNames)
    closed(doc, label)
    if begins:
        check(label + ": nothing it made is left", not made(doc, before, begins),
              made(doc, before, begins))
    yield from leave(doc)


def in_edit(kind, name, each):
    """the panel of an edit, with a step for each change or one held to OK"""
    label = "%s in edit, %s, %s deleted" % (
        kind, "a step for each change" if each else "one step", name)
    VIEW.SetBool("EditStepEachChange", each)
    doc = yield from drawing()
    if kind == "ProjGroup":
        obj = doc.addObject("TechDraw::DrawProjGroup", "Edited")
        doc.Page.addView(obj)
        obj.Source = [doc.Box]
        obj.addProjection("Front")
    else:
        obj = doc.addObject("TechDraw::Draw" + kind, "Edited")
        obj.Source = (doc.View, ["Face0"])
    doc.recompute()
    doc.clearUndos()
    yield 300
    Gui.getDocument(doc.Name).setEdit(obj)
    yield 900
    check(label + ": the panel is open", panel() and Gui.getDocument(doc.Name).getInEdit())
    doc.removeObject(name)
    yield 1200
    if name == "Edited":
        # what is in edit goes when its edit ends
        check(label + ": Cancel is pressed", press(Box.Cancel))
        yield 900
    if name != "Edited" and not each:
        # a script's deletion is part of the step this edit holds to OK, and the panel closes
        # as Cancel does
        check(label + ": it is back, with the step it was part of", doc.getObject(name) is not None)
    else:
        check(label + ": it is gone", doc.getObject(name) is None, doc.UndoNames)
    closed(doc, label)
    yield from leave(doc)


def edits():
    for kind, names in (("Hatch", ("Edited", "View")), ("GeomHatch", ("Edited", "View")),
                        ("ProjGroup", ("Edited", "Page"))):
        for name in names:
            for each in (True, False):
                yield from in_edit(kind, name, each)
    VIEW.RemBool("EditStepEachChange")


def steps():
    yield from edits()
    for command, selected, button, begins, names in PANELS:
        for name in names:
            for by_hand in (True, False):
                yield from one(command, selected, button, begins, name, by_hand)

    label = "a projection unticked in its panel"
    doc = yield from drawing()
    before = {o.Name for o in doc.Objects}
    yield from opened(doc, "TechDraw_ProjectionGroup", [("Box", "")], None)
    count = len(doc.Objects)
    boxes = [b for b in Gui.getMainWindow().findChildren(QtWidgets.QCheckBox)
             if b.isVisible() and b.objectName().startswith("chkView") and b.isEnabled()
             and not b.isChecked()]
    check(label + ": there is one to tick", bool(boxes))
    if boxes:
        QtCore.QTimer.singleShot(0, boxes[0].click)
        yield 900
        check(label + ": ticked, its view is there", len(doc.Objects) == count + 1)
        QtCore.QTimer.singleShot(0, boxes[0].click)
        yield 900
        check(label + ": its view is gone", len(doc.Objects) == count)
    check(label + ": the panel stays", panel())
    check(label + ": and Cancel closes it", press(Box.Cancel))
    yield 900
    closed(doc, label)
    check(label + ": with the group gone", not made(doc, before, "ProjGroup"))
    yield from leave(doc)


running = steps()


def finish():
    asked.stop()
    note("DONE")
    QtCore.QTimer.singleShot(200, Gui.getMainWindow().close)


def step():
    try:
        wait = next(running)
    except StopIteration:
        finish()
        return
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
        finish()
        return
    QtCore.QTimer.singleShot(wait, step)


QtCore.QTimer.singleShot(3000, step)
