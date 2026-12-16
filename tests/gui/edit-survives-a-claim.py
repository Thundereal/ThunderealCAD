"""An edit goes on when its object is claimed by a parent (register 573).

A view provider claimed by another -- a sketch put in a Part, a Body's
sketch the Body takes up -- leaves the top of the 3D view's scene and goes
on under its parent's: it is still in the document and still shown. The
viewer took it out with the same call that drops a deleted one, and that
call ended the viewer's side of an edit of it (resetEditingViewProvider):
the document's edit session, the object's editing status and the task
panel stayed, but the view was out of edit -- getInEdit() answered None,
and the view no longer took the edit's input.

A user met it on a load: a double-click on a sketch in a Body while the
file still loads. The load makes the view providers in document order, the
Body's before its sketch's, so the Body cannot claim the sketch when it is
made; the load claims it at its end, and the edit begun meanwhile was cut.

Claims:
  1. a load: a file of a Body with a sketch and enough boxes that its open
     is still loading when the sketch is taken into edit, as a double-click
     does, once its view provider is made. Once the load is over the view
     is still in the edit: getInEdit() the sketch, the session's editing
     root in the view's graph, the task panel open;
  2. a claim outside any load, in a document with two 3D views: a sketch in
     edit put in a Part. The view the edit runs in stays in it, and the
     other view is in the edit exactly as it was before the claim -- with
     PerViewEdit on (out of it) and off (in it); then leaving the edit
     still ends it for the document;
  3. removing the object in edit: the document queues the removal and the
     edit goes on; the edit then ended, nothing is in edit, and the next
     recompute, which carries out a queued removal, takes the object.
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
COUNT = 1500
V = FreeCAD.Vector
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
HAD_PER_VIEW = VIEW.GetBool("PerViewEdit", False)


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


def square(sk):
    pts = [V(0, 0, 0), V(10, 0, 0), V(10, 10, 0), V(0, 10, 0)]
    sk.addGeometry([Part.LineSegment(pts[i], pts[(i + 1) % 4]) for i in range(4)], False)


def edit_roots(view):
    """How many times the session's editing root is in the view's graph"""
    from pivy import coin

    graph = view.getViewer().getSoRenderManager().getSceneGraph()
    search = coin.SoSearchAction()
    search.setName("EditingRoot")
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(graph)
    return search.getPaths().getLength()


def activate(view):
    FreeCADGui.getMainWindow().setActiveWindow(view)
    pump(0.2)


def in_edit(gdoc, view):
    """(what the document answers in edit with this view active, the editing
    root's count in its graph)"""
    activate(view)
    vp = gdoc.getInEdit()
    return (vp.Object.Name if vp else None, edit_roots(view))


def load_case():
    path = os.path.join(OUT, "edit-while-loading.FCStd")
    doc = FreeCAD.newDocument("ClaimLoad")
    body = doc.addObject("PartDesign::Body", "Body")
    square(body.newObject("Sketcher::SketchObject", "Sketch"))
    for i in range(COUNT):
        box = doc.addObject("Part::Box", "Box%04d" % i)
        box.Placement.Base = V(12 * (i % 50) + 30, 12 * (i // 50), 0)
    doc.recompute()
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)

    doc = FreeCAD.openDocument(path)
    gdoc = FreeCADGui.getDocument(doc.Name)
    # As a double-click on the sketch's tree item: once the load has made its
    # view provider. Not looked up with gdoc.getObject(), which finishes the
    # load's restore of every view provider first.
    start = time.time()
    while True:
        try:
            gdoc.setEdit(doc.getObject("Sketch"), 0)
            break
        except ValueError:
            if time.time() - start > 30:
                raise
            QtWidgets.QApplication.processEvents()
            time.sleep(0.005)
    loading = doc.Loading
    note("INFO 1. the edit began %.2f s after the open, still loading: %s"
         % (time.time() - start, loading))
    check("1. the instrument: the edit began while the document loaded", loading is True, loading)
    end = time.time() + 60
    while doc.Loading and time.time() < end:
        pump(0.2)
    pump(1)
    view = gdoc.mdiViewsOfType("Gui::View3DInventor")[0]
    name, roots = in_edit(gdoc, view)
    check("1. once the load is over the view is still in the edit: getInEdit the sketch, "
          "its editing root in the view, the task panel open",
          not doc.Loading and name == "Sketch" and roots > 0
          and FreeCADGui.Control.activeDialog(),
          (doc.Loading, name, roots, FreeCADGui.Control.activeDialog()))
    gdoc.resetEdit()
    pump(0.5)
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)


def claim_case(per_view):
    tag = "PerViewEdit %s" % ("on" if per_view else "off")
    VIEW.SetBool("PerViewEdit", per_view)
    doc = FreeCAD.newDocument("Claim" + ("PerView" if per_view else "Shared"))
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    square(sk)
    part = doc.addObject("App::Part", "Part")
    doc.recompute()
    gdoc = FreeCADGui.getDocument(doc.Name)
    FreeCADGui.runCommand("Std_ViewCreate")
    pump(0.5)
    views = gdoc.mdiViewsOfType("Gui::View3DInventor")
    if not check("2. %s: the instrument: two 3D views" % tag, len(views) == 2, len(views)):
        FreeCAD.closeDocument(doc.Name)
        return
    first, second = views
    activate(first)
    gdoc.setEdit(sk, 0)
    pump(0.5)
    before = [in_edit(gdoc, v) for v in views]
    check("2. %s: the instrument: the view the edit began in is in it" % tag,
          before[0][0] == "Sketch" and before[0][1] > 0, before)
    activate(first)
    part.addObject(sk)
    pump(0.5)
    claimed = sk in part.Group
    after = [in_edit(gdoc, v) for v in views]
    # the task panel shown follows the active view's edit (PerViewEdit): asked
    # with the edit's own view active
    activate(first)
    panel = FreeCADGui.Control.activeDialog()
    check("2. %s: the sketch put in a Part, the edit's view is still in it, its task panel "
          "open" % tag,
          claimed and after[0][0] == "Sketch" and after[0][1] > 0 and panel,
          (claimed, after[0], panel))
    check("2. %s: ... and the other view is in the edit as it was" % tag,
          after[1] == before[1], (before[1], after[1]))
    activate(first)
    gdoc.resetEdit()
    pump(0.5)
    left = [in_edit(gdoc, v) for v in views]
    check("2. %s: leaving the edit ends it for the document" % tag,
          all(n is None and r == 0 for n, r in left) and not FreeCADGui.Control.activeDialog(),
          left)
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)


def remove_case():
    VIEW.SetBool("PerViewEdit", HAD_PER_VIEW)
    doc = FreeCAD.newDocument("ClaimRemove")
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    square(sk)
    doc.recompute()
    gdoc = FreeCADGui.getDocument(doc.Name)
    view = gdoc.mdiViewsOfType("Gui::View3DInventor")[0]
    activate(view)
    gdoc.setEdit(sk, 0)
    pump(0.5)
    doc.removeObject("Sketch")
    pump(0.5)
    during = in_edit(gdoc, view)
    check("3. the object in edit removed: the document keeps it and the edit goes on",
          doc.getObject("Sketch") is not None and during[0] == "Sketch", during)
    gdoc.resetEdit()
    pump(0.5)
    after = in_edit(gdoc, view)
    check("3. ... the edit then ended, nothing is in edit", after == (None, 0), after)
    doc.recompute()
    pump(0.5)
    check("3. ... and the next recompute takes the object", doc.getObject("Sketch") is None,
          [o.Name for o in doc.Objects])
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)


def run():
    try:
        FreeCADGui.getMainWindow().showMaximized()
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        load_case()
        claim_case(True)
        claim_case(False)
        remove_case()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        VIEW.SetBool("PerViewEdit", HAD_PER_VIEW)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
