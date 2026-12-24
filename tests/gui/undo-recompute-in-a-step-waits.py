# SPDX-License-Identifier: LGPL-2.1-or-later
"""A recompute inside a step of the user's is undone to waiting, and the redo goes (register
1027; 980's rule said it of a recompute in a row of its own only).

A file opened with its recompute put off (the question at the open answered No): all of it
waits. A body whose sketch follows an expression on another object, changed before the save:
the recompute that is put off writes the sketch's constraints, a write that is recorded and is
no result. A page with a view, a section, a dimension and a projection group.

The program recomputes inside a step of the user's in most commands (set, recompute, commit),
and the tree's "Recompute object" is a step of nothing else. On e675946d9d the undo of such a
step put the part back as waiting, the undo's own recompute made it again in a row of its own,
with the sketch's constraints in it, and every redo from there was refused: "Profile.Constraints
was changed since, by a change that is no step of its own (a script's or a recompute's)".

Claims, each case two rounds of undo and redo:
  - the undone step leaves the part waiting, its values those of before; the undo's recompute
    writes no row;
  - every redo goes, and puts the recompute's values back;
  - what still waited before the undo waits after the redos;
  - the step "Recompute object" undone alone: the section is marked, changed and not made, as
    it was before that command; the next recompute makes it;
  - a step that sets and recomputes: undone, the section shows the state it is back at.
"""
import os
import shutil
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
import Sketcher
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
DOCUMENT = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
PART = ["Body", "Hole", "Pad", "Pocket", "Profile"]
# Register 1027 a, open: a dimension and a projection group are made as their view's drawing
# ends, outside the document's recompute, and their mark is cleared there with no record of
# it, so an undo cannot put it back. Told, not claimed, until that is closed.
LATE = ["Dim", "Group"]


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


def boxes():
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        note("INFO box: %s | %s" % (w.text().replace("\n", " "), w.informativeText()[:300]))
        w.reject()
    QtCore.QTimer.singleShot(200, boxes)


def head(doc):
    log = doc.getTransactionLog()
    return log[-1]["seq"] if log else 0


def rows(doc, since):
    """(seq, kind, name, operations, the writes that are no result) of each row after `since`"""
    who = {o.ID: o.Name for o in doc.Objects}
    out = []
    for r in doc.getTransactionLog(since):
        if r["seq"] <= since:
            continue
        ops = [dict(o) for o in doc.getTransactionOps(r["seq"])]
        plain = sorted("%s.%s" % (who.get(o["cid"], o["cid"]), o["prop"]) for o in ops
                       if not o["derived"] and not o["followed"]
                       and not o["prop"].startswith("_"))
        out.append((r["seq"], r["kind"], r["name"], len(ops), plain))
    return out


def not_the_undo(some):
    """The rows that are no inverse of a step and write something: a recompute's of its own"""
    return [r for r in some if r[1] != "undo" and r[3]]


def marked(doc):
    return sorted(o.Name for o in doc.Objects if "Touched" in o.State)


def ends(view):
    out = []
    for i in range(len(view.getEdgeNames())):
        e = view.getEdgeByIndex(i)
        out.append(tuple(sorted(tuple(round(c, 2) + 0.0 for c in (v.Point.x, v.Point.y))
                                for v in e.Vertexes)))
    return sorted(out)


def width(doc):
    return round(doc.Profile.getDatum("width").Value, 6)


def build(path):
    doc = FreeCAD.newDocument("Made")
    other = doc.addObject("Part::Box", "Other")
    other.Length = other.Width = other.Height = 4
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Profile")
    sk.AttachmentSupport = (body.Origin.OriginFeatures[3], [""])
    sk.MapMode = "FlatFace"
    pts = [V(0, 0, 0), V(20, 0, 0), V(20, 20, 0), V(0, 20, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    C = Sketcher.Constraint
    for i in range(4):
        sk.addConstraint(C("Coincident", i, 2, (i + 1) % 4, 1))
    sk.addConstraint(C("Horizontal", 0))
    sk.addConstraint(C("Horizontal", 2))
    sk.addConstraint(C("Vertical", 1))
    sk.addConstraint(C("Vertical", 3))
    sk.addConstraint(C("Coincident", 0, 1, -1, 1))
    width = sk.addConstraint(C("DistanceX", 0, 1, 0, 2, 20.0))
    sk.addConstraint(C("DistanceY", 1, 1, 1, 2, 20.0))
    sk.renameConstraint(width, "width")
    sk.setExpression("Constraints.width", "Other.Length * 5")
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sk
    pad.Length = 10
    sk2 = body.newObject("Sketcher::SketchObject", "Hole")
    sk2.AttachmentSupport = (body.Origin.OriginFeatures[3], [""])
    sk2.MapMode = "FlatFace"
    sk2.addGeometry(Part.Circle(V(10, 10, 0), V(0, 0, 1), 3))
    doc.recompute()
    far = [i for i, e in enumerate(pad.Shape.Edges)
           if all(abs(v.Point.x - 20) < 1e-6 and abs(v.Point.z - 10) < 1e-6 for v in e.Vertexes)]
    sk2.addExternal("Pad", "Edge%d" % (far[0] + 1))
    seen = sk2.addConstraint(C("DistanceX", 0, 3, -3, 1, 10.0))
    sk2.setDriving(seen, False)
    pocket = body.newObject("PartDesign::Pocket", "Pocket")
    pocket.Profile = sk2
    pocket.Type = "ThroughAll"
    pocket.Reversed = True
    doc.recompute()
    extra = doc.addObject("Part::Cut", "Extra")       # reads the body; no view reads it
    extra.Base, extra.Tool = body, other
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [body]
    view.Direction = V(0, 0, 1)
    doc.recompute()
    settle(doc)
    s = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(s)
    s.BaseView = view
    s.Source = [body]
    s.SectionNormal = V(1, 0, 0)
    s.Direction = V(1, 0, 0)
    s.SectionOrigin = V(10, 10, 5)
    s.X = 200
    doc.recompute()
    settle(doc)
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "Distance"
    dim.References2D = [(view, "Edge0")]
    page.addView(dim)
    doc.recompute()
    settle(doc)
    group = doc.addObject("TechDraw::DrawProjGroup", "Group")
    page.addView(group)
    group.Source = [body]
    group.addProjection("Front")
    group.Anchor.Direction, group.Anchor.XDirection = V(0, -1, 0), V(1, 0, 0)
    group.ScaleType, group.Scale = "Custom", 1.0
    group.X, group.Y = 150, 180
    doc.recompute()
    group.addProjection("Top")
    group.addProjection("Right")
    doc.recompute()
    settle(doc)
    # saved with a change not recomputed: what waits after the open is truly out of date
    pad.Length = 40
    other.Length = 9          # the profile's width follows it, by an expression: 20 -> 45
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)


def tree_recompute(doc, obj):
    """The tree's own "Recompute object" on `obj` (TreeWidget::onRecomputeObject)"""
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(obj)
    pump(0.5)
    kind = getattr(QtGui, "QAction", None) or QtWidgets.QAction
    for action in FreeCADGui.getMainWindow().findChildren(kind):
        if action.text() == "Recompute object" and action.parent().isVisible():
            action.trigger()
            break
    settle(doc)
    FreeCADGui.Selection.clearSelection()


def move(doc, x):
    doc.openTransaction("Move section line")
    doc.Section.SectionOrigin = V(x, 10, 5)
    doc.commitTransaction()
    settle(doc)


def by_tree(doc):
    move(doc, 9.0)
    tree_recompute(doc, doc.Section)


def by_command(doc):
    # as a command does: set, recompute, commit
    doc.openTransaction("Move section line")
    doc.Section.SectionOrigin = V(9.0, 10, 5)
    doc.recompute()
    doc.commitTransaction()
    settle(doc)


def one_feature(doc):
    # as a task panel's preview does: one feature alone, what it reads left as it is
    doc.openTransaction("Recompute sketch")
    doc.Profile.recompute()
    doc.commitTransaction()
    settle(doc)


CASES = (("recompute object, from the tree", by_tree, ["Recompute object", "Move section line"]),
         ("set, recompute, commit", by_command, ["Move section line"]),
         ("one feature alone", one_feature, ["Recompute sketch"]))


def opened(tag, made):
    path = os.path.join(OUT, "%s.FCStd" % "".join(c for c in tag if c.isalpha()))
    shutil.copyfile(made, path)
    doc = FreeCAD.openDocument(path)
    settle(doc)
    doc.Page.ViewObject.doubleClicked()
    settle(doc)
    # the question answered No: all of it waits
    for o in doc.Objects:
        o.touch()
    doc.UndoMode = 1
    doc.clearUndos()
    return doc


def scenario(tag, steps, names, made):
    doc = opened(tag, made)
    start = ends(doc.Section)
    check("%s: precondition: all of it waits, the sketch as saved" % tag,
          len(marked(doc)) == len(doc.Objects) and width(doc) == 20.0, (marked(doc), width(doc)))
    at = head(doc)
    steps(doc)
    took = rows(doc, at)
    note("INFO %s: rows of the steps %s" % (tag, took))
    before, made_to = marked(doc), width(doc)
    check("%s: precondition: the steps %s" % (tag, names), list(doc.UndoNames) == names,
          list(doc.UndoNames))
    check("%s: precondition: a step of the user's holds the recompute's write that is no result"
          % tag, any(r[1] == "user" and "Profile.Constraints" in r[4] for r in took)
          and made_to == 45.0, made_to)
    for rnd in (1, 2):
        say = "%s, round %d" % (tag, rnd)
        at = head(doc)
        for _ in names:
            FreeCADGui.runCommand("Std_Undo")
        settle(doc)
        undone = rows(doc, at)
        note("INFO %s: rows of the undo %s" % (say, undone))
        check("%s: all undone" % say, len(doc.UndoNames) == 0,
              (list(doc.UndoNames), doc.UndoRefusal))
        check("%s: the part waits again, the sketch as before" % say,
              all(n in marked(doc) for n in PART) and width(doc) == 20.0,
              ([n for n in PART if n not in marked(doc)], width(doc)))
        check("%s: the undo's recompute wrote no row" % say, not not_the_undo(undone),
              not_the_undo(undone))
        check("%s: the section shows the state it is back at" % say, ends(doc.Section) == start,
              (len(start), len(ends(doc.Section))))
        not_marked = [o.Name for o in doc.Objects if "Touched" not in o.State]
        note("INFO %s: 1027 a, not marked: %s" % (say, [n for n in not_marked if n in LATE]))
        not_marked = [n for n in not_marked if n not in LATE]
        check("%s: ... and all that waited before the steps" % say, not not_marked, not_marked)
        for name in list(doc.RedoNames):
            left = len(doc.RedoNames)
            FreeCADGui.runCommand("Std_Redo")
            settle(doc)
            check("%s: '%s' redone" % (say, name), len(doc.RedoNames) == left - 1,
                  (list(doc.RedoNames), doc.UndoRefusal))
        check("%s: every step is there to undo again, the recompute's values back" % say,
              list(doc.UndoNames) == names and width(doc) == made_to,
              (list(doc.UndoNames), width(doc)))
        check("%s: what waited before the undo waits, and no more" % say, marked(doc) == before,
              (before, marked(doc)))
    FreeCAD.closeDocument(doc.Name)


def alone(made):
    tag = "recompute object undone alone"
    doc = opened(tag, made)
    start = ends(doc.Section)
    by_tree(doc)
    drawn = ends(doc.Section)
    check("%s: precondition: the command made the section anew" % tag,
          list(doc.UndoNames)[:1] == ["Recompute object"] and "Touched" not in doc.Section.State
          and width(doc) == 45.0, (list(doc.UndoNames), doc.Section.State, width(doc)))
    at = head(doc)
    FreeCADGui.runCommand("Std_Undo")
    settle(doc)
    undone = rows(doc, at)
    note("INFO %s: rows of the undo %s" % (tag, undone))
    check("%s: the part waits again, the sketch as before" % tag,
          all(n in marked(doc) for n in PART) and width(doc) == 20.0,
          ([n for n in PART if n not in marked(doc)], width(doc)))
    check("%s: the undo's recompute wrote no row" % tag, not not_the_undo(undone),
          not_the_undo(undone))
    check("%s: the section is marked: its line moved, the drawing of before" % tag,
          "Touched" in doc.Section.State and doc.Section.SectionOrigin.x == 9.0
          and ends(doc.Section) == start,
          (doc.Section.State, doc.Section.SectionOrigin, len(start), len(ends(doc.Section))))
    doc.recompute()
    settle(doc)
    check("%s: the next recompute makes it" % tag,
          "Touched" not in doc.Section.State and ends(doc.Section) == drawn and width(doc) == 45.0,
          (doc.Section.State, len(drawn), len(ends(doc.Section)), width(doc)))
    FreeCAD.closeDocument(doc.Name)


def run():
    boxes()
    DOCUMENT.SetBool("RecomputeOnUndo", True)       # as the user has it
    try:
        made = os.path.join(OUT, "made.FCStd")
        build(made)
        for tag, steps, names in CASES:
            try:
                scenario(tag, steps, names, made)
            except Exception:
                note("ABORT %s " % tag + traceback.format_exc().replace("\n", " | "))
        alone(made)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    DOCUMENT.SetBool("RecomputeOnUndo", False)
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
