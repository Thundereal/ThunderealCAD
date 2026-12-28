"""A PMI view of a part that is seen only through a link (register 1276).

A view's camera is the document's, the annotations are the part's: the one was
taken to the other by where the part itself stands, not by where the link has
it, which may be turned. For a Body and for a plain box, hidden, each behind a
turned and moved link; behind a link in a moved App::Part; and the Body itself,
not behind a link, as it was before. Looked at straight on its top where it is
seen, PMI_View:

  - shows what faces the reader and nothing else;
  - gives its plane to what is made in it, as it is straight on the part;
  - what is made in it lies toward the reader;
  - leaves the 3D view's camera where it is, and has it so when it is
    activated again; so too when the document was saved and opened again;
  - on a drawing page the part is seen from its top, and in a STEP file of
    the part, read again, too.

  scripts/gui-test.sh tests/gui/pmi-view-through-a-link.py /tmp/pmi-link
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
App.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("UseSpinningAnimations", False)
V = App.Vector
P = App.Placement
R = App.Rotation
TOP = V(0, 0, 1)
THERE = P(V(50, 7, -3), R(V(1, 2, 3), 50))
OUTER = P(V(-20, 30, 5), R(V(0, 1, 1), -70))
KINDS = ("a Body behind a link", "a box behind a link", "behind a link in a part",
         "the Body itself")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.4):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def answer():
    """A message box that is up is closed"""
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QMessageBox):
        note("INFO box: " + box.text())
        box.reject()


def named(shape, kind, middle):
    for i, e in enumerate(getattr(shape, kind + "s")):
        if (e.CenterOfMass - middle).Length < 1e-6:
            return "%s%d" % (kind, i + 1)
    raise AssertionError("no %s at %s" % (kind, middle))


def camera():
    return R(*Gui.ActiveDocument.ActiveView.getCameraOrientation().Q)


def on_face(doc, solid, pmi, name, middle, plane):
    """A flatness on a face, lying in that plane"""
    import PMI

    obj = doc.addObject("PMI::GeometricTolerance", name)
    pmi.addObject(obj)
    obj.Characteristic = "Flatness"
    obj.References = [(solid, [named(solid.Shape, "Face", middle)])]
    obj.Plane = plane
    obj.AutoPlace = False
    return obj


def run(kind):
    import Import
    import PMI
    import TechDrawPMI

    doc = App.newDocument("ThroughALink")
    doc.UndoMode = 1
    if "box" in kind:
        body = box = doc.addObject("Part::Box", "Box")
        # A plain shape's annotations are beside it: its own place is none of theirs
        way = ""
    else:
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        way = "Box."
    box.Length, box.Width, box.Height = 40, 20, 10
    doc.recompute()
    pmi = PMI.getSet(body)
    doc.recompute()
    solid = body.SolidBodies[0] if way else body
    up = on_face(doc, solid, pmi, "Up", V(20, 10, 10), P(V(20, 10, 15), R()))
    aside = on_face(doc, solid, pmi, "Aside", V(20, 0, 5),
                    P(V(20, -5, 5), R(V(1, 0, 0), V(0, 0, 1), V(0, -1, 0), "ZXY")))
    doc.recompute()

    root, path, there = body, way, P()
    if "link" in kind:
        link = doc.addObject("App::Link", "There")
        link.LinkedObject = body
        link.Placement = there = THERE
        body.Visibility = False
        root = link
        if "in a part" in kind:
            root = doc.addObject("App::Part", "Holder")
            root.addObject(link)
            root.Placement = OUTER
            path, there = "There." + path, OUTER * THERE
    doc.recompute()

    gview = Gui.ActiveDocument.ActiveView
    gview.setCameraType("Orthographic")
    gview.setCameraOrientation((there.Rotation * R()).Q)
    Gui.SendMsgToActiveView("ViewFit")
    settle()
    was = camera()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, root.Name,
                               path + named(solid.Shape, "Face", V(20, 10, 10)))
    Gui.runCommand("PMI_View")
    settle()
    made = [o for o in doc.Objects if o.TypeId == "PMI::View"]
    if not check(kind + ": the view is made", len(made) == 1, len(made)):
        App.closeDocument(doc.Name)
        return
    view = made[0]
    check(kind + ": what faces the reader is in it", view in up.Views)
    check(kind + ": and nothing else", not aside.Views)
    check(kind + ": it gives its plane", view.AnnotationPlane)
    check(kind + ": the camera stays", camera().isSame(was, 1e-5))

    late = on_face(doc, solid, pmi, "Late", V(20, 10, 0), P())
    late.AutoPlace = True
    late.Views = [view]
    doc.recompute()
    toward = late.Plane.Rotation.multVec(TOP)
    check(kind + ": what is made in it lies toward the reader", toward.dot(TOP) > 1 - 1e-5, toward)

    page, drawn = TechDrawPMI.pageFromViews([view], annotate=False)
    look = [round(c, 4) for c in drawn[0].Direction] if drawn else None
    check(kind + ": drawn on a page the part is seen from its top", look == [0, 0, 1], look)

    step = os.path.join(OUT, "%d.step" % KINDS.index(kind))
    Import.export([body], step)
    read = App.newDocument("Read")
    Import.insert(step, read.Name)
    there = [o.Camera.Rotation.multVec(TOP) for o in read.Objects if o.TypeId == "PMI::View"]
    check(kind + ": in a STEP file of the part it looks at its top",
          len(there) == 1 and there[0].dot(TOP) > 1 - 1e-6, there)
    App.closeDocument(read.Name)
    App.setActiveDocument(doc.Name)

    file = os.path.join(OUT, "%d.FCStd" % KINDS.index(kind))
    doc.saveAs(file)
    App.closeDocument(doc.Name)
    settle()
    doc = App.openDocument(file)
    settle(0.8)
    Gui.ActiveDocument.ActiveView.setCameraOrientation(R(V(1, 1, 0), 40).Q)
    Gui.ActiveDocument.ActiveView.setActiveObject("pmiview", None)
    view = doc.getObject(view_name(doc))
    check(kind + ": opened again, it faces the same", [o.Name for o in PMI.facing(view)]
          == ["Up", "Late"], [o.Name for o in PMI.facing(view)])
    Gui.ActiveDocument.ActiveView.setActiveObject("pmiview", view)
    settle()
    check(kind + ": activated, the camera is the one it was made with",
          camera().isSame(was, 1e-5))
    App.closeDocument(doc.Name)
    settle()


def view_name(doc):
    return [o.Name for o in doc.Objects if o.TypeId == "PMI::View"][0]


def start():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(500)
    try:
        Gui.getMainWindow().resize(1200, 900)
        settle()
        for kind in KINDS:
            run(kind)
    except Exception:
        note("FAIL " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    QtCore.QTimer.singleShot(200, QtWidgets.QApplication.quit)


QtCore.QTimer.singleShot(1500, start)
