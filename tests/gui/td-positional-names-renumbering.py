"""A reference kept by a positional name is never left measuring, hatching
or drawing from another element: where the view's elements were renumbered,
only a name that follows its element, or the geometry, says which element
is its own (docs/TechDrawErrors.md 5).

The part: a box with a hole and a step cut from it, fused with a box beside
it; a section across the hole (its cut edges are named "SectionPlane;:G<n>",
by position) and a view from the top. A Distance dimension on every edge of
the section. Whether a change renumbered the view is measured -- the edges
before against the edges after, and what the references kept -- and read
with getRenumbering(). Claims, threaded and with MakeInline:
  - the fuse's Refine toggled: renumbered; every dimension found again by
    its geometry, on its edge;
  - the box made taller: not renumbered; every dimension measures its edge,
    changed, and keeps it through a Refine toggle after;
  - both at once: renumbered; each dimension on its edge or in error saying
    why -- none on another edge;
  - the step taken off the box: the dimensions on its edges (one named by a
    bare "Edge<n>;", gone from the model) in error, none on another edge;
  - a hatch on a face of the section and a centre line between two edges of
    the step: through the Refine toggle on their own; the step taken off,
    each on its own or said in the view's tip;
  - a file saved with no projection stored and the Refine toggle and a step
    move pending, opened and recomputed at once -- threaded, the pool the
    makings wait in held from before the open until after the recompute (the
    open's making not finished, the references the only evidence); threaded,
    the open's making finished (measured against its table); inline; and
    with a worker recomputing the model: the end of each the same as in a
    session, none on another edge;
  - the same file with its page not following the model, followed at once;
  - the same, with dimensions only on edges the change moves: nothing to
    measure the numbering by, and what the names then do is told.
"""

import os
import threading
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector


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


def waiting(doc):
    return [o.Name for o in doc.Objects
            if hasattr(o, "waitingForResult") and o.waitingForResult()]


def settle(doc, most=90):
    end = time.time() + most
    pump(0.3)
    while time.time() < end:
        if not waiting(doc):
            pump(1.0)
            if not waiting(doc):
                return True
        pump(0.05)
    return False


def loaded(doc, seconds=60):
    """Until the open is over: openDocument returns with the view-provider
    and visual drains still running, and a command that edits the document
    -- Std_Refresh -- is refused until they end (Command::invoke), which a
    short pump on a loaded box did not outlast"""
    end = time.time() + seconds

    def loading():
        return doc.Restoring or doc.LiveImport or FreeCADGui.isBuildingVisuals()

    while loading() and time.time() < end:
        pump(0.05)
    return not loading()


def workers_off():
    """This build runs no workers (App::WorkerPool::supported()): the only
    case where the worker's way is not claimed"""
    params = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
    return params.GetInt("Workers", -1) == 0


def ends(view):
    """Each projected edge's ends, by its number"""
    out = []
    while True:
        try:
            edge = view.getEdgeByIndex(len(out))
        except Exception:
            break
        if edge is None:
            break
        out.append(tuple(sorted(tuple(round(c, 2) + 0.0 for c in (v.Point.x, v.Point.y))
                                for v in edge.Vertexes)))
    return out


def build(name, refine=True):
    doc = FreeCAD.newDocument(name)
    a = doc.addObject("Part::Box", "A")
    hole = doc.addObject("Part::Cylinder", "Hole")
    hole.Radius = 2
    hole.Height = 30
    hole.Placement.Base = V(5, 5, -10)
    step = doc.addObject("Part::Box", "Step")
    step.Length = 4
    step.Width = 3
    step.Height = 20
    step.Placement.Base = V(3, -1, 8)
    tools = doc.addObject("Part::MultiFuse", "Tools")
    tools.Shapes = [hole, step]
    body = doc.addObject("Part::Cut", "Body")
    body.Base = a
    body.Tool = tools
    b = doc.addObject("Part::Box", "B")
    b.Placement.Base = V(10, 0, 0)
    fuse = doc.addObject("Part::MultiFuse", "Fuse")
    fuse.Shapes = [body, b]
    fuse.Refine = refine
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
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
    return doc




def section_dims(doc, only=None):
    """a Distance dimension on each edge of the section (or of `only`, by
    their ends): {name: ends}"""
    view = doc.Section
    made = {}
    for i, e in enumerate(ends(view)):
        if only is not None and e not in only:
            continue
        d = doc.addObject("TechDraw::DrawViewDimension", "D%d" % i)
        d.Type = "Distance"
        d.References2D = [(view, "Edge%d" % i)]
        doc.Page.addView(d)
        made[d.Name] = e
    doc.recompute()
    settle(doc)
    return made


def judge(doc, made, expect):
    """{right, error, silent}: right -- valid, on the edge `expect` maps its
    edge to; error -- in error; silent -- valid on any other"""
    drawn = ends(doc.Section)
    out = {"right": [], "error": [], "silent": [], "why": {}}
    for name, was in made.items():
        d = doc.getObject(name)
        sub = d.References2D[0][1][0]
        idx = int(sub[4:])
        now = drawn[idx] if idx < len(drawn) else None
        if "Invalid" in d.State:
            out["error"].append(name)
            out["why"][name] = d.getStatusString()
        elif now is not None and now == expect(was):
            out["right"].append(name)
        else:
            out["silent"].append(name)
            out["why"][name] = "%s now on %s %s" % (was, sub, now)
    return out


def counts(j):
    return (len(j["right"]), len(j["error"]), len(j["silent"]))


def shifted(table):
    def f(e):
        return tuple(sorted(tuple((table.get(c[0], c[0]), c[1])) for c in e))
    return f


SAME = shifted({})
TALLER = shifted({-5.0: -6.0, 5.0: 6.0, 3.0: 2.0})
STEP_DOWN = shifted({3.0: 2.0})
# a reference neither its name nor its geometry finds is missing, not guessed (register 449);
# one whose name is another element's now, or on a view with nothing drawn, says so
SAID = ("is missing (neither its name nor its shape is found)",
        "are missing (neither their names nor their shapes are found)", "now points to",
        "the view has no", "is not the element it was made on")
# what a centre line on edges gone says (CenterLine.cpp; not register 449's)
CENTRE_SAID = "is not the element it was made on"


def said_why(j):
    """each error says why, its head quoting its view's Label (the words approved 2026-12-13),
    none of them saying "Not measured" or "Not repointed".
    """
    return all(any(s in j["why"][n] for s in SAID) and ' of "' in j["why"][n].split(": ")[0]
               and "Not measured" not in j["why"][n] and "Not repointed" not in j["why"][n]
               for n in j["error"])


def in_session(tag):
    doc = build("Ses" + tag)
    made = section_dims(doc)
    check("%s: made, every dimension on its edge" % tag,
          counts(judge(doc, made, SAME)) == (14, 0, 0))
    doc.Fuse.Refine = False
    doc.recompute()
    settle(doc)
    r = doc.Section.getRenumbering()
    j = judge(doc, made, SAME)
    check("%s: Refine toggled -- renumbered, measured against the table before" % tag,
          r["Edge"] and r["Measured"] == "table", r)
    check("... and every dimension found again on its edge", counts(j) == (14, 0, 0), j)
    FreeCAD.closeDocument(doc.Name)

    doc = build("Tall" + tag)
    made = section_dims(doc)
    doc.A.Height = 12
    doc.recompute()
    settle(doc)
    r = doc.Section.getRenumbering()
    j = judge(doc, made, TALLER)
    check("%s: the box taller -- not renumbered" % tag, not r["Edge"], r)
    check("... every dimension measures its edge, changed", counts(j) == (14, 0, 0), j)
    doc.Fuse.Refine = False
    doc.recompute()
    settle(doc)
    j = judge(doc, made, TALLER)
    check("... and keeps it through a Refine toggle after",
          doc.Section.getRenumbering()["Edge"] and counts(j) == (14, 0, 0), j)
    FreeCAD.closeDocument(doc.Name)

    doc = build("Both" + tag)
    made = section_dims(doc)
    doc.Fuse.Refine = False
    doc.A.Height = 12
    doc.recompute()
    settle(doc)
    j = judge(doc, made, TALLER)
    note("INFO %s: Refine and taller at once: right/error/silent %s" % (tag, counts(j)))
    check("%s: Refine toggled and the box taller at once -- renumbered; none on another "
          "edge, each in error says why" % tag,
          doc.Section.getRenumbering()["Edge"] and not j["silent"] and said_why(j)
          and len(j["right"]) >= 5, j)
    FreeCAD.closeDocument(doc.Name)

    doc = build("Off" + tag)
    made = section_dims(doc)
    top = [n for n, e in made.items() if e == ((3.0, 5.0), (5.0, 5.0))][0]
    topName = doc.Section.getGeometryName(doc.getObject(top).References2D[0][1][0])
    doc.Step.Placement.Base = V(3, -1, 30)
    doc.recompute()
    settle(doc)
    j = judge(doc, made, lambda e: e if 3.0 not in (e[0][0], e[1][0]) else "gone")
    note("INFO %s: the step taken off: right/error/silent %s; the step's top edge was "
         "named %r" % (tag, counts(j), topName))
    check("%s: the step taken off -- none on another edge" % tag,
          doc.Section.getRenumbering()["Edge"] and not j["silent"] and said_why(j), j)
    check("... the one on the step's top edge, named by a bare number, in error saying it "
          "is missing",
          topName.startswith("Edge") and top in j["error"]
          and SAID[0] in j["why"][top], (topName, j["why"].get(top)))
    FreeCAD.closeDocument(doc.Name)


def hatch_and_line(tag):
    doc = build("Hat" + tag)
    view = doc.Section
    faces = view.getFaceNames()
    hatch = doc.addObject("TechDraw::DrawHatch", "Hatch")
    hatch.Source = (view, ["Face0"])
    drawn = ends(view)
    top = drawn.index(((3.0, 5.0), (5.0, 5.0)))
    floor = drawn.index(((3.0, 3.0), (5.0, 3.0)))
    tag_ = view.makeCenterLine(["Edge%d" % top, "Edge%d" % floor], 0)
    doc.recompute()
    settle(doc)
    made = hatch.SavedGeometry[0]
    note("INFO %s: %d faces; the hatch on Face0, %s" % (tag, len(faces), made))

    def line_ends():
        cl = view.getCenterLine(tag_)
        now = ends(view)
        return sorted(now[int(e[4:])] if int(e[4:]) < len(now) else None for e in cl.Edges)

    doc.Fuse.Refine = False
    doc.recompute()
    settle(doc)
    check("%s: Refine toggled -- the centre line still between the step's two edges" % tag,
          line_ends() == sorted([((3.0, 3.0), (5.0, 3.0)), ((3.0, 5.0), (5.0, 5.0))])
          and "Centre line" not in view.getLateWarnings(), (line_ends(), view.getLateWarnings()))
    check("... the hatch on its face, not in error",
          "Invalid" not in hatch.State and hatch.SavedGeometry[0].split(" @")[0]
          == made.split(" @")[0], (hatch.State, hatch.SavedGeometry))
    doc.Step.Placement.Base = V(3, -1, 30)
    doc.recompute()
    settle(doc)
    warned = view.getLateWarnings()
    note("INFO %s: the step taken off: renumbering %s; the view says %r; the hatch %s %s" % (
        tag, view.getRenumbering(), warned, hatch.State, hatch.SavedGeometry))
    check("%s: the step taken off -- the centre line's edges gone, said in the view's tip"
          % tag, "Centre line" in warned and CENTRE_SAID in warned, warned)
    FreeCAD.closeDocument(doc.Name)


def pending_file(name, follows=True, only=None):
    """saved with no projection stored, the Refine toggle and a step move
    pending; and what the same change gives in a session"""
    pref = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    pref.SetBool("StoreProjectedGeometry", False)
    doc = build(name)
    made = section_dims(doc, only)
    doc.Page.KeepUpdated = follows
    doc.Fuse.Refine = False
    doc.Step.Placement.Base = V(3, -1, 7)
    path = os.path.join(OUT, name + ".FCStd")
    doc.saveAs(path)
    doc.Page.KeepUpdated = True
    doc.recompute()
    settle(doc)
    session = judge(doc, made, STEP_DOWN)
    FreeCAD.closeDocument(doc.Name)
    return path, made, session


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

    def let_go(self):
        self.go.set()
        self.pool.setMaxThreadCount(self.threads)


def open_and_recompute(path, made, how):
    held = Held() if how == "threaded" else None
    try:
        doc, info = opened_and_recomputed(path, how, held)
    finally:
        if held:
            held.let_go()
    settle(doc)
    # the model recomputed: the step's edges moved
    if not any(2.0 in (e[0][0], e[1][0]) for e in ends(doc.Section)):
        note("INFO %s: the model was not recomputed" % how)
    got = judge(doc, made, STEP_DOWN), doc.Section.getRenumbering(), info
    FreeCAD.closeDocument(doc.Name)
    return got


def opened_and_recomputed(path, how, held):
    doc = FreeCAD.openDocument(path)
    info = None
    if how == "worker":
        # the command recomputes the active document
        FreeCAD.setActiveDocument(doc.Name)
        FreeCADGui.setActiveDocument(doc.Name)
        pool = FreeCAD.workerPool(doc)
        before = pool.recomputeInfo()
        if not loaded(doc):
            note("INFO worker: the open still loading after 60 s")
        pump(0.2)
        note("INFO worker: active %s, must execute %s, Fuse touched %s" % (
            FreeCADGui.ActiveDocument.Document.Name if FreeCADGui.ActiveDocument else None,
            doc.mustExecute(), doc.Fuse.State))
        FreeCADGui.runCommand("Std_Refresh")
        pump(0.3)
        end = time.time() + 120
        while pool.recomputing() and time.time() < end:
            pump(0.05)
        info = pool.recomputeInfo()
        info = {k: info.get(k) - before.get(k, 0) if isinstance(info.get(k), int) else info.get(k)
                for k in ("Started", "Applied", "Unfit", "Failed", "Reason")}
    else:
        if how == "drawn":
            loaded(doc)
            settle(doc)
        if held or how == "drawn":
            check("setup: %s: the section is %sdrawn as the recompute is asked for" % (
                how, "" if how == "drawn" else "not "),
                bool(ends(doc.Section)) == (how == "drawn"), len(ends(doc.Section)))
        if not doc.Page.KeepUpdated:
            doc.Page.KeepUpdated = True
        doc.recompute()  # at once: the open's making not waited for
    return doc, info


def run():
    pref = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    try:
        import Part  # noqa: F401
        import TechDraw  # noqa: F401

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        for inline in (False, True):
            pref.SetBool("MakeInline", inline)
            tag = "inline" if inline else "threaded"
            in_session(tag)
            hatch_and_line(tag)

        path, made, session = pending_file("Pending")
        note("INFO in a session, Refine toggled and the step moved: right/error/silent %s"
             % (counts(session),))
        check("in a session: none on another edge, each in error says why",
              not session["silent"] and said_why(session), session)
        for how in ("threaded", "drawn", "inline", "worker"):
            pref.SetBool("MakeInline", how == "inline")
            j, r, info = open_and_recompute(path, made, how)
            note("INFO opened, recomputed at once (%s): %s %s %s" % (how, counts(j), r, info))
            claim = ("opened with the change pending, recomputed at once (%s): renumbered, "
                     "the same end as in a session" % how)
            if how == "worker" and not (info and info["Started"] == 1 and info["Applied"] == 1):
                if workers_off():
                    note("SKIP the worker's way: this build runs no workers")
                else:
                    check(claim, False, ("no worker took the recompute", info))
                continue
            check(claim,
                  r["Edge"] and counts(j) == counts(session) and not j["silent"], (r, j))
            if how == "threaded":
                check("... threaded, the open's making not finished: measured by what the "
                      "references kept", r["Measured"] == "references", r)
            if how == "drawn":
                check("... threaded, the open's making finished: measured against its table",
                      r["Measured"] == "table", r)

        pref.SetBool("MakeInline", False)
        path, made, session = pending_file("NotFollowing", follows=False)
        j, r, info = open_and_recompute(path, made, "threaded")
        check("its page not following the model, followed at once: measured by what the "
              "references kept, the same end as in a session",
              r["Measured"] == "references" and r["Edge"] and counts(j) == counts(session), (r, j))

        moved = {((3.0, 5.0), (5.0, 5.0)), ((3.0, 3.0), (5.0, 3.0)), ((3.0, 3.0), (3.0, 5.0)),
                 ((-5.0, 5.0), (3.0, 5.0))}
        path, made, session = pending_file("OnlyMoved", only=moved)
        j, r, info = open_and_recompute(path, made, "threaded")
        note("INFO only edges the change moves are dimensioned: session %s, opened %s %s"
             % (counts(session), counts(j), r))
        check("only edges the change moves dimensioned, the open's making not finished: no "
              "evidence of a renumbering, and none measured from another edge -- or said so",
              not j["silent"] and said_why(j), (r, j))
    except Exception:
        note("ABORT " + traceback.format_exc().replace(chr(10), " | "))
    finally:
        pref.RemBool("MakeInline")
        pref.RemBool("StoreProjectedGeometry")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
