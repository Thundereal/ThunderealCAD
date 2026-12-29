"""A section's dimensions in an older file keep their elements through the
migration recompute, when the section's first making ends inside it
(register 297).

Found on a large migrated file: eleven dimensions on four sections ended in
error -- "the reference ... is not the element it was made on: this change
gave the view's elements other numbers, and no element has the geometry it
was made on". Traced: the open starts each section's first making; its end
(postFaceExtractionTasks) is let through by the migration recompute's
progress bar, inside the recompute, before the engine comes to the section.
Two rules then hand the dimension back and forth: the making's end leaves
it to the recompute, which has it queued (DrawView::leftToTheRecompute);
the recompute makes the section again, and passes over the dimension while
that making runs (DocumentObject::waitsForInputs). It is measured first
against the renumbered projection, and an older file's saved geometry --
no centre it was written under, no element names -- matches nothing there.
Before option A the recompute measured it against the first drawing, which
gave its entries their centres, and the renumbered drawing then found it
by its geometry.

The file: the renumbering fixture's part (td-positional-names-renumbering
.py), a section across its hole and a Distance dimension on every edge of
the section; saved with no projection stored, the fuse's Refine toggled and
the box made taller pending -- the section renumbered and its centre moved
-- the boxes' shapes without element names, so the file asks for the
migration, and the dimensions as an older file has them: saved geometry
without its centres, no saved names. A field of small holes in the box
beside makes the section's making slow enough to be running still when the
migration's recompute begins.

The progress bar lets events through inside a recompute; this test does
not introduce that, it replays it at one fixed point: a document observer,
told the Fuse is recomputed -- inside the recompute, after the dimensions
are queued, before the section, which depends on it -- processes events
until the section's first making has ended, and nowhere else (bounded at
30 s). Claims:
  - threaded: the migration asked and accepted; the section's first making
    running when the recompute began, and ended inside it, before the
    engine came to the section (else the fixture is vacuous: red);
  - the section's dimensions, threaded, end as with MakeInline -- the same
    references, values and errors -- some of them valid. Inline, the
    open's own making ends inside the open, and its end measures them
    against the first drawing;
  - by a worker (the migration recompute handed to it): the same end. The
    route does not exist there: the worker makes inline, so the section's
    first making ends inside the worker's open, as with MakeInline;
  - the same of the file in the standard format, which is what an older file
    is; and of a standard file whose dimensions have their names. The answer
    comes there as the section has its edges and not yet its faces: the copy
    then says that the section is touched, for its source is, a worker left a
    touched view undrawn as the copy opened, and a dimension with neither
    names nor centres had no first drawing to be matched against: it ended in
    error, "the element it was made on is missing" (register 1277). By when
    the answer comes, not by the format, but no script hits that moment in
    this program's own: a leg with the source touched once all is drawn has
    every view and dimension due in the copy, with centres and names;
  - and of a standard file, dimensions on the plain view too, whose objects
    carry any revision: below zero, zero, the largest. An older program saved
    them uninitialised. With one below zero a source nobody wrote read as
    written, its section was left undrawn in the worker's copy, and its
    dimensions ended in error as above (register 1334). Recomputed once more
    they are the same still: no reference moved to another element;
  - and where a source was written as the answer came, to the value it has:
    whatever the reason, a view with such dimensions is drawn as the copy
    opens (register 1334);
  - and by the main process, threaded, where the recompute begins before any
    first drawing has come from the threads: they are held until it is over,
    as many views of a large file wait in the pool. The recompute made the
    views again, the first makings were dropped, and the dimensions, the plain
    view's too, had nothing of the file to be matched against (register 1337);
  - and where it begins with a view's edges drawn and its faces not found yet,
    which its dimensions wait for: they are measured to the edges first, one
    of a face to its face still; and that once: the file saved after it, or a
    new drawing, has nothing drawn on the main thread before a recompute;
  - the exception is self-limiting: after the migration every entry has its
    centre, and the section touched and recomputed, each dimension is made
    exactly once -- by the making's end, the recompute passing over it;
  - and bounded: an entry with no centre after its dimension's first
    measure since the open -- one whose element is gone keeps none -- does
    not bring it back (that dimension made exactly once again);
  - a current file -- its dimensions' entries with their centres and
    names, the same route taken -- never takes it: each section dimension
    made exactly once from the migration recompute on.
"""
import os
import re
import threading
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
import TechDraw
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


def vertices(view):
    out = []
    while True:
        try:
            v = view.getVertexByIndex(len(out))
        except Exception:
            break
        if v is None:
            break
        out.append((round(v.Point.x, 2) + 0.0, round(v.Point.y, 2) + 0.0))
    return out


def dimensions(doc):
    return [o for o in doc.Objects if o.TypeId.startswith("TechDraw::DrawViewDimension")]


def ended_of(doc):
    ended = {}
    for d in dimensions(doc):
        if not d.Name.startswith(("SDim", "PDim", "ADim")):
            continue
        ended[d.Name] = (
            tuple(d.References2D[0][1]),
            d.getText() if "Invalid" not in d.State else "",
            "Invalid" in d.State,
        )
    return ended


def make(path, older=True, schema=None, plain=False, area=False):
    # with no projection stored, as the scanner's sections: the open draws
    # nothing until its own making ends. Kept when each projection is made,
    # so off from the start
    TD.SetBool("StoreProjectedGeometry", False)
    try:
        make_stored_off(path, older, schema, plain, area)
    finally:
        TD.RemBool("StoreProjectedGeometry")


def edges(view):
    n = 0
    while True:
        try:
            if view.getEdgeByIndex(n) is None:
                return n
        except Exception:
            return n
        n += 1


def make_stored_off(path, older, schema, plain, area):
    DOCPARAM.SetBool("ContentStringIds", False)
    try:
        doc = FreeCAD.newDocument("Migrated297")
    finally:
        DOCPARAM.RemBool("ContentStringIds")
    V = FreeCAD.Vector
    # the renumbering fixture's part (td-positional-names-renumbering.py)
    a = doc.addObject("Part::Box", "A")
    hole = doc.addObject("Part::Cylinder", "Hole")
    hole.Radius = 2
    hole.Height = 30
    hole.Placement.Base = V(5, 5, -10)
    step = doc.addObject("Part::Box", "Step")
    step.Length, step.Width, step.Height = 4, 3, 20
    step.Placement.Base = V(3, -1, 8)
    tools = doc.addObject("Part::MultiFuse", "Tools")
    tools.Shapes = [hole, step]
    body = doc.addObject("Part::Cut", "Body")
    body.Base = a
    body.Tool = tools
    b = doc.addObject("Part::Box", "B")
    b.Placement.Base = V(10, 0, 0)
    # a field of small holes in B, clear of the section's plane: the cut
    # takes long enough that the open's own projection of the section is
    # still running when the migration's recompute comes to its dimensions,
    # as on the large model this was found on
    field = doc.addObject("Part::Feature", "Field")
    field.Shape = Part.makeCompound([
        Part.makeCylinder(0.25, 30, V(10.4 + 0.75 * i, 0.4 + 0.75 * j, -10))
        for i in range(12) for j in range(12)])
    holed = doc.addObject("Part::Cut", "Holed")
    holed.Base = b
    holed.Tool = field
    fuse = doc.addObject("Part::MultiFuse", "Fuse")
    fuse.Shapes = [body, holed]
    fuse.Refine = True
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg"
    )
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [fuse]
    view.Direction = V(0, 0, 1)
    doc.recompute()
    settle(doc)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = view
    section.Source = [fuse]
    section.SectionNormal = V(1, 0, 0)
    section.Direction = V(1, 0, 0)
    section.SectionOrigin = V(5, 5, 5)
    doc.recompute()
    settle(doc)
    on = [("SDim%02d" % i, section, i) for i in range(edges(section))]
    if plain:
        # the straight ones, past the field of holes
        on += [("PDim%02d" % i, view, i) for i in range(edges(view))
               if view.getEdgeByIndex(i).Curve.TypeId == "Part::GeomLine"]
    for name, of, i in on:
        dim = doc.addObject("TechDraw::DrawViewDimension", name)
        dim.Type = "Distance"
        dim.References2D = [(of, "Edge%d" % i)]
        page.addView(dim)
    if area:
        dim = doc.addObject("TechDraw::DrawViewDimension", "ADim")
        dim.Type = "Area"
        dim.References2D = [(view, "Face0")]
        page.addView(dim)
    doc.recompute()
    settle(doc)
    # pending in the file: the fuse refined no more -- the section
    # renumbered -- and the box taller -- its centre moved
    fuse.Refine = False
    a.Height = 12
    # shapes with no element names: the file asks for the migration
    for obj in (a, b, step):
        bare = Part.makeBox(obj.Length.Value, obj.Width.Value, obj.Height.Value)
        bare.Placement = obj.Placement
        obj.Shape = bare
    # as an older file has them: saved geometry with no centre it was
    # written under (TechDrawErrors 5) -- given one only when it is matched
    # against a drawing of its view
    # and no names of the elements, written before names were kept
    for dim in dimensions(doc):
        if older:
            dim.SavedGeometryCentres = []
            dim.SavedNames = []
    for obj in doc.Objects:
        if obj not in (a, fuse):
            obj.purgeTouched()
    if schema:
        doc.SaveSchemaVersion = schema
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(1)


def with_revisions(path, out, revision):
    """a copy of the file, each object's revision this one; how many"""
    count = 0
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item)
            if item.filename == "Document.xml":
                data, count = re.subn(rb'(<Object [^>]*\brevision=")-?\d+"',
                                      rb'\g<1>%d"' % revision, data)
            dst.writestr(item, data)
    return count


class Held(QtCore.QRunnable):
    """The threads' pool, one thread, kept busy until let go"""

    def __init__(self):
        super().__init__()
        self.go = threading.Event()
        self.pool = QtCore.QThreadPool.globalInstance()
        self.threads = self.pool.maxThreadCount()
        self.setAutoDelete(False)
        self.pool.setMaxThreadCount(1)
        self.pool.start(self)

    def run(self):
        self.go.wait(120)

    def letGo(self):
        self.go.set()
        self.pool.setMaxThreadCount(self.threads)


class Replay:
    """Inside the migration recompute, told the Fuse is recomputed: events
    processed until the section's first making has ended -- once"""

    def __init__(self):
        self.doc = None
        self.atStart = None
        self.reached = False
        self.endedInside = False
        self.done = False
        # each section dimension's makings, from the first recompute on
        self.counting = False
        self.counts = {}
        self.held = None
        # held: the views with any edge drawn, as the recompute began
        self.drawnAtStart = None
        # held: the edges of the section and of its base view, before the
        # recompute makes its first object
        self.drawnFirst = None
        # held: whether both views waited, as the question was answered, and
        # the dimensions with no centre before the recompute's first object
        self.waitedAtBox = None
        self.uncentredFirst = None
        # held once more, behind the first drawings
        self.again = None

    def section(self, doc):
        return doc.getObject("Section") if doc is not None else None

    def slotBeforeRecomputeDocument(self, doc):
        self.counting = True
        sec = self.section(doc)
        if self.atStart is None and sec is not None:
            self.atStart = sec.waitingForResult()

    def slotRecomputedDocument(self, doc):
        if self.held is not None and self.section(doc) is not None:
            # the later one first: it found one thread and puts back one
            if self.again is not None:
                self.again.letGo()
            self.held.letGo()

    def slotRecomputedObject(self, obj):
        if self.counting and obj.Name.startswith("SDim"):
            self.counts[obj.Name] = self.counts.get(obj.Name, 0) + 1
        if self.held is not None or self.done or obj.Name != "Fuse" \
                or not obj.Document.Recomputing:
            return
        self.done = True
        sec = self.section(obj.Document)
        if sec is None:
            return
        self.reached = True
        end = time.time() + 30
        while sec.waitingForResult() and time.time() < end:
            QtWidgets.QApplication.processEvents()
            time.sleep(0.01)
        self.endedInside = not sec.waitingForResult() and obj.Document.Recomputing


class AfterOthers:
    """Told that the recompute begins after the views' own slot, by being
    connected later: the edges the held views have by then"""

    def __init__(self, replay):
        self.replay = replay

    def slotBeforeRecomputeDocument(self, doc):
        sec = self.replay.section(doc)
        if sec is not None and self.replay.drawnFirst is None:
            self.replay.drawnFirst = (edges(sec), edges(doc.getObject("View")))
            self.replay.uncentredFirst = [
                d.Name for d in dimensions(doc)
                if len(d.SavedGeometryCentres) < len(d.SavedGeometry)
                or not all(d.SavedGeometryCentres)]


def migrated(path, worker, inline, after=None, sourceTouched=False, sourceWritten=False,
             held=False, facesHeld=False):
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
                    sec = doc.getObject("Section")
                    st["before"] = vertices(sec)
                    st["beforeWaiting"] = sec.waitingForResult()
                    if facesHeld:
                        # one thread, in turn: the first drawings, then this
                        # one again, then the faces of what was drawn
                        view = doc.getObject("View")
                        replay.again = Held()
                        replay.held.go.set()
                        t.stop()
                        end = time.time() + 60
                        while not edges(view) and time.time() < end:
                            pump(0.02)
                        t.start(50)
                    if held:
                        view = doc.getObject("View")
                        replay.waitedAtBox = sec.waitingForResult() and view.waitingForResult()
                        replay.drawnAtStart = edges(sec) + edges(view)
                        replay.others = AfterOthers(replay)
                        FreeCAD.addDocumentObserver(replay.others)
                    if sourceTouched:
                        # all drawn first, then due by the source
                        settle(doc)
                        doc.getObject("Fuse").touch()
                        note("INFO the source touched: the section %s, %d vertices"
                             % (sec.State, len(vertices(sec))))
                    if sourceWritten:
                        # to the value it has, and at once
                        fuse = doc.getObject("Fuse")
                        fuse.Refine = not fuse.Refine
                        fuse.Refine = not fuse.Refine
                        note("INFO the source written: %d dimensions without a centre"
                             % len(centred(doc)))
                    w.button(QtWidgets.QMessageBox.Yes).click()
                elif st["yes"]:
                    w.close()

    t = QtCore.QTimer()
    t.timeout.connect(look)
    t.start(50)
    replay = Replay()
    if held:
        replay.held = Held()
    FreeCAD.addDocumentObserver(replay)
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
        sec = doc.getObject("Section")
        note("INFO renumbering %s: %s" % ("inline" if inline else "threaded",
                                          sec.getRenumbering() if sec else None))
        ended = ended_of(doc)
        info = pool.recomputeInfo()
        if after is not None:
            after(doc, replay)
        FreeCAD.closeDocument(doc.Name)
        pump(1)
        return st["yes"], ended, info, replay
    finally:
        FreeCAD.removeDocumentObserver(replay)
        if getattr(replay, "others", None) is not None:
            FreeCAD.removeDocumentObserver(replay.others)
        if held:
            if replay.again is not None:
                replay.again.letGo()
            replay.held.letGo()
        t.stop()
        WORKERS.RemBool("RecomputeCommand")
        TD.RemBool("MakeInline")


class Begun:
    """The projections begun when a recompute's first object is still to be
    made: connected after the views' own slot, which is there by now"""

    def __init__(self):
        self.count = None

    def slotBeforeRecomputeDocument(self, doc):
        if self.count is None:
            self.count = TechDraw._makingCounts()["projections"]


def drawn_before_recompute(open_or_make):
    """The projections made between asking for a recompute and its first
    object, the threads held: what is drawn on this thread; and whether a
    view waited for its drawing then"""
    held = Held()
    begun = Begun()
    FreeCAD.addDocumentObserver(begun)
    doc = None
    try:
        doc = open_or_make()
        pump(0.5)
        views = [o for o in doc.Objects if hasattr(o, "getEdgeByIndex")]
        waiting = any(v.waitingForResult() for v in views)
        for obj in doc.Objects:
            if obj.isDerivedFrom("Part::Feature"):
                obj.touch()
        begun.count = None
        before = TechDraw._makingCounts()["projections"]
        doc.recompute()
        return (begun.count or 0) - before, waiting, begun.count is not None
    finally:
        FreeCAD.removeDocumentObserver(begun)
        held.letGo()
        if doc is not None:
            settle(doc)
            FreeCAD.closeDocument(doc.Name)
            pump(0.5)


def new_drawing():
    doc = FreeCAD.newDocument("New1337")
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg"
    )
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "Distance"
    dim.References2D = [(view, "Edge0")]
    page.addView(dim)
    return doc


def centred(doc):
    """section dimensions with an entry that has no centre"""
    out = []
    for d in dimensions(doc):
        if d.Name.startswith("SDim"):
            centres = list(d.SavedGeometryCentres)
            if len(centres) < len(d.SavedGeometry) or not all(centres):
                out.append(d.Name)
    return out


def recompute_once(doc, replay, touch):
    """the section touched and recomputed: each section dimension's makings"""
    replay.counts = {}
    for name in touch:
        doc.getObject(name).touch()
    doc.recompute()
    settle(doc)
    pump(1)
    return dict(replay.counts)


def run():
    try:
        path = os.path.join(OUT, "migrated297.TStd")
        make(path)
        later = {}

        def afterwards(doc, replay):
            later["uncentred"] = centred(doc)
            later["again"] = recompute_once(doc, replay, ["Section"])
            # an entry with no centre after the first measure: as one whose
            # element is gone, which keeps none
            doc.getObject("SDim00").SavedGeometryCentres = []
            later["bounded"] = recompute_once(doc, replay, ["Section"])

        asked, threaded, _, rp = migrated(path, False, False, afterwards)
        check("threaded: the migration asked and accepted", asked)
        check("threaded: the section's first making was running when the recompute began",
              rp.atStart is True, rp.atStart)
        check("threaded: it ended inside the recompute, before the engine came to the section",
              rp.reached and rp.endedInside, (rp.reached, rp.endedInside))
        asked, inline, _, _ = migrated(path, False, True)
        check("MakeInline: the migration asked and accepted", asked)

        def errors(e):
            return sum(v[2] for v in e.values())

        note("INFO in error: threaded %d of %d, inline %d" % (
            errors(threaded), len(threaded), errors(inline)))
        check("the section's dimensions are there", len(inline) >= 10
              and inline.keys() == threaded.keys(), (len(inline), len(threaded)))
        differ = sorted((n, inline.get(n), threaded.get(n))
                        for n in set(inline) | set(threaded)
                        if inline.get(n) != threaded.get(n))
        check("threaded, the section's dimensions end as with MakeInline (references, value, "
              "error)", not differ, (len(differ), differ[:3]))
        check("... and some of them are valid", any(not v[2] for v in inline.values()))
        check("self-limiting: after the migration every entry of a section dimension has "
              "its centre", not later.get("uncentred"), later.get("uncentred"))
        again = later.get("again", {})
        check("... and the section recomputed again, each made exactly once (passed over, "
              "made by the making's end)",
              len(again) == len(threaded) and set(again.values()) == {1}, again)
        bounded = later.get("bounded", {})
        check("bounded: an entry left with no centre after the first measure since the open "
              "does not bring the exception back -- made exactly once",
              bounded.get("SDim00") == 1 and set(bounded.values()) == {1}, bounded)

        current = os.path.join(OUT, "current297.TStd")
        make(current, older=False)
        for _ in range(3):
            # on a busy computer the question may be answered after the
            # section is made: that open says nothing of the route
            asked, _, _, rp = migrated(current, False, False)
            if rp.atStart is not False:
                break
        check("a current file: the migration asked and accepted, the route taken",
              asked and rp.atStart is True and rp.reached and rp.endedInside,
              (asked, rp.atStart, rp.reached, rp.endedInside))
        check("a current file never takes the exception: each section dimension made exactly "
              "once from the migration recompute on",
              len(rp.counts) == len(threaded) and set(rp.counts.values()) == {1}, rp.counts)
        asked, byWorker, info, rp = migrated(path, True, False)
        check("by a worker: the migration asked and accepted, made by the worker",
              asked and info.get("Applied", 0) >= 1, {k: info.get(k) for k in
                                                     ("Applied", "Failed", "Reason")})
        note("INFO by a worker: the section making at the recompute's start %s, the "
             "Fuse seen recomputed here %s" % (rp.atStart, rp.reached))
        wdiffer = sorted((n, inline.get(n), byWorker.get(n))
                         for n in set(inline) | set(byWorker)
                         if inline.get(n) != byWorker.get(n))
        check("by a worker, the section's dimensions end as with MakeInline", not wdiffer,
              (len(wdiffer), wdiffer[:3]))

        def as_inline(which, file, expected, again=False, **more):
            later = {}

            def once_more(doc, _):
                doc.recompute()
                settle(doc)
                pump(1)
                later.update(ended_of(doc))

            asked, ended, info, _ = migrated(file, True, False,
                                             after=once_more if again else None, **more)
            if again:
                moved = sorted((n, expected.get(n), later.get(n)) for n in expected
                               if expected.get(n) != later.get(n))
                check("%s, recomputed once more: the same still, no reference on another "
                      "element" % which, later and not moved, (len(moved), moved[:3]))
            differ = sorted((n, expected.get(n), ended.get(n))
                            for n in set(expected) | set(ended)
                            if expected.get(n) != ended.get(n))
            check("%s by a worker: asked, made by it, and the section's dimensions end as "
                  "with MakeInline" % which,
                  asked and info.get("Applied", 0) >= 1 and len(expected) >= 10 and not differ,
                  (info.get("Applied"), len(differ), differ[:3]))

        standard = os.path.join(OUT, "standard297.FCStd")
        make(standard, schema=4)
        as_inline("a standard file", standard, inline)
        both = os.path.join(OUT, "both297.FCStd")
        make(both, schema=4, plain=True)
        asked, bothInline, _, _ = migrated(both, False, True)
        onPlain = [v for n, v in bothInline.items() if n.startswith("PDim")]
        check("a standard file, the plain view's dimensions too, MakeInline: the migration "
              "asked and accepted, some of them valid", asked and any(not v[2] for v in onPlain),
              (len(onPlain), sum(v[2] for v in onPlain)))
        asked, ended, _, rp = migrated(both, False, False, held=True)
        differ = sorted((n, bothInline.get(n), ended.get(n)) for n in bothInline
                        if bothInline.get(n) != ended.get(n))
        check("threaded, the first drawings held in the pool: the migration asked and "
              "accepted, nothing drawn as the recompute began",
              asked and rp.waitedAtBox is True and rp.drawnAtStart == 0,
              (asked, rp.waitedAtBox, rp.drawnAtStart))
        check("... both views are drawn of the file before the recompute makes anything",
              rp.drawnFirst is not None and min(rp.drawnFirst) > 0, rp.drawnFirst)
        check("... the dimensions end as with MakeInline", ended and not differ,
              (len(differ), differ[:3]))
        asked, ended, _, rp = migrated(both, False, False, held=True, facesHeld=True)
        differ = sorted((n, bothInline.get(n), ended.get(n)) for n in bothInline
                        if bothInline.get(n) != ended.get(n))
        check("threaded, the faces held in the pool: the plain view drawn as the question is "
              "answered, and waiting for its faces",
              asked and rp.waitedAtBox is True and (rp.drawnAtStart or 0) > 0,
              (asked, rp.waitedAtBox, rp.drawnAtStart))
        check("... every dimension is measured to that drawing before the recompute makes "
              "anything", rp.uncentredFirst == [], rp.uncentredFirst)
        check("... the dimensions end as with MakeInline", ended and not differ,
              (len(differ), differ[:3]))
        # a dimension of a face, which the edges alone do not give
        faces = os.path.join(OUT, "area297.FCStd")
        make(faces, schema=4, plain=True, area=True)
        asked, areaInline, _, _ = migrated(faces, False, True)
        check("with a dimension of a face, MakeInline: the migration asked and accepted, it "
              "is valid", asked and "ADim" in areaInline and not areaInline["ADim"][2],
              areaInline.get("ADim"))
        again = os.path.join(OUT, "again1337.FCStd")

        def saved(doc, _):
            doc.saveAs(again)

        TD.SetBool("StoreProjectedGeometry", False)
        try:
            asked, ended, _, rp = migrated(faces, False, False, after=saved, held=True,
                                           facesHeld=True)
            differ = sorted((n, areaInline.get(n), ended.get(n)) for n in areaInline
                            if areaInline.get(n) != ended.get(n))
            check("threaded, the faces held in the pool: a dimension of a face is measured "
                  "to its face, not to the edges alone: all end as with MakeInline",
                  asked and rp.waitedAtBox is True and (rp.drawnAtStart or 0) > 0
                  and "ADim" in ended and not differ,
                  (asked, rp.waitedAtBox, rp.drawnAtStart, ended.get("ADim"), differ[:3]))
            # once: a file saved after it, its views waiting for their
            # drawing again, and a drawing made here
            got = drawn_before_recompute(lambda: FreeCAD.openDocument(again))
            check("saved, opened and recomputed again: nothing is drawn on this thread before "
                  "the recompute, its views waiting for the threads", got == (0, True, True), got)
            got = drawn_before_recompute(new_drawing)
            check("a new drawing: nothing is drawn on this thread before its recompute",
                  (got[0], got[2]) == (0, True), got)
        finally:
            TD.RemBool("StoreProjectedGeometry")
        as_inline("the source written as the answer came", both, bothInline, again=True,
                  sourceWritten=True)
        for which, revision in (("below zero", -1234567), ("zero", 0),
                                ("the largest", 2147483647)):
            file = os.path.join(OUT, "revision%d.FCStd" % revision)
            count = with_revisions(both, file, revision)
            check("every object's revision %s" % which, count >= len(bothInline), count)
            as_inline("revisions %s" % which, file, bothInline, again=True)
        as_inline("all due by the source, drawn before,", path, inline, sourceTouched=True)
        named = os.path.join(OUT, "named297.FCStd")
        make(named, older=False, schema=4)
        asked, namedInline, _, _ = migrated(named, False, True)
        check("a standard file with names, MakeInline: the migration asked and accepted", asked)
        as_inline("a standard file with names", named, namedInline)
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
