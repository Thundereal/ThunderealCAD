"""A migration recompute ends the same whoever makes it: in this process,
threaded or with MakeInline, or by a worker (docs/WorkerProcess.md sec 111,
313).

A cut solid on a page in three views, with 24 DistanceX/DistanceY
dimensions on pairs of each view's vertices, all of them top-level objects.
Saved with the hole moved and the cutout taken clear of the solid after the
projection was stored, and the boxes' shapes without element names (each
keeping its placement), so the file asks for the migration and its
recompute numbers the views' vertices afresh. The page is open when the
migration is accepted. Claims, per route:
  - the recompute ends, by a worker where asked (one applied, none failed);
  - in process, some dimensions are in error (the cutout's corners are
    gone) and some valid;
  - every dimension's references, its formatted value and its error state
    are the in-process threaded route's: some followed to their vertices'
    new numbers by name, some in error; by a worker, before sec 111, all 24
    kept their old references, unjudged, and measured whatever vertex now
    held the old number.

The first fixture lost the cutout's placement with its shape (makeBox
without one), which moved the cutout and left 16 dimensions in error for
a reason the test did not intend (sec 111, "the fixture's fault").
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCPARAM = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
TD = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def making(doc):
    for obj in doc.Objects:
        ask = getattr(obj, "waitingForResult", None)
        if ask is not None and ask():
            return True
    return False


def settle(doc, seconds=60):
    end = time.time() + seconds
    while making(doc) and time.time() < end:
        pump(0.1)


def dimensions(doc):
    return [o for o in doc.Objects if o.TypeId.startswith("TechDraw::DrawViewDimension")]


def make(path):
    DOCPARAM.SetBool("ContentStringIds", False)
    try:
        doc = FreeCAD.newDocument("Routes313")
    finally:
        DOCPARAM.RemBool("ContentStringIds")
    a = doc.addObject("Part::Box", "A")
    a.Length, a.Width, a.Height = 40, 30, 20
    b = doc.addObject("Part::Cylinder", "B")
    b.Radius = 6
    b.Height = 40
    b.Placement.Base = FreeCAD.Vector(12, 15, -5)
    c = doc.addObject("Part::Box", "C")
    c.Length, c.Width, c.Height = 10, 40, 8
    c.Placement.Base = FreeCAD.Vector(30, -5, 14)
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base = a
    cut.Tool = b
    cut2 = doc.addObject("Part::Cut", "Cut2")
    cut2.Base = cut
    cut2.Tool = c
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg"
    )
    page.Template = template
    views = []
    for name, d, x in (("Front", (0, -1, 0), 60), ("Top", (0, 0, 1), 150), ("Right", (1, 0, 0), 240)):
        v = doc.addObject("TechDraw::DrawViewPart", name)
        page.addView(v)
        v.Source = [cut2]
        v.Direction = FreeCAD.Vector(*d)
        v.X, v.Y = x, 150
        views.append(v)
    doc.recompute()
    settle(doc)
    k = 0
    for v in views:
        for i, j in ((0, 1), (1, 2), (0, 3), (2, 5)):
            for kind in ("DistanceX", "DistanceY"):
                dim = doc.addObject("TechDraw::DrawViewDimension", "Dim%02d" % k)
                k += 1
                dim.Type = kind
                dim.References2D = [(v, "Vertex%d" % i), (v, "Vertex%d" % j)]
                page.addView(dim)
    doc.recompute()
    settle(doc)
    # the hole moved after the projection was stored: the migration's
    # recompute numbers the views' vertices afresh
    b.Placement.Base = FreeCAD.Vector(8, 15, -5)
    # and the cutout gone (the box clear of the solid): what was made on its corners has no element
    # there any more, in error on every route
    c.Placement.Base = FreeCAD.Vector(60, -5, 14)
    # shapes with no element names: the file asks for the migration
    for obj in (a, c):
        # keeping its placement: the box's shape put without one moves it
        bare = Part.makeBox(obj.Length.Value, obj.Width.Value, obj.Height.Value)
        bare.Placement = obj.Placement
        obj.Shape = bare
    for obj in doc.Objects:
        if obj not in (b, c):
            obj.purgeTouched()
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(1)


def migrated(path, worker, inline):
    """Opened with the page shown, the migration accepted; what each
    dimension ended with, and the pool's account"""
    WORKERS.SetBool("RecomputeCommand", worker)
    if inline:
        TD.SetBool("MakeInline", True)
    st = {"yes": False}

    def look():
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
                if "migration" in w.text() and not st["yes"]:
                    st["yes"] = True
                    doc = FreeCAD.ActiveDocument
                    FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
                    pump(3)
                    w.button(QtWidgets.QMessageBox.Yes).click()
                elif st["yes"]:
                    w.close()

    t = QtCore.QTimer()
    t.timeout.connect(look)
    t.start(50)
    try:
        doc = FreeCAD.openDocument(path)
        pool = FreeCAD.workerPool(doc)
        end = time.time() + 180
        quiet = 0
        while time.time() < end and quiet < 30:
            pump(0.1)
            busy = pool.recomputing() or doc.Recomputing or making(doc)
            quiet = 0 if (not st["yes"] or busy) else quiet + 1
        pump(3)
        ended = {}
        for d in dimensions(doc):
            ended[d.Name] = (
                tuple(d.References2D[0][1]),
                d.getText() if "Invalid" not in d.State else "",
                "Invalid" in d.State,
            )
        info = pool.recomputeInfo()
        FreeCAD.closeDocument(doc.Name)
        pump(1)
        return st["yes"], ended, info
    finally:
        t.stop()
        WORKERS.RemBool("RecomputeCommand")
        TD.RemBool("MakeInline")


def run():
    try:
        path = os.path.join(OUT, "routes313.FCStd")
        make(path)
        asked, here, _ = migrated(path, False, False)
        check("the migration asked and accepted", asked)
        check("24 dimensions after it", len(here) == 24, len(here))
        check("some in error, the cutout's corners gone", any(v[2] for v in here.values()),
              sorted(n for n, v in here.items() if v[2]))
        check("some valid, followed or kept", any(not v[2] for v in here.values()))
        note("INFO in process: %d in error, %d references moved" % (
            sum(v[2] for v in here.values()),
            sum(1 for v in here.values() if v[0] != ("Vertex0", "Vertex1"))))
        for name, worker, inline in (
            ("in process, MakeInline", False, True),
            ("by a worker", True, False),
        ):
            asked, ended, info = migrated(path, worker, inline)
            check(name + ": the migration asked and accepted", asked)
            if worker:
                check(
                    name + ": made by the worker",
                    info.get("Applied") == 1 and info.get("Failed") == 0,
                    {k: info.get(k) for k in ("Applied", "Cancelled", "Failed", "Reason")},
                )
            differ = sorted(
                (n, here.get(n), ended.get(n))
                for n in set(here) | set(ended)
                if here.get(n) != ended.get(n)
            )
            check(
                name + ": every dimension ends as in process (references, value, error)",
                not differ,
                differ[:4],
            )
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        WORKERS.RemBool("RecomputeCommand")
        TD.RemBool("MakeInline")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
