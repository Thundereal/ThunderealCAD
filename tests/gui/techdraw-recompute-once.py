"""A drawing's objects are made once in one recompute, in the GUI too.

In the GUI a view's geometry is made off the main thread, and its callbacks
(DrawViewPart::postHlrTasks, postFaceExtractionTasks, DrawProjGroup::
reportReady) arrive as events. They used to recompute the view's balloons,
dimensions and group by hand, so a recompute made a dimension once and its
own view's callback made it again after it ended -- and where the recompute
ran long enough for the progress bar to pump events (more than 200 ms between
its steps), the callback landed inside the recompute, before or after the
engine's own making. A small drawing shows it with one slow object in the
recompute: a FeaturePython that sleeps.

The same drawing twice, without and with the slow object. Every object
touched, one recompute, then the callbacks of that recompute's own builds
waited for. Counted with a document observer (signalRecomputedObject):

- each drawing object is made at most once inside the recompute;
- none is made again after it, by a callback of the recompute's own builds;
- the drawing is right at the end: every object valid, the dimension
  measuring the box.
"""

import json
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part  # noqa: F401
import TechDraw  # noqa: F401
from FreeCAD import Units
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DRAWING = (
    "TechDraw::DrawPage",
    "TechDraw::DrawViewPart",
    "TechDraw::DrawProjGroup",
    "TechDraw::DrawProjGroupItem",
    "TechDraw::DrawViewDimension",
    "TechDraw::DrawViewBalloon",
)
SLOW_SECONDS = 0.6


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


class Slow:
    def __init__(self, obj):
        obj.addProperty("App::PropertyFloat", "Seconds")
        obj.Proxy = self

    def execute(self, obj):
        time.sleep(obj.Seconds)

    def dumps(self):
        return None

    def loads(self, state):
        return None


class Made:
    def __init__(self, name):
        self.doc = name
        self.serial = 0
        self.inside = False
        self.counts = {}
        self.last = time.time()

    def slotBeforeRecomputeDocument(self, doc):
        if doc.Name == self.doc:
            self.serial += 1
            self.inside = True

    def slotRecomputedDocument(self, doc):
        if doc.Name == self.doc:
            self.inside = False

    def slotRecomputedObject(self, obj):
        if obj.Document.Name != self.doc:
            return
        self.last = time.time()
        key = self.serial if self.inside else "out"
        per = self.counts.setdefault(key, {})
        per[obj.Name] = per.get(obj.Name, 0) + 1


def settle(made, quiet=2.0, most=30.0):
    """The callbacks of the builds waited for: no making for `quiet` s"""
    end = time.time() + most
    while time.time() < end:
        pump(0.2)
        if time.time() - made.last > quiet:
            return True
    return False


def longest(view):
    best, name = -1.0, None
    for i, edge in enumerate(view.getVisibleEdges()):
        if edge.Length > best:
            best, name = edge.Length, "Edge%d" % i
    return name


def drawing(slow):
    doc = FreeCAD.newDocument("TDRecomputeOnceGui")
    box = doc.addObject("Part::Box", "Box")
    box.Length = 30.0
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tpl.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_LandscapeTD.svg"
    )
    page.Template = tpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    view.X = Units.Quantity(60.0, Units.Length)
    view.Y = Units.Quantity(150.0, Units.Length)
    group = doc.addObject("TechDraw::DrawProjGroup", "ProjGroup")
    page.addView(group)
    group.Source = [box]
    front = group.addProjection("Front")
    group.X = Units.Quantity(200.0, Units.Length)
    group.Y = Units.Quantity(150.0, Units.Length)
    if slow:
        s = doc.addObject("App::FeaturePython", "Slow")
        Slow(s)
        s.Seconds = SLOW_SECONDS
    doc.recompute()
    pump(3)
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dimension")
    dim.Type = "Distance"
    dim.References2D = [(view, longest(view))]
    page.addView(dim)
    balloon = doc.addObject("TechDraw::DrawViewBalloon", "Balloon")
    balloon.SourceView = view
    balloon.OriginX = view.X + Units.Quantity(10.0, Units.Length)
    balloon.OriginY = view.Y + Units.Quantity(10.0, Units.Length)
    page.addView(balloon)
    gb = doc.addObject("TechDraw::DrawViewBalloon", "GroupBalloon")
    gb.SourceView = front
    page.addView(gb)
    doc.recompute()
    pump(3)
    return doc


def phase(slow):
    tag = "with a slow object" if slow else "plain"
    doc = drawing(slow)
    names = sorted(o.Name for o in doc.Objects if o.TypeId in DRAWING)
    made = Made(doc.Name)
    FreeCAD.addDocumentObserver(made)
    try:
        settle(made, quiet=1.0, most=10.0)
        made.counts = {}
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        settled = settle(made)
    finally:
        FreeCAD.removeDocumentObserver(made)
    inside = made.counts.get(made.serial, {})
    after = {n: c for n, c in made.counts.get("out", {}).items() if n in names}
    twice = {n: c for n, c in inside.items() if n in names and c > 1}
    missing = [n for n in names if n not in inside]
    counts = {str(k): v for k, v in made.counts.items()}
    note("NOTE %s: %s" % (tag, json.dumps(counts, sort_keys=True)))
    check("%s: the callbacks of the recompute's builds settle" % tag, settled)
    check("%s: the recompute makes every drawing object" % tag, not missing, missing)
    check("%s: each drawing object is made at most once in the recompute" % tag,
          not twice, twice)
    check("%s: none is made again after the recompute, by its own builds' callbacks" % tag,
          not after, after)
    bad = [n for n in names if not doc.getObject(n).isValid()]
    check("%s: every drawing object is valid at the end" % tag, not bad, bad)
    value = doc.getObject("Dimension").getRawValue()
    check("%s: the dimension measures the box" % tag, abs(value - 30.0) < 1e-3, value)
    FreeCAD.closeDocument(doc.Name)
    pump(1)


def run():
    try:
        phase(False)
        phase(True)
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    # closed here, not by the window: an unsaved one would ask
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
