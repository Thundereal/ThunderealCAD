# SPDX-License-Identifier: LGPL-2.1-or-later
"""A dimension whose edge a moved section line takes away is marked missing, whoever makes the
section: this program, a worker process, or the program that has just opened the file (971).

A recompute never guesses (the user, 2026-12-13): a dimension whose edge neither its name nor its
geometry finds is in error and marked, and only its edit offers a guess. Made by a worker, the
section moved into the part left the dimension valid on the edge at its number: the worker, which
had opened a copy, did not know that nothing had been drawn before.

A box with a hole, a section across the hole, a dimension on an edge of the hole. Saved with the
section line outside the part, the section empty, as an older file: no drawing stored, no names
saved for the dimension. Opened, the line is moved into the part, to another place than the
dimension was made at, and recomputed
  - here, the file's own recompute done before;
  - by the Recompute command, which a worker makes and puts in here;
  - here, with no recompute since the file was opened;
and the first two again with the drawings stored. Claims, the same for each: the section is drawn,
the dimension is in error, and its mark names the edge; its saved geometry is the one it was made
with.

And a file whose section was drawn, its drawing not stored: opened and recomputed as it is, the
dimension is valid, no edge being another; the line moved after that, the two drawings compared
and the edges' numbers the same in both, it stays on its edge, valid; the line moved first of all,
with nothing to compare, it is missing as above.

And the part changed first of all, the view's own values as they were (971, the second road): the
hole made wider and recomputed by the same script, the first drawing is of another part than the
file's, with nothing to compare: missing. The part only made again, the same shape of new faces
and edges: the drawing is the file's, and the dimension valid. Not by the Recompute command: it
is not offered before the page has drawn the file's own drawing, and from there on the two
drawings are compared.

The same where the part is made feature by feature, as a task panel makes it, with no recompute
of the document before the drawing's; and where the part is in another file, open beside this
one, changed and recomputed there first.

First of all is before the open's own drawing is made: the pool the drawings wait in is held from
before the open until the recompute has been asked for. Left to itself the drawing can be faster.
"""
import os
import re
import threading
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
MADE, ELSEWHERE, OUTSIDE = V(5, 5, 5), V(4, 5, 5), V(-5, 5, 5)
TDGEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def waiting(doc):
    return [o.Name for o in doc.Objects if hasattr(o, "waitingForResult") and o.waitingForResult()]


def settle(doc, most=60):
    end = time.time() + most
    pump(0.3)
    while time.time() < end:
        if not waiting(doc):
            pump(1.0)
            if not waiting(doc):
                return
        pump(0.05)


def ends(view):
    out = []
    for i in range(len(view.getEdgeNames())):
        e = view.getEdgeByIndex(i)
        out.append(tuple(sorted(tuple(round(c, 2) + 0.0 for c in (v.Point.x, v.Point.y))
                                for v in e.Vertexes)))
    return out


def inner_edge(drawn):
    def length(e):
        return ((e[-1][0] - e[0][0]) ** 2 + (e[-1][1] - e[0][1]) ** 2) ** 0.5
    long_ = [i for i, e in enumerate(drawn) if len(e) == 2 and abs(length(e) - 10.0) < 0.01]
    axis = 0
    across = [i for i in long_ if drawn[i][0][0] == drawn[i][1][0]]
    if not across:
        axis, across = 1, [i for i in long_ if drawn[i][0][1] == drawn[i][1][1]]
    at = lambda i: drawn[i][0][axis]
    lo, hi = min(map(at, across)), max(map(at, across))
    return [i for i in across if at(i) not in (lo, hi)][0]


def state(dim):
    return ("Invalid" in dim.State, list(dim.MissingReferences))


def by_worker(doc):
    pool = FreeCAD.workerPool(doc)
    before = pool.recomputeInfo()["Applied"]
    FreeCADGui.runCommand("Std_Refresh")
    pump(0.3)
    end = time.time() + 120
    while pool.recomputing() and time.time() < end:
        pump(0.05)
    settle(doc)
    if pool.recomputeInfo()["Applied"] != before + 1:
        note("INFO worker: %s" % (pool.recomputeInfo(),))
    return pool.recomputeInfo()["Applied"] == before + 1


def make(path, outside, ext=None):
    """The file, and the edge the dimension is on; with ext, the part in a file of its own"""
    TDGEN.SetBool("StoreProjectedGeometry", False)
    doc = FreeCAD.newDocument("Moved")
    src = FreeCAD.newDocument("Ext") if ext else doc
    box = src.addObject("Part::Box", "Box")
    hole = src.addObject("Part::Cylinder", "Hole")
    hole.Radius, hole.Height = 2, 30
    hole.Placement.Base = V(5, 5, -10)
    body = src.addObject("Part::Cut", "Body")
    body.Base, body.Tool = box, hole
    if ext:
        src.recompute()
        src.saveAs(ext)
        doc.saveAs(path + ".new.FCStd")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    if ext:
        view.XSource = [body]
    else:
        view.Source = [body]
    view.Direction = V(0, 0, 1)
    doc.recompute()
    settle(doc)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = view
    if ext:
        section.XSource = [body]
    else:
        section.Source = [body]
    section.SectionNormal = section.Direction = V(1, 0, 0)
    section.SectionOrigin = MADE
    section.Scale = 5.0
    doc.recompute()
    settle(doc)
    edge = "Edge%d" % inner_edge(ends(section))
    dim = doc.addObject("TechDraw::DrawViewDimension", "Inner")
    dim.Type = "Distance"
    dim.References2D = [(section, edge)]
    page.addView(dim)
    doc.recompute()
    settle(doc)
    if outside:
        section.SectionOrigin = OUTSIDE
        doc.recompute()
        settle(doc)
    doc.BlobCompression = "Deflate"
    saved = path + ".new.FCStd"
    doc.saveAs(saved)
    FreeCAD.closeDocument(doc.Name)
    if ext:
        src.save()
        FreeCAD.closeDocument(src.Name)
    with zipfile.ZipFile(saved) as src, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "Document.xml":
                data = re.sub(r'(<Property name="SavedNames" type="App::PropertyStringList"'
                              r'[^>]*>\s*<StringList count=")\d+("\s*>).*?(</StringList>)',
                              r"\g<1>0\g<2>\g<3>", data.decode("utf-8"),
                              flags=re.S).encode("utf-8")
            dst.writestr(item, data)
    return edge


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


def held(does):
    """Does it with the pool held, which it is given to let go"""
    hold = Held()
    try:
        does(hold)
    finally:
        hold.let_go()


def case(tag, path, edge, stored, worker, first, compared=False):
    if first:
        case_with(None, tag, path, edge, stored, worker, compared)
    else:
        held(lambda hold: case_with(hold, tag, path, edge, stored, worker, compared))


def case_with(hold, tag, path, edge, stored, worker, compared):
    TDGEN.SetBool("StoreProjectedGeometry", stored)
    doc = FreeCAD.openDocument(path)
    if not hold:
        settle(doc)
        doc.recompute()
        settle(doc)
    section, dim = doc.Section, doc.Inner
    note("INFO %s: opened, the section draws %d, %s" % (tag, len(ends(section)), state(dim)))
    was = [g.Length for g in getattr(dim, "SavedGeometry", [])]
    doc.openTransaction("Move section line")
    section.SectionOrigin = ELSEWHERE
    doc.commitTransaction()
    if worker:
        check("%s: precondition: a worker made it" % tag, by_worker(doc))
    else:
        doc.recompute()
        if hold:
            hold.let_go()
        settle(doc)
    check("%s: the section is drawn" % tag, len(ends(section)) > 0 and "Invalid" not in section.State,
          (len(ends(section)), section.State))
    if compared:
        check("%s: the numbers stayed: valid on its edge" % tag, state(dim) == (False, []),
              (state(dim), dim.getStatusString()))
        FreeCAD.closeDocument(doc.Name)
        return
    check("%s: the dimension is in error, its edge marked missing" % tag,
          state(dim) == (True, [edge]), (state(dim), dim.getStatusString()))
    check("%s: what is saved of its edge is what it was made with" % tag,
          [g.Length for g in getattr(dim, "SavedGeometry", [])] == was,
          (was, [g.Length for g in getattr(dim, "SavedGeometry", [])]))
    FreeCAD.closeDocument(doc.Name)


def part_first(tag, path, edge, how, ext=None):
    held(lambda hold: part_first_with(hold, tag, path, edge, how, ext))


def part_first_with(hold, tag, path, edge, how, ext):
    TDGEN.SetBool("StoreProjectedGeometry", False)
    src = FreeCAD.openDocument(ext) if ext else None
    doc = FreeCAD.openDocument(path)
    src = src or doc
    section, dim = doc.Section, doc.Inner
    check("%s: precondition: nothing drawn before the change" % tag, len(ends(section)) == 0)
    if not ext:
        doc.openTransaction("Change the part")
    if how == "same":
        for o in (src.Box, src.Hole, src.Body):
            o.touch()
    else:
        src.Hole.Radius = 3
    if how == "feature":
        # as a task panel does: each feature made alone, no recompute of the document
        src.Hole.recompute()
        src.Body.recompute()
        check("%s: precondition: the part is made, the view is not" % tag,
              abs(src.Body.Shape.Volume - (1000 - 3.141592653589793 * 90)) < 0.01
              and len(ends(section)) == 0, (src.Body.Shape.Volume, len(ends(section))))
    if not ext:
        doc.commitTransaction()
    else:
        src.recompute()
    check("%s: precondition: nor as the recompute is asked for" % tag, len(ends(section)) == 0)
    doc.recompute()
    hold.let_go()
    settle(doc)
    check("%s: the section is drawn" % tag, len(ends(section)) > 0 and "Invalid" not in section.State,
          (len(ends(section)), section.State))
    if how != "same":
        check("%s: the dimension is in error, its edge marked missing" % tag,
              state(dim) == (True, [edge]), (state(dim), dim.getStatusString()))
    else:
        check("%s: the same part: valid on its edge" % tag, state(dim) == (False, []),
              (state(dim), dim.getStatusString()))
    FreeCAD.closeDocument(doc.Name)
    if ext:
        FreeCAD.closeDocument(src.Name)


def as_it_is(tag, path):
    TDGEN.SetBool("StoreProjectedGeometry", False)
    doc = FreeCAD.openDocument(path)
    settle(doc)
    for o in (doc.View, doc.Section, doc.Inner):
        o.touch()
    doc.recompute()
    settle(doc)
    check("%s: drawn, and the dimension valid" % tag,
          len(ends(doc.Section)) > 0 and state(doc.Inner) == (False, []),
          (len(ends(doc.Section)), state(doc.Inner), doc.Inner.getStatusString()))
    FreeCAD.closeDocument(doc.Name)


def run():
    try:
        path = os.path.join(OUT, "old.FCStd")
        edge = make(path, True)
        case("here", path, edge, False, False, True)
        case("by a worker", path, edge, False, True, True)
        case("here, first of all", path, edge, False, False, False)
        case("stored, here", path, edge, True, False, True)
        case("stored, by a worker", path, edge, True, True, True)
        path = os.path.join(OUT, "drawn.FCStd")
        edge = make(path, False)
        as_it_is("drawn, opened", path)
        case("drawn, moved after a recompute", path, edge, False, False, True, True)
        case("drawn, the line moved first of all", path, edge, False, False, False)
        part_first("drawn, the part changed first of all", path, edge, "wider")
        part_first("drawn, the part made again as it is", path, edge, "same")
        part_first("drawn, the part changed and made feature by feature", path, edge, "feature")
        path, ext = os.path.join(OUT, "of-another.FCStd"), os.path.join(OUT, "part.FCStd")
        edge = make(path, False, ext)
        part_first("the part in another file, changed there first", path, edge, "wider", ext)
        part_first("the part in another file, made again as it is", path, edge, "same", ext)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        TDGEN.SetBool("StoreProjectedGeometry", True)
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
