"""Page From PMI Views and Sync PMI Views are one undo step each (register
872), and what an import does not bring over is told where the user sees it
(register 873).

A plate with annotations facing up, one on its front, one on its bottom, and
a distance to its hole, which the import does not know. The views are projected on threads in the GUI, so the
commands bring the annotations over a moment after they return.

Claims:
  - Page From PMI Views of two views adds one undo step, and one undo takes
    page, views and marks away; one redo brings them back;
  - Sync PMI Views adds one, and one undo gives the views and the marks as
    they were;
  - with the last view done no step is left open: a change after is a step of
    its own;
  - Import Model Annotations tells what it left out, how many for which
    reason, in a notice on the screen; that nothing came at all; and says
    nothing when everything is there.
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
STEPS = []
STATE = {}
SAID = []
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name
         + (" | " + str(detail) if detail else ""))
    return cond


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def hear(notifier, message, level):
    SAID.append((level, notifier, message.strip()))


def wait(until, seconds=30):
    end = time.time() + seconds
    while time.time() < end and not until():
        loop = QtCore.QEventLoop()
        QtCore.QTimer.singleShot(50, loop.quit)
        loop.exec()
    return until()


def marks(view=None):
    return sorted(o.Source.Name for o in STATE["doc"].Objects
                  if (o.isDerivedFrom("TechDraw::DrawPMICallout")
                      and (view is None or o.SourceView == view)
                      or view is None and o.isDerivedFrom("TechDraw::DrawViewDimension"))
                  and o.Source)


def pages():
    return [o for o in STATE["doc"].Objects if o.isDerivedFrom("TechDraw::DrawPage")]


def run(command, *objects):
    del SAID[:]
    FreeCADGui.Selection.clearSelection()
    for o in objects:
        FreeCADGui.Selection.addSelection(o)
    FreeCADGui.updateGui()
    FreeCADGui.runCommand(command)
    FreeCADGui.Selection.clearSelection()


def settled():
    """The last view's annotations in, and the command's step closed"""
    return FreeCAD.getActiveTransaction() is None and not STATE["doc"].HasPendingTransaction


def told():
    """The warnings of the commands"""
    return [text for level, who, text in SAID
            if level == "Warning" and who in ("Import Model Annotations", "Page From PMI Views")]


@step(1000)
def make():
    import TechDrawGui  # noqa: F401 -- the view providers
    from PMITests.TestModel import face_at

    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    FreeCAD.Console.AttachObserver(hear)
    doc = STATE["doc"] = FreeCAD.newDocument("OneStep")
    doc.UndoMode = 1
    solid = doc.addObject("Part::Feature", "Plate")
    solid.Shape = Part.makeBox(60, 40, 10).cut(Part.makeCylinder(5, 10, V(45, 20, 0)))
    pset = doc.addObject("PMI::AnnotationSet", "PMI")
    pset.Part = solid

    def add(kind, name, **props):
        o = doc.addObject("PMI::" + kind, name)
        pset.addObject(o)
        for k, v in props.items():
            setattr(o, k, v)
        return o

    def on(kind, name, at, facing, **props):
        feature = add("TolerancedFeature", "Feature",
                      References=[(solid, [face_at(solid.Shape, at)])])
        return add(kind, name, Feature=feature, AutoPlace=False,
                   Plane=FreeCAD.Placement(at, FreeCAD.Rotation(V(0, 0, 1), facing)), **props)

    up = V(0, 0, 1)
    on("GeometricTolerance", "Flat", V(5, 5, 10), up, Characteristic="Flatness", Value=0.05)
    on("Datum", "DatumT", V(5, 5, 10), up, Letter="T")
    on("Datum", "DatumC", V(30, 0, 5), V(0, -1, 0), Letter="C")
    on("Datum", "DatumA", V(5, 5, 0), up, Letter="A")
    add("Dimension", "ToHole", Type="Distance", Plane=FreeCAD.Placement(V(5, 5, 10),
                                                                    FreeCAD.Rotation()),
        Features=[add("TolerancedFeature", "Feature",
                      References=[(solid, [face_at(solid.Shape, at)])])
                  for at in (V(0, 20, 5), V(40, 20, 5))])
    top = add("View", "Plan", Standard="Top")
    front = add("View", "Elevation", Standard="Front")
    doc.getObject("Flat").Views = [top]
    doc.getObject("DatumT").Views = [top]
    doc.getObject("DatumC").Views = [front]
    doc.recompute()
    STATE["pviews"] = [top, front]


@step(500)
def page_is_one_step():
    doc = STATE["doc"]
    before = doc.UndoCount
    run("TechDraw_PageFromPMIViews", *STATE["pviews"])
    came = wait(lambda: marks() == ["DatumC", "DatumT", "Flat"] and settled())
    check("the page's marks come over, once projected", came, (marks(), doc.UndoNames[:4]))
    check("Page From PMI Views is one undo step", doc.UndoCount == before + 1,
          (doc.UndoCount - before, doc.UndoNames[:4]))
    check("it bears the command's name", doc.UndoNames[0] == "Page From PMI Views",
          doc.UndoNames[0])
    check("everything the views show is there: nothing to tell", told() == [], SAID)
    doc.undo()
    check("one undo takes page, views and marks away",
          not pages() and marks() == [] and not doc.findObjects("TechDraw::DrawView"),
          [o.Name for o in doc.Objects])
    doc.redo()
    wait(lambda: not any(v.waitingForResult()
                         for v in doc.findObjects("TechDraw::DrawViewPart")))
    check("one redo brings them back", len(pages()) == 1
          and marks() == ["DatumC", "DatumT", "Flat"], marks())
    STATE["page"] = pages()[0]
    STATE["views"] = {v.PMIView.Name: v for v in doc.findObjects("TechDraw::DrawViewPart")}


def placed():
    return {o.Name: (round(o.X.Value, 6), round(o.Y.Value, 6), round(o.OriginX.Value, 6),
                     round(o.OriginY.Value, 6))
            for o in STATE["doc"].findObjects("TechDraw::DrawPMICallout")}


@step(500)
def sync_is_one_step():
    doc = STATE["doc"]
    top = STATE["pviews"][0]
    plan = STATE["views"]["Plan"]
    top.Camera = FreeCAD.Placement(
        top.Camera.Base, top.Camera.Rotation.multiply(FreeCAD.Rotation(V(0, 0, 1), 90)))
    doc.recompute()
    was, looked, before = placed(), V(plan.XDirection), doc.UndoCount
    run("TechDraw_SyncPMIViews", STATE["page"])
    came = wait(lambda: placed() != was and settled())
    check("synced, the turned view's marks are placed anew", came, (was, placed()))
    check("Sync PMI Views is one undo step", doc.UndoCount == before + 1,
          (doc.UndoCount - before, doc.UndoNames[:4]))
    doc.undo()
    check("one undo gives the view and its marks as they were",
          plan.XDirection.isEqual(looked, 1e-9) and placed() == was,
          (plan.XDirection, was, placed()))
    doc.redo()
    wait(lambda: not plan.waitingForResult())
    # What comes after is not in it
    before = doc.UndoCount
    doc.openTransaction("Of its own")
    STATE["page"].Label = "Renamed"
    doc.commitTransaction()
    check("a change after it is a step of its own",
          doc.UndoCount == before + 1 and doc.UndoNames[0] == "Of its own", doc.UndoNames[:3])


def view_from(name, direction, x):
    doc = STATE["doc"]
    view = doc.addObject("TechDraw::DrawViewPart", name)
    page = doc.addObject("TechDraw::DrawPage", name + "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", name + "Template")
    template.Template = (FreeCAD.getResourceDir()
                         + "Mod/TechDraw/Templates/A4_Landscape_blank.svg")
    page.Template = template
    page.addView(view)
    view.Source = [doc.getObject("Plate")]
    view.Direction, view.XDirection = direction, x
    doc.recompute()
    wait(lambda: view.getEdgeNames() and not view.waitingForResult())
    return view


def notices():
    """What the notices on the screen say"""
    boxes = [w for w in QtWidgets.QApplication.topLevelWidgets()
             if w.isVisible() and "NotificationLabel" in w.metaObject().className()]
    for i, w in enumerate(boxes):
        w.grab().save(os.path.join(OUT, "notice-%d.png" % i))
    return [w.text() for w in boxes]


@step(500)
def what_is_left_out():
    view = view_from("Above", V(0, 0, 1), V(1, 0, 0))
    run("TechDraw_ImportModelAnnotations", view)
    seen = wait(lambda: any("left out" in text and "to a hole or a pin" in text
                            for text in notices()), 5)
    note("said: %s" % SAID)
    check("the marks that face the view come over", marks(view) == ["DatumT", "Flat"], marks(view))
    text = "\n".join(told())
    check("what was left out is told, how many for which reason",
          len(told()) == 1 and "left out" in text
          and "facing another way than the view: 1" in text
          and "on a face the view does not show: 1" in text
          and "to a hole or a pin, not supported yet: 1" in text, SAID)
    check("in a notice on the screen, not in the Report view alone", seen, notices())


@step(500)
def nothing_at_all():
    # The four marks face another way; the distance to a hole comes to no view
    view = view_from("Aslant", V(1, 1, 1), V(-1, 1, 0))
    run("TechDraw_ImportModelAnnotations", view)
    text = "\n".join(told())
    check("that nothing came over at all is told, with the reason",
          marks(view) == [] and len(told()) == 1 and "None of the" in text
          and "facing another way than the view: 4" in text
          and "to a hole or a pin, not supported yet: 1" in text, SAID)


def finish():
    FreeCAD.Console.DetachObserver(hear)
    for name in list(FreeCAD.listDocuments()):
        try:
            FreeCAD.closeDocument(name)
        except Exception:
            pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def go():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (
                fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, go)


advance()
