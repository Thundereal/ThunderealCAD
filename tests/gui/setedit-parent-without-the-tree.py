"""An edit started by name, right after the object is made, is started in its
body -- whether or not the tree shows the object yet.

setEdit() with no subname takes the edit's parent from the selection, or
else from the tree, which answers only for an object it already has an item
for. A script that makes a feature and edits it at once found none: the
feature was edited as its own parent (InEditInfo (<Pad>, '', '', 0)), so the
pad's panel had no body to take a pick in ("No active body found") and a
dress-up showed no preview (2026-12-06). Now the document's account of the
feature's one containing path is asked when nothing else answers.

  - a pad made in a solid body and edited at once, in the same batch of
    Python, before any event: the edit's parent is the Body, subname 'Pad.',
    and a pick through the solid goes up to the face. Whether the tree had
    an item for it then is an INFO line (no item: the run shows the fix);
    the claims hold whichever gave the parent;
  - the same for a fillet in a plain body, and its preview is in the edit's
    session (EditingSessionNode under the editing root), not left on an
    unchosen child of its own switch;
  - an App::Link to a body's feature edited by name: its InEditInfo is
    printed (INFO), to be the same with this change as without.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def tree_items(name):
    """The parents' texts of every item named so, in every tree"""
    found = []
    for t in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if t.metaObject().className() != "Gui::TreeWidget":
            continue

        def walk(item, parentText):
            if item.text(0) == name:
                found.append(parentText)
            for k in range(item.childCount()):
                walk(item.child(k), item.text(0))

        for k in range(t.topLevelItemCount()):
            walk(t.topLevelItem(k), "(top)")
    return found


def edit_info(gdoc):
    info = gdoc.InEditInfo
    if not info:
        return None
    return (info[0].Name if info[0] else None, info[1])


def face_at(obj, x, y, z):
    vertex = Part.Vertex(FreeCAD.Vector(x, y, z))
    for i, face in enumerate(obj.Shape.Faces):
        if face.distToShape(vertex)[0] < 1e-6:
            return "Face%d" % (i + 1)
    return None


def additive_box(body, name, x=0.0, new_solid=False):
    feat = body.newObjectAt("PartDesign::AdditiveBox", name)
    feat.Length = feat.Width = feat.Height = 10
    feat.Placement.Base = FreeCAD.Vector(x, 0, 0)
    if new_solid:
        feat.NewSolid = True
    feat.Visibility = False
    feat.Visibility = True
    return feat


def precondition(before):
    """What the run can show, said rather than claimed: the claims after it
    hold whichever answered. Only what the tree held BEFORE setEdit is
    known here: setEdit makes the tree current first (checkTopParent), and
    for a fillet in a plain body that alone builds the item in time -- on
    Windows without the change the fillet got its body and the pad did not
    (2026-12-06)."""
    if before:
        note("INFO the tree already has the item before setEdit (%s): this run does not "
             "show the fix" % before)
    else:
        note("INFO the tree has no item for it before setEdit")


def edit_at_once(gdoc, obj, label):
    """setEdit by name in the same batch of Python as the making, before any
    event is taken in; whether the tree had the item, and the edit's parent"""
    before = tree_items(obj.Name)
    gdoc.setEdit(obj.Name, 0)
    info = edit_info(gdoc)
    note("INFO %s: tree items before setEdit under %s; InEditInfo %s" % (label, before, info))
    return before, info


def pad_case():
    doc = FreeCAD.newDocument("SetEditPad")
    gdoc = FreeCADGui.getDocument(doc.Name)
    body = doc.addObject("PartDesign::Body", "Body")
    a = additive_box(body, "Box")
    b = additive_box(body, "Box001", 5)
    additive_box(body, "Box002", 100, True)
    additive_box(body, "Box003", 105)
    doc.recompute()
    first = body.SolidBodies[0]
    body.Tip = b
    doc.recompute()
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = [(a, face_at(a, 2, 2, 10))]
    sketch.MapMode = "FlatFace"
    sketch.addGeometry(Part.Circle(FreeCAD.Vector(2, 2, 0), FreeCAD.Vector(0, 0, 1), 1.0), False)
    pad = body.newObjectAt("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 5
    doc.recompute()
    first.ViewObject.Visibility = True
    before, info = edit_at_once(gdoc, pad, "pad in a solid body")
    try:
        precondition(before)
        check("the pad's edit is started in its body", info == ("Body", "Pad."), info)
        pump(20)
        # the panel takes a pick through the solid (what had no body to go in)
        combos = [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QComboBox,
                                                                       "changeMode")
                  if w.isVisible()]
        if check("the pad's panel is open", len(combos) == 1, len(combos)):
            combos[0].setCurrentIndex(3)
            pump(10)
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(doc.Name, "Body", "Solid." + face_at(first, 12, 8, 10))
            pump(20)
            got = [(o.Name, s) for o, subs in pad.UpToShape for s in subs]
            check("a pick through the solid goes up to Box001's face",
                  got == [("Box001", face_at(b, 12, 8, 10))], got)
    finally:
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Control.closeDialog()
        pump(5)
        gdoc.resetEdit()
        pump(5)
        FreeCAD.closeDocument(doc.Name)


def preview_paths(gdoc, every):
    from pivy import coin

    root = gdoc.ActiveView.getViewer().getSoRenderManager().getSceneGraph()
    sa = coin.SoSearchAction()
    sa.setName(coin.SbName("Fillet_preview"))
    sa.setInterest(coin.SoSearchAction.ALL)
    sa.setSearchingAll(every)
    sa.apply(root)
    out = []
    for i in range(sa.getPaths().getLength()):
        p = sa.getPaths().get(i)
        out.append([p.getNode(j).getName().getString() for j in range(p.getLength())])
    return out


def fillet_case():
    doc = FreeCAD.newDocument("SetEditFillet")
    gdoc = FreeCADGui.getDocument(doc.Name)
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    doc.recompute()
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (box, ["Edge1"])
    fillet.Radius = 2
    doc.recompute()
    before, info = edit_at_once(gdoc, fillet, "fillet in a body")
    try:
        precondition(before)
        check("the fillet's edit is started in its body", info == ("Body", "Fillet."), info)
        pump(40)
        drawn = preview_paths(gdoc, False)
        note("INFO the preview's paths, following the switches: %s" % drawn)
        check("the fillet's preview is drawn, in the edit's session",
              any("EditingSessionNode" in p for p in drawn), drawn)
    finally:
        gdoc.resetEdit()
        pump(5)
        FreeCAD.closeDocument(doc.Name)


def link_case():
    doc = FreeCAD.newDocument("SetEditLink")
    gdoc = FreeCADGui.getDocument(doc.Name)
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    doc.recompute()
    link = doc.addObject("App::Link", "Link")
    link.LinkedObject = box
    doc.recompute()
    try:
        gdoc.setEdit(link.Name, 0)
        note("INFO a link to a body's feature, edited by name: InEditInfo %s; in edit %s"
             % (edit_info(gdoc), gdoc.getInEdit() is not None))
    finally:
        FreeCADGui.Control.closeDialog()
        pump(5)
        gdoc.resetEdit()
        pump(5)
        FreeCAD.closeDocument(doc.Name)


def run():
    try:
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        pump(10)
        for case in (pad_case, fillet_case, link_case):
            try:
                case()
            except Exception:
                note("FAIL %s raised | %s" % (case.__name__,
                                              traceback.format_exc().replace("\n", " | ")))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
