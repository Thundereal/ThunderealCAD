"""A worker takes of an App::Part what the window takes of it (register 1286).

Which of a Part's children are in its shape is said by _ExportChildren, which
the window builds from what each child's view provider claims. A worker has no
view providers: it threw the list away and made one by the links, and a solid
that a Draft dimension, a label or a script's object links was out. What was
made of the Part -- a compound, a cut, a drawing -- came back without it, with
no message, by Std_Refresh as it comes.
Claims, each by a real worker against this process:
  - a compound of a Part of a box and one more object that links the box is the
    same, for each kind of object: supplemental geometry's group, a script's
    object, a Draft dimension, label, clone and array, a binder, a sketch, a
    datum plane, an App::Link, a mirroring;
  - so are a cut with that Part and a drawing's view of it;
  - so is a compound of a Part that has such a Part in it, and of an assembly
    with one as its component;
  - so is the compound when the Part got its members and the recompute is asked
    for in one turn;
  - asking for it then touches nothing, and is no step to undo;
  - the list of this process is as it was.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part  # noqa: F401
from FreeCAD import Vector
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")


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


def refresh(doc):
    """Std_Refresh, its recompute with a worker, waited for"""
    pool = FreeCAD.workerPool(doc)
    applied = pool.recomputeInfo()["Applied"]
    FreeCADGui.runCommand("Std_Refresh")
    end = time.time() + 120
    while pool.recomputing() and time.time() < end:
        pump(0.05)
    info = pool.recomputeInfo()
    return info["Applied"] == applied + 1 and info["ExecutedHere"] == 0, info


def supplemental(doc, box):
    obj = doc.addObject("App::DocumentObjectGroup", "Supplemental")
    obj.addProperty("App::PropertyLink", "SupplementalOf")
    obj.SupplementalOf = box
    return obj


def script(doc, box):
    obj = doc.addObject("App::FeaturePython", "Script")
    obj.addProperty("App::PropertyLink", "Target")
    obj.Target = box
    return obj


def dimension(doc, box):
    import Draft

    return Draft.make_dimension(box, 0, 1, Vector(0, -5, 0))


def label(doc, box):
    import Draft

    return Draft.make_label(
        target_point=Vector(0, 0, 0),
        placement=Vector(5, 5, 0),
        target_object=box,
        subelements="Vertex1",
        label_type="Name",
    )


def clone(doc, box):
    import Draft

    return Draft.make_clone(box)


def array(doc, box):
    import Draft

    steps = (Vector(30, 0, 0), Vector(0, 30, 0), Vector(0, 0, 30))
    return Draft.make_ortho_array(box, *steps, 2, 1, 1, use_link=False)


def binder(doc, box):
    obj = doc.addObject("PartDesign::SubShapeBinder", "Binder")
    obj.Support = [(box, ("Face1",))]
    return obj


def sketch(doc, box):
    obj = doc.addObject("Sketcher::SketchObject", "Sketch")
    obj.AttachmentSupport = [(box, "Face6")]
    obj.MapMode = "FlatFace"
    return obj


def plane(doc, box):
    obj = doc.addObject("Part::DatumPlane", "Plane")
    obj.AttachmentSupport = [(box, "Face6")]
    obj.MapMode = "FlatFace"
    return obj


def link(doc, box):
    obj = doc.addObject("App::Link", "Link")
    obj.LinkedObject = box
    obj.Placement.Base = Vector(40, 0, 0)
    return obj


def mirroring(doc, box):
    obj = doc.addObject("Part::Mirroring", "Mirroring")
    obj.Source = box
    obj.Normal = (1, 0, 0)
    return obj


KINDS = [supplemental, script, dimension, label, clone, array, binder, sketch, plane, link]
KINDS.append(mirroring)


def size(obj):
    shape = obj.Shape
    return len(shape.Solids), len(shape.Faces), round(shape.Volume, 6)


def listed(part):
    return [o.Name for o in part._ExportChildren]


def one(make):
    """A Part of a box and what `make` gives, a compound of the Part"""
    doc = FreeCAD.newDocument("PartList")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    part = doc.addObject("App::Part", "Whole")
    part.addObject(box)
    other = make(doc, box)
    if other not in part.Group:
        part.addObject(other)
    box.Visibility = True
    compound = doc.addObject("Part::Compound", "All")
    compound.Links = [part]
    doc.recompute()
    pump(0.3)
    compound.touch()
    doc.recompute()
    here, names = size(compound), listed(part)
    compound.touch()
    made, info = refresh(doc)
    what = make.__name__
    check(what + ": made by a worker", made, info)
    check("... as here", size(compound) == here and here[0] > 0, (here, size(compound)))
    pump(0.1)
    check("... the list as it was", listed(part) == names, (names, listed(part)))
    FreeCAD.closeDocument(doc.Name)
    pump(0.1)


def cutAndDrawing():
    doc = FreeCAD.newDocument("PartListUsers")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    part = doc.addObject("App::Part", "Whole")
    part.addObject(box)
    part.addObject(dimension(doc, box))
    # A second solid: without it the part is empty, and the cut in error
    other = doc.addObject("Part::Cylinder", "Other")
    other.Placement.Base = Vector(40, 0, 0)
    part.addObject(other)
    tool = doc.addObject("Part::Box", "Tool")
    tool.Length = tool.Width = tool.Height = 2
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base = part
    cut.Tool = tool
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod/TechDraw/Templates/A4_LandscapeTD.svg"
    )
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [part]
    view.Direction = (1, 1, 1)
    doc.recompute()
    pump(1.0)
    here, edges = size(cut), len(view.getVisibleEdges())
    cut.touch()
    view.touch()
    made, info = refresh(doc)
    pump(1.0)
    check("a cut and a drawing: made by a worker", made, info)
    check(
        "... the cut as here",
        size(cut) == here and here[0] == 2 and cut.isValid(),
        (here, size(cut), cut.State),
    )
    check(
        "... the drawing's view as here",
        len(view.getVisibleEdges()) == edges and edges > 0 and view.isValid(),
        (edges, len(view.getVisibleEdges()), view.State),
    )
    FreeCAD.closeDocument(doc.Name)


def nested(kind):
    """The Part with the dimension in another container"""
    doc = FreeCAD.newDocument("PartListNested")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    inner = doc.addObject("App::Part", "Inner")
    inner.addObject(box)
    inner.addObject(dimension(doc, box))
    outer = doc.addObject(kind, "Outer")
    outer.addObject(inner)
    outer.addObject(doc.addObject("Part::Cylinder", "Other"))
    compound = doc.addObject("Part::Compound", "All")
    compound.Links = [outer]
    doc.recompute()
    pump(0.5)
    compound.touch()
    doc.recompute()
    here = size(compound)
    compound.touch()
    made, info = refresh(doc)
    check("in an " + kind + ": made by a worker", made, info)
    check("... as here", size(compound) == here and here[0] == 2, (here, size(compound)))
    FreeCAD.closeDocument(doc.Name)
    pump(0.1)


def inOneTurn():
    doc = FreeCAD.newDocument("PartListTurn")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    late = doc.addObject("Part::Box", "Late")
    late.Placement.Base = Vector(30, 0, 0)
    part = doc.addObject("App::Part", "Whole")
    part.addObject(box)
    compound = doc.addObject("Part::Compound", "All")
    compound.Links = [part]
    doc.recompute()
    pump(0.5)
    compound.touch()
    made, info = refresh(doc)
    check("a worker stands", made and size(compound)[0] == 1, (info, size(compound)))
    # No event loop in between
    doc.openTransaction("Members")
    part.addObject(late)
    part.addObject(dimension(doc, late))
    compound.touch()
    doc.commitTransaction()
    touched = sorted(o.Name for o in doc.Objects if "Touched" in o.State)
    steps = doc.UndoCount
    pool = FreeCAD.workerPool(doc)
    FreeCADGui.runCommand("Std_Refresh")
    after = sorted(o.Name for o in doc.Objects if "Touched" in o.State)
    check("asked in the same turn, nothing is touched by it", after == touched, (touched, after))
    names = doc.UndoNames
    check("... and there is no step to undo of it", len(names) == steps > 0, (steps, names))
    end = time.time() + 120
    while pool.recomputing() and time.time() < end:
        pump(0.05)
    info = pool.recomputeInfo()
    check("... and the member is in it", size(compound)[0] == 2, (size(compound), info))
    FreeCAD.closeDocument(doc.Name)


def run():
    try:
        WORKERS.RemBool("RecomputeCommand")
        WORKERS.SetInt("Workers", 1)
        for make in KINDS:
            one(make)
        cutAndDrawing()
        nested("App::Part")
        nested("Assembly::AssemblyObject")
        inOneTurn()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        WORKERS.RemInt("Workers")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
