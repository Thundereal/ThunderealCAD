# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo and redo of a moved section line put back all that belongs to the state: the line, the
section's shapes and drawing, and what its dimension remembers (register 927; the user on stage
27: "Redo 'accept guessed reference' cannot be done ... Techdraw should able to restore the the
section shape, hence no need to lanuch async section").

A box with a hole, a section across the hole, a second section of the same view, a dimension on
an edge of the hole. The file is saved as an older one: the section line outside the part, no
drawing stored, no names saved for the dimension. Opened, with drawings stored from there on,
each step settled before the next (the fourth case, as the user had it on stage 28:
the section on a view of its own, another section on the view the dimensions are on, its
line outside the part too, and the preference "recompute on undo" on; the fifth: a write by a
script after the undo, on another object, so that the redo is taken from the log):
  1. the line moved into the part: no edge has the dimension's saved geometry, its reference is
     missing;
  2. its edit opened and OK pressed: the guess accepted;
  3. in the second case, as the user had it, a dimension deleted and one added;
  4. all undone in one go, settled; in the third case the base view recomputed;
  5. redone one by one.
Claims (decided 2026-12-22):
  - after the undo the section shows the drawing of the state it is back at, not of the one it
    left; where nothing was ever drawn for that state it may be drawn new, but no step is
    written that cuts off the redo;
  - the first redo is complete at once: the line, the section's shapes, its drawing and the
    dimension's mark together; nothing is cut again, then or later;
  - so the reference is missing again. On 0aea2f881d the dimension became valid on the guessed
    edge by the redo alone: nobody had accepted it, and nothing said so;
  - the second redo, "Accept guessed reference", goes. There it was refused: MissingReferences,
    SavedGeometry, SavedGeometryCentres and SavedNames "changed since, by <implicit>".

Seen on 0aea2f881d and read there, not proven by a changed build:
  - Document::_applyRevert() leaves out each derived value of a step that is taken through the
    log (`revert.selective && o->derived`), for its owner to recompute. The dimension's
    MissingReferences is written by a recompute, but none can find it again.
  - DrawViewDimension::whyNotVouched() knows a reference was missing before by that mark alone.
    Without it the edge at the number vouches for itself, and its geometry is saved over.
  - DrawViewPart::onUndoRedoFinished() touches a view with nothing stored to put back; what
    then recomputes writes a step outside any of the user's.
  - The control: from a line inside the part, with its drawing stored, an undo and a redo with
    nothing between put the section back from the store, and nothing is cut. A recompute of
    the base view between them brought the cut back.
"""
import os
import re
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


def rows(doc, since):
    return [(r["seq"], r["kind"], r["name"], r["inverts"]) for r in doc.getTransactionLog(since)
            if r["seq"] > since]


def head(doc):
    log = doc.getTransactionLog()
    return log[-1]["seq"] if log else 0


def press_ok(doc):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(QtWidgets.QDialogButtonBox.Ok) if box.isVisible() else None
        if b is not None and b.isVisible():
            b.click()
            settle(doc)
            return True
    return False


def boxes():
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        note("INFO box: %s | %s" % (w.text().replace("\n", " "), w.informativeText()[:300]))
        w.reject()
    QtCore.QTimer.singleShot(200, boxes)


TAGS = ("the two steps alone", "steps after them, as the user", "a recompute after the undo",
        "another section made late", "a write by a script after the undo")


TDGEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
DOCUMENT = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
# GT_TD_WORKER: the recompute after the undo is the Recompute command's, which a worker
# process makes and puts in here
WORKER = os.environ.get("GT_TD_WORKER", "") == "1"


def remake(doc):
    if not WORKER:
        doc.recompute()
        settle(doc)
        return
    pool = FreeCAD.workerPool(doc)
    before = pool.recomputeInfo()["Applied"]
    FreeCADGui.runCommand("Std_Refresh")
    pump(0.3)
    end = time.time() + 120
    while pool.recomputing() and time.time() < end:
        pump(0.05)
    settle(doc)
    check("precondition: a worker made it", pool.recomputeInfo()["Applied"] == before + 1,
          pool.recomputeInfo())


def scenario(tail):
    tag = TAGS[tail]
    TDGEN.SetBool("StoreProjectedGeometry", False)     # a file with no drawing stored
    DOCUMENT.SetBool("RecomputeOnUndo", tail == 3)
    doc = FreeCAD.newDocument("Redo%d" % tail)
    box = doc.addObject("Part::Box", "Box")
    hole = doc.addObject("Part::Cylinder", "Hole")
    hole.Radius, hole.Height = 2, 30
    hole.Placement.Base = V(5, 5, -10)
    body = doc.addObject("Part::Cut", "Body")
    body.Base, body.Tool = box, hole
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [body]
    view.Direction = V(0, 0, 1)
    own = view
    if tail == 3:
        own = doc.addObject("TechDraw::DrawViewPart", "Own")
        page.addView(own)
        own.Source = [body]
        own.Direction = V(0, 0, 1)
        own.X = 60
    doc.recompute()
    settle(doc)
    for name, normal, x in (("Section", V(1, 0, 0), 200), ("Second", V(0, 1, 0), 100)):
        s = doc.addObject("TechDraw::DrawViewSection", name)
        page.addView(s)
        s.BaseView = own if name == "Section" else view
        s.Source = [body]
        s.SectionNormal = normal
        s.Direction = normal
        s.SectionOrigin = MADE
        s.X = x
        s.Scale = 5.0
    doc.recompute()
    settle(doc)
    section = doc.Section
    edge = "Edge%d" % inner_edge(ends(section))
    dim = doc.addObject("TechDraw::DrawViewDimension", "Inner")
    dim.Type = "Distance"
    dim.References2D = [(section, edge)]
    page.addView(dim)
    # one on the base view that fails, as the user's Dimension124: no extent along X
    bad = doc.addObject("TechDraw::DrawViewDimension", "Bad")
    bad.Type = "DistanceX"
    upright = [i for i, e in enumerate(ends(view)) if len(e) == 2 and e[0][0] == e[1][0]][0]
    bad.References2D = [(view, "Edge%d" % upright)]
    page.addView(bad)
    doc.recompute()
    settle(doc)
    # as the user's file: the line outside the part, the section empty; no names saved, so
    # only its geometry finds the dimension's edge
    section.SectionOrigin = OUTSIDE
    if tail == 3:
        doc.Second.SectionOrigin = V(5, -5, 5)
    doc.recompute()
    settle(doc)
    saved, path = (os.path.join(OUT, "%s%d.FCStd" % (w, tail)) for w in ("saved", "old"))
    doc.BlobCompression = "Deflate"
    doc.saveAs(saved)
    FreeCAD.closeDocument(doc.Name)
    with zipfile.ZipFile(saved) as src, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "Document.xml":
                data = re.sub(r'(<Property name="SavedNames" type="App::PropertyStringList"'
                              r'[^>]*>\s*<StringList count=")\d+("\s*>).*?(</StringList>)',
                              r"\g<1>0\g<2>\g<3>", data.decode("utf-8"),
                              flags=re.S).encode("utf-8")
            dst.writestr(item, data)
    doc = FreeCAD.openDocument(path)
    settle(doc)
    section, dim, page, view = doc.Section, doc.Inner, doc.Page, doc.View
    TDGEN.SetBool("StoreProjectedGeometry", True)      # the default, for all that follows
    note("INFO %s: opened: names %s, %s" % (tag, list(dim.SavedNames), state(dim)))
    doc.UndoMode = 1
    doc.clearUndos()

    start, before = ends(section), state(dim)
    doc.openTransaction("Move section line")
    section.SectionOrigin = ELSEWHERE
    doc.commitTransaction()
    doc.recompute()
    settle(doc)
    moved = ends(section)
    check("%s: the line moved: the dimension's reference is missing" % tag,
          state(dim) == (True, [edge]) and moved != start, state(dim))
    page.ViewObject.doubleClicked()
    settle(doc)
    dim.ViewObject.doubleClicked()
    settle(doc)
    check("%s: its edit, OK: the guess accepted" % tag, press_ok(doc) and state(dim) == (False, []),
          state(dim))
    n = 2
    if tail in (1, 3):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Bad)
        FreeCADGui.runCommand("Std_Delete")
        settle(doc)
        doc.openTransaction("Add dimension")
        more = doc.addObject("TechDraw::DrawViewDimension", "More")
        more.Type = "Distance"
        more.References2D = [(view, "Edge0")]
        page.addView(more)
        doc.commitTransaction()
        doc.recompute()
        settle(doc)
        n = 4
    note("INFO %s: undo list %s" % (tag, list(doc.UndoNames)))
    check("%s: %d steps to undo" % (tag, n), len(doc.UndoNames) == n, doc.UndoNames)
    at = head(doc)
    for _ in range(n):
        FreeCADGui.runCommand("Std_Undo")
    settle(doc)
    note("INFO %s: rows of the undo %s" % (tag, rows(doc, at)))
    check("%s: undone: the section shows the state it is back at, not the one it left" % tag,
          ends(section) == start and ends(section) != moved,
          "edges at the start %d, moved %d, now %d" % (len(start), len(moved), len(ends(section))))
    check("%s: ... the dimension as it was" % tag, state(dim) == before, (before, state(dim)))
    if tail == 2 or WORKER:
        doc.View.touch()
        remake(doc)
    if tail == 4:
        # no step of the user's, and none of what the steps wrote: it stays, and the redo goes
        # through the log over it, which holds no derived values but those remembered
        doc.Template.Label2 = "a script was here"
        settle(doc)
        by_hand = [dict(o)["prop"] for r in rows(doc, at) if r[1] == "implicit"
                   for o in doc.getTransactionOps(r[0]) if not dict(o).get("derived")]
        check("%s: precondition: a write that is nobody's step and not derived" % tag,
              by_hand == ["Label2"], by_hand)
    redos = list(doc.RedoNames)
    at = head(doc)
    FreeCADGui.runCommand("Std_Redo")
    waits = waiting(doc)
    now = (ends(section) == moved, state(dim))
    check("%s: ... with one recompute at most" % tag,
          len([r for r in rows(doc, at) if r[1] == "recompute"]) <= 1, rows(doc, at))
    settle(doc)
    note("INFO %s: rows of the redo %s" % (tag, rows(doc, at)))
    if tail == 4:
        # derived values, the drawing among them, are made again there
        check("%s: the script's write stays" % tag, doc.Template.Label2 == "a script was here")
    else:
        check("%s: the move redone: the section drawn at once, nothing being cut" % tag,
              now[0] and waits == [], (now, waits))
    check("%s: ... and the reference missing at once" % tag, now[1] == (True, [edge]), now[1])
    if tail != 4:
        check("%s: ... nor cut later: no step written outside the user's" % tag,
              not [r for r in rows(doc, at) if r[1] == "implicit"], rows(doc, at))
    check("%s: ... the reference still missing, not taken without asking" % tag,
          state(dim) == (True, [edge]), state(dim))
    done = len(doc.RedoNames)
    FreeCADGui.runCommand("Std_Redo")
    settle(doc)
    check("%s: 'Accept guessed reference' redone" % tag,
          len(doc.RedoNames) == done - 1 and state(dim) == (False, []),
          (redos, list(doc.RedoNames), doc.UndoRefusal, state(dim)))
    for name in list(doc.RedoNames):
        FreeCADGui.runCommand("Std_Redo")
        settle(doc)
        check("%s: '%s' redone" % (tag, name), name not in doc.RedoNames,
              (list(doc.RedoNames), doc.UndoRefusal))
    check("%s: every step is there to undo again" % tag, len(doc.UndoNames) == n,
          list(doc.UndoNames))


def run():
    boxes()
    for tail in (0, 1, 2, 3, 4):
        try:
            scenario(tail)
        except Exception:
            note("ABORT " + traceback.format_exc().replace("\n", " | "))
    DOCUMENT.SetBool("RecomputeOnUndo", False)
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
