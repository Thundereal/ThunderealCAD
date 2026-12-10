"""A drawing's objects are made once in one recompute, in the GUI too.

In the GUI a view's geometry is made off the main thread, and its callbacks
(DrawViewPart::postHlrTasks, postFaceExtractionTasks, DrawProjGroup::
reportReady) arrive as events. They used to recompute the view's balloons,
dimensions and group by hand, so a recompute made a dimension once -- against
a view with nothing drawn yet -- and its own view's callback made it again
after it ended; where the recompute ran long enough for the progress bar to
pump events, the callback landed inside the recompute, before or after the
engine's own making. Now the engine passes over an object that waits for a
making still running (App::DocumentObject::waitsForInputs), and the making's
end makes it, once (register 297).

Counted with a document observer (signalRecomputedObject); "touched" is the
object's State. Claims, each drawing a box:

- success, plain and with a slow object in the recompute (the callbacks land
  inside it): every drawing object is made exactly once, by the recompute or
  by its view's callback, none twice; nothing of the drawing is left touched;
  every object valid, the dimension measuring the box;
- a making superseded by a second recompute while it runs (the first one's
  end never comes): the balloons, dimensions and group are made exactly once
  over both recomputes and the end; nothing left touched;
- the view deleted while it projects (its dimension and balloon go with it):
  nothing deleted is made after, and what is left ends untouched, but the
  page the deletion itself touched;
- the document closed while its views project: nothing is made after;
- a late failure (a section whose plane is behind the box): no object made
  twice -- the section is announced twice, by its recompute and by its late
  error -- and the touched and in-error sets those of the inline making;
- a recompute the Recompute command hands to a worker: put in, no drawing
  object made twice, nothing left touched.
"""

import json
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
import TechDraw  # noqa: F401
from FreeCAD import Units
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DRAWING = (
    "TechDraw::DrawPage",
    "TechDraw::DrawViewPart",
    "TechDraw::DrawViewSection",
    "TechDraw::DrawProjGroup",
    "TechDraw::DrawProjGroupItem",
    "TechDraw::DrawViewDimension",
    "TechDraw::DrawViewBalloon",
)
DERIVED = (
    "TechDraw::DrawProjGroup",
    "TechDraw::DrawViewDimension",
    "TechDraw::DrawViewBalloon",
)
SLOW_SECONDS = 0.6
V = FreeCAD.Vector
TDPREF = "User parameter:BaseApp/Preferences/Mod/TechDraw/General"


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


def inline(on):
    FreeCAD.ParamGet(TDPREF).SetBool("MakeInline", on)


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
    """Each object's makings, per document recompute ("out" between)"""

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

    def total(self, names):
        got = {}
        for per in self.counts.values():
            for n, c in per.items():
                if n in names:
                    got[n] = got.get(n, 0) + c
        return got

    def dump(self):
        return json.dumps({str(k): v for k, v in self.counts.items()}, sort_keys=True)


def waiting(doc):
    try:
        return [o.Name for o in doc.Objects
                if hasattr(o, "waitingForResult") and o.waitingForResult()]
    except Exception:
        return []


def settle(made, doc=None, quiet=2.0, most=60.0):
    """No view projecting and no making for `quiet` s"""
    end = time.time() + most
    while time.time() < end:
        pump(0.2)
        if doc is not None and waiting(doc):
            continue
        if time.time() - made.last > quiet:
            return True
    return False


def longest(view):
    best, name = -1.0, None
    for i, edge in enumerate(view.getVisibleEdges()):
        if edge.Length > best:
            best, name = edge.Length, "Edge%d" % i
    return name


def template(doc, page):
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tpl.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_LandscapeTD.svg"
    )
    page.Template = tpl


def drawing(name, slow=False):
    doc = FreeCAD.newDocument(name)
    box = doc.addObject("Part::Box", "Box")
    box.Length = 30.0
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template(doc, page)
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = V(0, 0, 1)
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


def names_of(doc, types=DRAWING):
    return sorted(o.Name for o in doc.Objects if o.TypeId in types)


def touched(doc, names):
    return sorted(n for n in names if doc.getObject(n) and "Touched" in doc.getObject(n).State)


def observe(doc):
    made = Made(doc.Name)
    FreeCAD.addDocumentObserver(made)
    settle(made, doc, quiet=1.0, most=10.0)
    made.counts = {}
    return made


def touch_all(doc):
    for obj in doc.Objects:
        obj.touch()


def success(slow):
    tag = "with a slow object" if slow else "plain"
    doc = drawing("TDOnceGui", slow)
    names = names_of(doc)
    made = observe(doc)
    try:
        touch_all(doc)
        doc.recompute()
        settled = settle(made, doc)
    finally:
        FreeCAD.removeDocumentObserver(made)
    total = made.total(names)
    note("NOTE %s: %s" % (tag, made.dump()))
    check("%s: the callbacks of the recompute's makings settle" % tag, settled)
    check("%s: no drawing object is made twice" % tag,
          not {n: c for n, c in total.items() if c > 1}, total)
    check("%s: every drawing object is made exactly once, by the recompute or by its "
          "view's callback" % tag, all(total.get(n) == 1 for n in names), total)
    check("%s: nothing of the drawing is left touched" % tag,
          not touched(doc, names), touched(doc, names))
    bad = [n for n in names if not doc.getObject(n).isValid()]
    check("%s: every drawing object is valid at the end" % tag, not bad, bad)
    value = doc.getObject("Dimension").getRawValue()
    check("%s: the dimension measures the box" % tag, abs(value - 30.0) < 1e-3, value)
    FreeCAD.closeDocument(doc.Name)
    pump(1)


def superseded():
    tag = "superseded"
    doc = drawing("TDOnceSuperseded")
    derived = names_of(doc, DERIVED)
    names = names_of(doc)
    made = observe(doc)
    try:
        touch_all(doc)
        doc.recompute()
        # no event let through: the first making's end is not delivered
        running = doc.getObject("View").waitingForResult()
        doc.getObject("View").touch()
        doc.recompute()
        settled = settle(made, doc)
    finally:
        FreeCAD.removeDocumentObserver(made)
    total = made.total(names)
    note("NOTE %s: %s" % (tag, made.dump()))
    check("%s: the view still projects when the second recompute starts" % tag, running)
    check("%s: settles" % tag, settled)
    check("%s: each balloon, dimension and group made exactly once over both recomputes "
          "and the end" % tag, all(total.get(n) == 1 for n in derived),
          {n: total.get(n) for n in derived})
    check("%s: nothing of the drawing is left touched" % tag,
          not touched(doc, names), touched(doc, names))
    value = doc.getObject("Dimension").getRawValue()
    check("%s: the dimension measures the box" % tag, abs(value - 30.0) < 1e-3, value)
    FreeCAD.closeDocument(doc.Name)
    pump(1)


def deleted():
    tag = "view deleted"
    doc = drawing("TDOnceDeleted")
    made = observe(doc)
    gone = ["View", "Dimension", "Balloon"]
    try:
        touch_all(doc)
        doc.recompute()
        running = doc.getObject("View").waitingForResult()
        doc.removeObject("View")
        made.counts = {}
        settled = settle(made, doc)
    finally:
        FreeCAD.removeDocumentObserver(made)
    left = names_of(doc)
    note("NOTE %s: %s" % (tag, made.dump()))
    check("%s: the view still projects when it is deleted" % tag, running)
    check("%s: its dimension and balloon go with it" % tag,
          not [n for n in gone if doc.getObject(n)], [n for n in gone if doc.getObject(n)])
    check("%s: settles" % tag, settled)
    after = made.total(gone)
    check("%s: nothing deleted is made after" % tag, not after, after)
    rest = [n for n in touched(doc, left) if n != "Page"]
    check("%s: what is left ends untouched, but the page the deletion touched" % tag,
          not rest, touched(doc, left))
    FreeCAD.closeDocument(doc.Name)
    pump(1)


def closed():
    tag = "document closed"
    doc = drawing("TDOnceClosed")
    name = doc.Name
    made = observe(doc)
    try:
        touch_all(doc)
        doc.recompute()
        running = waiting(doc)
        FreeCAD.closeDocument(name)
        made.counts = {}
        pump(5)
    finally:
        FreeCAD.removeDocumentObserver(made)
    check("%s: its views still project when it is closed" % tag, running, running)
    check("%s: nothing is made after" % tag, not made.counts, made.counts)


def section_drawing(name, plane):
    doc = FreeCAD.newDocument(name)
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template(doc, page)
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = V(0, 0, 1)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = view
    section.Source = [box]
    section.SectionNormal = V(1, 0, 0)
    section.Direction = V(1, 0, 0)
    section.SectionOrigin = V(5, 5, 5)
    doc.recompute()
    pump(3)
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "DistanceX"
    dim.References2D = [(section, "Edge0")]
    page.addView(dim)
    balloon = doc.addObject("TechDraw::DrawViewBalloon", "Balloon")
    balloon.SourceView = section
    page.addView(balloon)
    doc.recompute()
    pump(3)
    section.SectionOrigin = plane
    return doc


def failing(on):
    inline(False)
    doc = section_drawing("TDOnceFails", V(-5, 5, 5))
    inline(on)
    names = names_of(doc)
    made = observe(doc)
    try:
        touch_all(doc)
        doc.recompute()
        settle(made, doc)
    finally:
        FreeCAD.removeDocumentObserver(made)
    total = made.total(names)
    ends = (touched(doc, [o.Name for o in doc.Objects]),
            sorted(o.Name for o in doc.Objects if "Invalid" in o.State))
    FreeCAD.closeDocument(doc.Name)
    pump(1)
    return total, ends


def failure():
    tag = "late failure"
    try:
        threaded, tends = failing(False)
        inl, iends = failing(True)
    finally:
        inline(False)
    note("NOTE %s: threaded %s %s, inline %s %s" % (tag, threaded, tends, inl, iends))
    # the failed section is announced twice: by its recompute, and by its
    # late error (DrawView::applyLateError tells the views as after one)
    check("%s: no object made twice; the failed section announced by its recompute and "
          "its late error" % tag,
          threaded.get("Section") == 2
          and not {n: c for n, c in threaded.items() if c > 1 and n != "Section"}, threaded)
    check("%s: the touched and in-error sets those of the inline making" % tag,
          tends == iends, (tends, iends))


def by_worker():
    tag = "by a worker"
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
        "AutoSaveTimeout", 0)
    doc = FreeCAD.newDocument("TDOnceWorker")
    plate = doc.addObject("Part::Box", "Plate")
    plate.Length = 200
    plate.Width = 200
    plate.Height = 10
    holes = doc.addObject("Part::Feature", "Holes")
    holes.Shape = Part.makeCompound([
        Part.makeCylinder(3, 30, V(10 + 15 * i, 10 + 15 * j, -10))
        for i in range(12) for j in range(12)])
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base = plate
    cut.Tool = holes
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template(doc, page)
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [cut]
    view.Direction = V(1, 1, 1)
    pool = FreeCAD.workerPool(doc)
    pool.expectedRecompute()  # starts noting the times
    made = Made(doc.Name)
    FreeCAD.addDocumentObserver(made)
    try:
        doc.recompute()
        settle(made, doc)
        dim = doc.addObject("TechDraw::DrawViewDimension", "Dimension")
        dim.Type = "Distance"
        dim.References2D = [(view, longest(view))]
        page.addView(dim)
        balloon = doc.addObject("TechDraw::DrawViewBalloon", "Balloon")
        balloon.SourceView = view
        page.addView(balloon)
        doc.recompute()
        settle(made, doc)
        names = names_of(doc)
        plate.Height = 14
        made.counts = {}
        before = pool.recomputeInfo()
        FreeCADGui.runCommand("Std_Refresh")
        pump(0.3)
        end = time.time() + 120
        while pool.recomputing() and time.time() < end:
            pump(0.05)
        settled = settle(made, doc)
        info = pool.recomputeInfo()
    finally:
        FreeCAD.removeDocumentObserver(made)
    total = made.total(names)
    note("NOTE %s: %s" % (tag, made.dump()))
    check("%s: the Recompute command goes to a worker, whose result is put in" % tag,
          info["Applied"] == before["Applied"] + 1, info)
    check("%s: settles" % tag, settled)
    check("%s: no drawing object is made twice" % tag,
          not {n: c for n, c in total.items() if c > 1}, total)
    check("%s: nothing of the drawing is left touched" % tag,
          not touched(doc, names), touched(doc, names))
    bad = [n for n in names if not doc.getObject(n).isValid()]
    check("%s: every drawing object is valid at the end" % tag, not bad, bad)
    FreeCAD.closeDocument(doc.Name)
    pump(1)


def run():
    try:
        inline(False)
        success(False)
        success(True)
        superseded()
        deleted()
        closed()
        failure()
        by_worker()
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    # closed here, not by the window: an unsaved one would ask
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
