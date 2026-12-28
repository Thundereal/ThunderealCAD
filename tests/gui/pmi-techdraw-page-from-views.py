"""A TechDraw page from PMI views (docs/GDandT.md sec 9 item 6, P4), driven
as a user drives it.

The PMI test part (PMITests.TestDrawing) with three PMI views: the plan
showing the flatness, the position and the hole's size; the elevation showing
datum A; the top again clipped at half height, showing the position and the
hole's size. Selected, TechDraw_PageFromPMIViews makes the page.

Claims:
  - the command makes a page with a view per PMI view, named after it, and
    for the clipped one a section on a base view;
  - once the views are projected -- in the GUI on their threads -- each gets
    what its PMI view shows, and nothing else: the frames, the datum, the
    linked dimension; the section has the hole's, not the top's flatness;
  - the page draws them (vg renderer);
  - the PMI views' cameras changed after -- the plan turned a quarter, the
    elevation made the right, the cut moved down -- TechDraw_SyncPMIViews
    on the page makes the views look as they do now, and once projected
    again their annotations follow;
  - an annotation put into a PMI view after marks the page, and the command
    brings it, all else staying where it is, in one undo step (register 1162).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STEPS = []
STATE = {}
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


def on(view):
    """What is drawn on \\a view from the model: its callouts' and its
    dimensions' 3D objects"""
    doc = STATE["doc"]
    calls = sorted(c.Source.Name for c in doc.Objects
                   if c.isDerivedFrom("TechDraw::DrawPMICallout") and c.SourceView == view
                   and c.Source)
    dims = sorted(d.Source.Name for d in doc.Objects
                  if d.isDerivedFrom("TechDraw::DrawViewDimension") and d.Source
                  and d.References2D and d.References2D[0][0] == view)
    return calls, dims


def a_new_page(tries=40):
    """Where a page is there already the command asks on which: a new one"""
    box = QtWidgets.QApplication.activeModalWidget()
    if box is not None and box.objectName() == "PMIViewsPage":
        box.findChild(QtWidgets.QComboBox).setCurrentIndex(0)
        box.accept()
    elif tries:
        QtCore.QTimer.singleShot(100, lambda: a_new_page(tries - 1))


@step(1000)
def make():
    import TechDrawGui  # noqa: F401 -- the view providers
    from PMITests.TestDrawing import TestImportModelAnnotations

    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    t = TestImportModelAnnotations("test_what_faces_the_view_and_shows")
    t.setUp()
    STATE["test"] = t
    doc = STATE["doc"] = t.doc
    pset = doc.getObject("PMI")

    def pmi_view(name, standard):
        v = doc.addObject("PMI::View", name)
        pset.addObject(v)
        v.Standard = standard
        return v

    top, front, cut = pmi_view("Plan", "Top"), pmi_view("Elevation", "Front"), \
        pmi_view("Cut", "Top")
    cut.Clip = True
    cut.ClipPlane = FreeCAD.Placement(V(120, 60, 10), FreeCAD.Rotation())
    for name in ("Flatness", "Position", "HoleSize"):
        doc.getObject(name).Views = [top]
    for name in ("Position", "HoleSize"):
        o = doc.getObject(name)
        o.Views = o.Views + [cut]
    doc.getObject("DatumA").Views = [front]
    doc.recompute()
    STATE["pviews"] = [top, front, cut]


@step(500)
def run_command():
    FreeCADGui.Selection.clearSelection()
    for v in STATE["pviews"]:
        FreeCADGui.Selection.addSelection(v)
    before = set(o.Name for o in STATE["doc"].Objects)
    a_new_page()
    FreeCADGui.runCommand("TechDraw_PageFromPMIViews")
    FreeCADGui.Selection.clearSelection()
    pages = [o for o in STATE["doc"].Objects
             if o.isDerivedFrom("TechDraw::DrawPage") and o.Name not in before]
    if not check("the command makes a page", len(pages) == 1, len(pages)):
        raise RuntimeError("no page")
    page = STATE["page"] = pages[0]
    drawn = [o for o in page.Views if o.isDerivedFrom("TechDraw::DrawViewPart")]
    check("they are named PMI Drawing, the section's base PMI Drawing Base",
          sorted(o.Label for o in drawn) ==
          ["PMI Drawing", "PMI Drawing Base", "PMI Drawing001", "PMI Drawing002"],
          sorted(o.Label for o in drawn))
    views = {(o.PMIView.Label + " view" if hasattr(o, "PMIView") else "Cut base"): o
             for o in drawn}
    STATE["views"] = views
    check("a view per PMI view, and the section's base",
          sorted(views) == ["Cut base", "Cut view", "Elevation view", "Plan view"], sorted(views))
    check("the clipped one a section on it",
          views["Cut view"].isDerivedFrom("TechDraw::DrawViewSection")
          and views["Cut view"].BaseView == views["Cut base"])
    STATE["t0"] = time.time()


def imported():
    v = STATE["views"]
    return {"Plan": on(v["Plan view"]), "Elevation": on(v["Elevation view"]),
            "Cut": on(v["Cut view"])}


WANT = {"Plan": (["Flatness", "Position"], ["HoleSize"]),
        "Elevation": (["DatumA"], []),
        "Cut": (["Position"], ["HoleSize"])}


@step(500)
def projected():
    # The projections run on threads; the command imports as each is back
    while time.time() - STATE["t0"] < 30 and imported() != WANT:
        loop = QtCore.QEventLoop()
        QtCore.QTimer.singleShot(100, loop.quit)
        loop.exec_()
    got = imported()
    check("each view gets what its PMI view shows, once projected", got == WANT, got)
    note("waited %.1f s" % (time.time() - STATE["t0"]))


@step(2000)
def drawn():
    import TechDrawGui
    from PySide import QtGui

    path = os.path.join(OUT, "page-vg.png")
    TechDrawGui.renderPageVg(STATE["page"], path, 1200, 850)
    img = QtGui.QImage(path)
    n = 0
    if not img.isNull():
        for y in range(img.height()):
            for x in range(img.width()):
                p = img.pixel(x, y)
                r, g, b = (p >> 16) & 255, (p >> 8) & 255, p & 255
                if r + g + b < 300 and max(r, g, b) - min(r, g, b) < 24:
                    n += 1
    check("the page draws them", n > 3000, "%d dark pixels" % n)


def flatness_tip():
    """Where the flatness's leader ends on the plan, unscaled, y up: on the
    top face, with a dot (871)"""
    for c in STATE["doc"].Objects:
        if c.isDerivedFrom("TechDraw::DrawPMICallout") and c.Source \
                and c.Source.Name == "Flatness" and c.SourceView == STATE["views"]["Plan view"]:
            return c.OriginX.Value, c.OriginY.Value
    return None


def on_top(tip, x, y):
    return tip is not None and abs(tip[0]) < x and abs(tip[1]) < y \
        and tip[0] ** 2 + tip[1] ** 2 > 9


@step(500)
def sync_command():
    tip = flatness_tip()
    # The top, 40 along x and 20 along y about its middle, where the hole is
    check("the plan's flatness ends on the top face, off its hole", on_top(tip, 20, 10), tip)
    top, front, cut = STATE["pviews"]
    page = STATE["page"]
    # The icon as drawn: each change builds a QIcon of its own
    STATE["icon"] = page.ViewObject.Icon.pixmap(16, 16).toImage()
    top.Camera = FreeCAD.Placement(
        top.Camera.Base, top.Camera.Rotation.multiply(FreeCAD.Rotation(V(0, 0, 1), 90)))
    front.Standard = "Right"
    cut.ClipPlane = FreeCAD.Placement(V(120, 60, 8), FreeCAD.Rotation())
    STATE["doc"].recompute()
    FreeCADGui.updateGui()
    # Said, before anything is synced: marked, its tree icon the page's
    # that is not kept up to date
    check("the page out of sync is marked, its tree icon another",
          getattr(page, "PMIOutOfSync", False)
          and page.ViewObject.Icon.pixmap(16, 16).toImage() != STATE["icon"],
          getattr(page, "PMIOutOfSync", None))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(STATE["page"])
    FreeCADGui.updateGui()
    cmd = FreeCADGui.Command.get("TechDraw_SyncPMIViews")
    check("Sync PMI Views is offered for the page", cmd is not None and cmd.isActive())
    FreeCADGui.runCommand("TechDraw_SyncPMIViews")
    FreeCADGui.Selection.clearSelection()
    v = STATE["views"]
    check("the views look as the cameras do now: the plan turned, the elevation the right, "
          "the section cut where the plane is",
          v["Plan view"].XDirection.isEqual(V(0, 1, 0), 1e-9)
          and v["Elevation view"].Direction.isEqual(V(1, 0, 0), 1e-9)
          and abs(v["Cut view"].SectionOrigin.z - 8) < 1e-9,
          (v["Plan view"].XDirection, v["Elevation view"].Direction,
           v["Cut view"].SectionOrigin))
    STATE["t0"] = time.time()


def resynced():
    tip = flatness_tip()
    return (on_top(tip, 10, 20) and imported() == WANT
            and not any(v.waitingForResult() for v in STATE["views"].values()))


@step(500)
def reimported():
    while time.time() - STATE["t0"] < 30 and not resynced():
        loop = QtCore.QEventLoop()
        QtCore.QTimer.singleShot(100, loop.quit)
        loop.exec_()
    check("once projected again, their annotations follow: the flatness on the top face, "
          "now upright", resynced(), (flatness_tip(), imported()))
    note("waited %.1f s" % (time.time() - STATE["t0"]))
    box = STATE["views"]["Cut view"].getCutPieces().BoundBox
    check("the section keeps what is below the plane", abs(box.ZMax - 8) < 1e-6, box.ZMax)
    dims = [d for d in STATE["doc"].Objects if d.isDerivedFrom("TechDraw::DrawViewDimension")
            and d.Source and d.References2D[0][0] == STATE["views"]["Plan view"]]
    check("the hole's diameter measures 6 on the turned plan",
          len(dims) == 1 and abs(dims[0].getRawValue() - 6) < 1e-6,
          [d.getRawValue() for d in dims])
    page = STATE["page"]
    FreeCADGui.updateGui()
    check("synced, the mark goes, the icon as it was",
          not page.PMIOutOfSync and page.ViewObject.Icon.pixmap(16, 16).toImage() == STATE["icon"],
          page.PMIOutOfSync)


def places():
    return {o.Name: (o.X.Value, o.Y.Value) for o in STATE["page"].Views
            if getattr(o, "Source", None) and hasattr(o, "X") and not hasattr(o, "PMIView")}


@step(500)
def added():
    doc, page = STATE["doc"], STATE["page"]
    flat, front = doc.getObject("Flatness"), STATE["pviews"][1]
    STATE["places"] = places()
    flat.Views = flat.Views + [front]
    doc.recompute()
    FreeCADGui.updateGui()
    check("an annotation put into a PMI view after marks the page",
          page.PMIOutOfSync and imported() == WANT, (page.PMIOutOfSync, imported()))
    STATE["steps"] = doc.UndoCount
    FreeCADGui.Selection.addSelection(page)
    FreeCADGui.updateGui()
    FreeCADGui.runCommand("TechDraw_SyncPMIViews")
    FreeCADGui.Selection.clearSelection()
    STATE["t0"] = time.time()


@step(500)
def brought():
    doc, page = STATE["doc"], STATE["page"]
    want = dict(WANT, Elevation=(["DatumA", "Flatness"], []))
    while time.time() - STATE["t0"] < 30 and imported() != want:
        loop = QtCore.QEventLoop()
        QtCore.QTimer.singleShot(100, loop.quit)
        loop.exec_()
    FreeCADGui.updateGui()
    check("Sync PMI Views brings it, and the mark goes",
          imported() == want and not page.PMIOutOfSync, (imported(), page.PMIOutOfSync))
    now = places()
    moved = {n: (p, now.get(n)) for n, p in STATE["places"].items()
             if n not in now or abs(p[0] - now[n][0]) + abs(p[1] - now[n][1]) > 1e-6}
    check("all else stays where it is", STATE["places"] and not moved, moved)
    check("in one undo step", doc.UndoCount == STATE["steps"] + 1,
          (STATE["steps"], doc.UndoCount))
    doc.undo()
    doc.recompute()
    FreeCADGui.updateGui()
    check("undone, it is off the page and the page is marked",
          imported() == WANT and page.PMIOutOfSync, (imported(), page.PMIOutOfSync))


def finish():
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

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (
                fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
