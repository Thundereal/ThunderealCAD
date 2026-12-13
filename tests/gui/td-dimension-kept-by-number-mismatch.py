"""A dimension left on an edge by the edge's number alone, where that edge is
not the one it was made on, is in error, not measured (docs/TechDrawErrors.md
4, "Kept by number", 288).

A stepped block (three steps along Y); a page with a view from the top and
a section across Y. The section is made through all three steps, where a
DistanceY "Riser" measures the 4 mm riser of the top step and a DistanceX
"Outer" the 40 mm side; a DistanceX "Top" measures the 40 mm side in the
top view. The plane is moved out of the block (the cut leaves nothing) and
the file saved, then opened -- the section has nothing drawn -- and the
plane put back in at another depth, past the top step, by the Recompute
command: Riser's number is now the 6 mm riser of the step below, and no
edge has the geometry it was made on. Claims, with the recompute here
(threaded makings and MakeInline) and by workers:
  - Riser is in error, its status says why and what to do, it is marked
    missing (MissingReferences, register 449: nothing guessed in a recompute), the page
    draws it in the error style: its last good
    drawing, the riser's number, no reference error flag (304);
  - nothing else held up: Outer follows its edge by its geometry, Top and
    both views are valid and drawn with their numbers, a worker's result
    put in; the report says it once, no box comes (the Recompute command
    shows none);
  - its own next recompute and the view's next drawing leave it in error;
  - saved and opened, still in error, its saved geometry still the 4 mm
    riser's;
  - the plane put back where it was made: Riser on its own edge again by
    its geometry, valid, 4 mm, not marked, drawn with its number;
  - opened again, the edge re-picked: valid, 6 mm, not marked.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
TD = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
V = FreeCAD.Vector
MADE = V(20, 5, 5)  # through all three steps
OUTSIDE = V(20, 35, 5)  # past the block on the kept side: the cut leaves nothing
ELSEWHERE = V(20, 15, 5)  # past the top step
SAID = "is missing"
REMEDY = ("Edit the dimension to check a guessed element or pick the right one, or put the "
          "section plane back.")
# the words the user approved on 2026-12-13: the view's Label quoted, the view and the element
# said once, no "Not measured"
MISSING_SAID = ('DistanceY dimension on %s of "Section": the element it was made on is missing '
                "(neither its name nor its shape is found). " + REMEDY)
# QGraphicsItem types (TechDrawGui): the dimension, its label, the label's
# text, its lines, the reference error flag
DIMENSION = QtWidgets.QGraphicsItem.UserType + 106
LABEL = QtWidgets.QGraphicsItem.UserType + 107
TEXT = QtWidgets.QGraphicsItem.UserType + 130
FLAG = QtWidgets.QGraphicsItem.UserType + 131
LINES = QtWidgets.QGraphicsItem.UserType + 175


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


def busy(doc):
    try:
        if FreeCAD.workerPool(doc).recomputing():
            return True
    except Exception:
        pass
    return doc.Recomputing or any(
        o.waitingForResult() for o in doc.Objects if hasattr(o, "waitingForResult"))


def settle(doc, most=120):
    end = time.time() + most
    quiet = 0
    pump(0.3)
    while time.time() < end and quiet < 3:
        pump(0.5)
        quiet = 0 if busy(doc) else quiet + 1


class Boxes:
    """notes and closes each message box: its title and text"""

    def __init__(self):
        self.seen = []
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.look)
        self.timer.start(50)

    def look(self):
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
                self.seen.append((w.windowTitle(), w.text().replace("\n", " ")))
                w.close()

    def take(self):
        seen, self.seen = self.seen, []
        return seen

    def stop(self):
        self.timer.stop()


def report():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTextEdit):
        if w.metaObject().className() == "Gui::DockWnd::ReportOutput":
            return w.toPlainText()
    return ""


def ends(view):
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


def length(e):
    (x1, y1), (x2, y2) = e[0], e[-1]
    return round(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5, 2)


def find(drawn, long_, vertical):
    for i, e in enumerate(drawn):
        if len(e) == 2 and abs(length(e) - long_) < 0.01 \
                and (e[0][0] == e[1][0]) == vertical and (e[0][1] == e[1][1]) != vertical:
            return i
    return -1


def drawn(doc, name):
    """how the page draws the dimension: (shown, label text width, flag
    shown, lines shown) -- found as the page's selected dimension, whose
    label is what the selection selects"""
    got = None
    for _ in range(3):
        got = look(doc, name)
        if got is not None:
            break
    return got


def look(doc, name):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, name)
    pump(0.5)
    got = None
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() != "TechDrawGui::QGVPage":
            continue
        for it in v.scene().items():
            if it.type() != DIMENSION or not any(
                    c.type() == LABEL and c.isSelected() for c in it.childItems()):
                continue
            width = 0.0
            flag = lines = False
            for child in it.childItems():
                if child.type() == LABEL:
                    for t in child.childItems():
                        if t.type() == TEXT and t.isVisible():
                            width = max(width, t.boundingRect().width())
                elif child.type() == FLAG:
                    flag = child.isVisible()
                elif child.type() == LINES:
                    # an empty path still has its pen's width around it
                    r = child.boundingRect()
                    lines = child.isVisible() and max(r.width(), r.height()) > 12
            got = (it.isVisible(), round(width, 1), flag, lines)
    FreeCADGui.Selection.clearSelection()
    return got


def numbered(got):
    """drawn with a number: shown, a label wide enough for one, no flag"""
    return got is not None and got[0] and got[1] > 15 and not got[2] and got[3]


def in_error_style(got):
    """drawn in the error style: shown, its last good drawing -- a number and
    its lines -- and no reference error flag; the error colour itself is
    td-dimension-error-drawn-red.py's to read (304)"""
    return got is not None and got[0] and got[1] > 15 and not got[2] and got[3]


def value(dim):
    try:
        return round(dim.getRawValue(), 2)
    except Exception as e:
        return "err %s" % e


def state(dim):
    return ("Invalid" in dim.State, list(dim.MissingReferences), dim.getLateWarnings())


def build(path):
    doc = FreeCAD.newDocument("Mismatch")
    import Part

    shape = Part.makeBox(40, 30, 10)
    shape = shape.fuse(Part.makeBox(30, 20, 6, V(0, 0, 10)))
    shape = shape.fuse(Part.makeBox(15, 10, 4, V(0, 0, 16))).removeSplitter()
    body = doc.addObject("Part::Feature", "Body")
    body.Shape = shape
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [body]
    view.Direction = V(0, 0, 1)
    view.X, view.Y = 80, 150
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = view
    section.Source = [body]
    section.SectionNormal = V(0, -1, 0)
    section.Direction = V(0, -1, 0)
    section.XDirection = V(1, 0, 0)
    section.SectionOrigin = MADE
    section.X, section.Y = 200, 150
    doc.recompute()
    settle(doc)
    cut = ends(section)
    top = ends(view)
    picks = {"Riser": (section, find(cut, 4.0, True), "DistanceY"),
             "Outer": (section, find(cut, 40.0, False), "DistanceX"),
             "Top": (view, find(top, 40.0, False), "DistanceX")}
    for name, (on, index, kind) in picks.items():
        dim = doc.addObject("TechDraw::DrawViewDimension", name)
        dim.Type = kind
        dim.References2D = [(on, "Edge%d" % index)]
        page.addView(dim)
    doc.recompute()
    settle(doc)
    made = {name: value(doc.getObject(name)) for name in picks}
    section.SectionOrigin = OUTSIDE
    doc.recompute()
    settle(doc)
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    return {name: "Edge%d" % index for name, (on, index, kind) in picks.items()}, made


def opened(path):
    doc = FreeCAD.openDocument(path)
    settle(doc)
    FreeCADGui.getDocument(doc.Name).getObject("Page").show()
    pump(1.0)
    return doc


def scenario(tag, inline, workers, boxes):
    TD.SetBool("MakeInline", inline)
    WORKERS.SetBool("RecomputeCommand", workers)
    path = os.path.join(OUT, tag + "-outside.FCStd")
    subs, made = build(path)
    note("INFO %s: made on %s, measuring %s" % (tag, subs, made))
    boxes.take()

    doc = opened(path)
    note("INFO %s: opened, Riser on %s, section %s" % (tag, doc.Riser.References2D[0][1],
                                                       doc.Section.State))
    check("%s: opened, the section with nothing drawn, Riser and Outer in error, Top valid"
          % tag,
          not ends(doc.Section) and state(doc.Riser)[0] and state(doc.Outer)[0]
          and not state(doc.Top)[0],
          (state(doc.Riser), state(doc.Outer), state(doc.Top)))

    doc.Section.SectionOrigin = ELSEWHERE
    pool = FreeCAD.workerPool(doc)
    before = pool.recomputeInfo()
    logged = len(report())
    boxes.take()
    FreeCAD.setActiveDocument(doc.Name)
    FreeCADGui.runCommand("Std_Refresh")
    settle(doc)
    pump(2.0)
    said = report()[logged:]
    shown = boxes.take()
    cut = ends(doc.Section)
    at = int(subs["Riser"][4:])
    note("INFO %s: the plane elsewhere, %s is now %s; Riser %s, %s; status '%s'"
         % (tag, subs["Riser"], cut[at] if at < len(cut) else None, state(doc.Riser),
            value(doc.Riser), doc.Riser.getStatusString()))
    check("%s: the plane elsewhere, Riser's number on another edge, none with its geometry"
          % tag,
          at < len(cut) and length(cut[at]) != 4.0 and find(cut, 4.0, True) < 0,
          cut)
    check("... Riser in error, marked, nothing left as a warning",
          state(doc.Riser) == (True, [subs["Riser"]], ""), state(doc.Riser))
    status = doc.Riser.getStatusString()
    check("... its status says why and what to do", SAID in status and REMEDY in status,
          status)
    check("... in the words approved", status == MISSING_SAID % subs["Riser"],
          (status, MISSING_SAID % subs["Riser"]))
    got = drawn(doc, "Riser")
    check("... the page draws it in the error style, its last good drawing", in_error_style(got),
          got)
    others = {n: (state(doc.getObject(n))[0], value(doc.getObject(n)), drawn(doc, n))
              for n in ("Outer", "Top")}
    check("... Outer and Top valid, measured as made, drawn with their numbers",
          all(not o[0] and o[1] == made[n] and numbered(o[2]) for n, o in others.items()),
          others)
    check("... the views valid",
          "Invalid" not in doc.Section.State and "Invalid" not in doc.View.State,
          (doc.Section.State, doc.View.State))
    after = pool.recomputeInfo()
    if workers:
        check("... by workers: the result put in", after["Applied"] == before["Applied"] + 1,
              (before, after))
    lines = [ln for ln in said.splitlines() if "Riser" in ln and SAID in ln]
    note("INFO %s: boxes %s" % (tag, shown))
    note("INFO %s: report lines on Riser %s" % (tag, lines))
    check("... said once in the report", len(lines) == 1, lines)
    # the Recompute command's errors are in the report and the tree: its
    # box is the migration prompt's recompute's (td-late-failure-one-error-box)
    check("... no box", not shown, shown)

    doc.Riser.touch()
    doc.recompute()
    settle(doc)
    check("%s: its own next recompute: still in error, marked" % tag,
          state(doc.Riser)[:2] == (True, [subs["Riser"]]), state(doc.Riser))
    doc.Section.touch()
    doc.recompute()
    settle(doc)
    check("%s: the view's next drawing: still in error, marked, its saved geometry the "
          "riser's" % tag,
          state(doc.Riser)[:2] == (True, [subs["Riser"]])
          and round(doc.Riser.SavedGeometry[0].Length, 2) == 4.0,
          (state(doc.Riser), [round(g.Length, 2) for g in doc.Riser.SavedGeometry]))
    kept = os.path.join(OUT, tag + "-kept.FCStd")
    doc.saveAs(kept)
    FreeCAD.closeDocument(doc.Name)
    boxes.take()

    doc = opened(kept)
    check("%s: saved and opened: still in error, marked, its saved geometry the riser's"
          % tag,
          state(doc.Riser)[:2] == (True, [subs["Riser"]])
          and round(doc.Riser.SavedGeometry[0].Length, 2) == 4.0
          and SAID in doc.Riser.getStatusString(),
          (state(doc.Riser), [round(g.Length, 2) for g in doc.Riser.SavedGeometry],
           doc.Riser.getStatusString()))
    doc.Section.SectionOrigin = MADE
    doc.recompute()
    settle(doc)
    check("%s: the plane put back: Riser valid on its own edge, 4 mm, not marked, drawn with "
          "its number" % tag,
          state(doc.Riser) == (False, [], "") and value(doc.Riser) == made["Riser"]
          and numbered(drawn(doc, "Riser")),
          (state(doc.Riser), value(doc.Riser), drawn(doc, "Riser")))
    FreeCAD.closeDocument(doc.Name)
    boxes.take()

    doc = opened(kept)
    doc.Riser.References2D = [(doc.Section, subs["Riser"])]
    doc.recompute()
    settle(doc)
    check("%s: opened again, the edge re-picked: valid, 6 mm, not marked, drawn with its "
          "number" % tag,
          state(doc.Riser) == (False, [], "") and value(doc.Riser) == 6.0
          and numbered(drawn(doc, "Riser")),
          (state(doc.Riser), value(doc.Riser), drawn(doc, "Riser")))
    FreeCAD.closeDocument(doc.Name)
    boxes.take()


def run():
    boxes = Boxes()
    try:
        import TechDraw  # noqa: F401

        DOC.SetInt("AutoSaveTimeout", 0)
        TD.SetBool("StoreProjectedGeometry", False)
        for tag, inline, workers in (("here", False, False), ("inline", True, False),
                                     ("workers", False, True)):
            scenario(tag, inline, workers, boxes)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        boxes.stop()
        TD.RemBool("MakeInline")
        TD.RemBool("StoreProjectedGeometry")
        WORKERS.RemBool("RecomputeCommand")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
