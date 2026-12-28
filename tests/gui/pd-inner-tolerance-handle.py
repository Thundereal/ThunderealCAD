"""A handle in the view for the Inner tolerance of a sketch based feature's holes

The user: "check if it's easy to add 'inner tolerance' handle to holes for sketch based
feature". It is the Fitting group's Inner tolerance (InnerFit), beside that of the outer
outline (pd-tolerance-handle.py).

A Pad of 100 x 60 with a hole of 30 x 20 and a small round one, in edit:
  - the handle stands at the middle of a long side of the larger hole; the small one has
    none; the outer outline keeps its own;
  - pulled 4 mm out of the hole it sets 4, both holes are larger, it stands on the hole's
    side, the panel's field has the value, the Tolerance is untouched;
  - pulled into the hole the value is negative and the holes are smaller; one that leaves
    no hole goes back to one that works;
  - Tab goes to it, and its menu has the panel's "Inner join type", one undo step a choice,
    and not the outer outline's; the Tolerance's menu does not have the inner one;
  - a pull is one undo step;
  - with a start offset it is where the pad starts;
close to the outer side, each of the two handles can be taken; the largest hole keeps the
handle while another becomes larger; a value the holes can not take ends as in the panel;
a Pocket, a Revolution and a Groove have it; a profile without a hole has none, and no
value of it in the view.

  scripts/gui-test.sh tests/gui/pd-inner-tolerance-handle.py /tmp/pd-inner-tolerance-handle
"""
import math
import os
import runpy

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets
from PySide.QtCore import Qt

V = FreeCAD.Vector
joins = runpy.run_path(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "pd-tolerance-join-type.py"),
    {"HELPERS_ONLY": True})
shared = joins["shared"]
check, pump, mw, view, middle_of, pull, rectangle, edit, leave, tolerance_box, near = (
    shared[name] for name in (
        "check", "pump", "mw", "view", "middle_of", "pull", "rectangle", "edit", "leave",
        "tolerance_box", "near"))
answer_menu, right_click, key, tab_to, join_box, JOINS = (
    joins[name] for name in (
        "answer_menu", "right_click", "key", "tab_to_tolerance", "join_box", "JOINS"))

TITLE = "Inner tolerance"
MENU = "Inner join type"


def sides(x, y, w, h, z=0):
    """The middles of a rectangle's long sides, and the ways out of it"""
    return [(V(x + w / 2, y, z), V(0, -1, 0)), (V(x + w / 2, y + h, z), V(0, 1, 0))]


def on_one(lines, out=0.0):
    """That of `lines` with the handle `out` mm along it"""
    return next((e for e in lines if near(middle_of(e, within=out + 6), out, 1.5)), None)


def run():
    doc = FreeCAD.newDocument("InnerTolerance")
    FreeCADGui.activateWorkbench("PartDesignWorkbench")
    view().setCameraType("Orthographic")
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    rectangle(sk, 0, 0, 100, 60)
    rectangle(sk, 10, 20, 30, 20)
    sk.addGeometry(Part.Circle(V(85, 30, 0), V(0, 0, 1), 5), False)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sk
    pad.Length = 20
    doc.recompute()

    def holes(square, circle):
        """The pad's volume with the holes grown by as much, their corners round"""
        def grown(d):
            box = (30 + 2 * d) * (20 + 2 * d) - ((4 - math.pi) * d * d if d > 0 else 0)
            return box

        return 20 * (6000 - grown(square) - math.pi * (5 + circle) ** 2)

    edit(pad)
    hole = sides(10, 20, 30, 20)
    line = on_one(hole)
    if not check("the handle stands at the middle of a long side of the larger hole", line,
                 [middle_of(e, within=6) for e in hole]):
        return
    small = [middle_of((V(85, 30, 0) + 5 * w, w), within=3)
             for w in (V(math.cos(math.radians(a)), math.sin(math.radians(a)), 0)
                       for a in range(0, 360, 15))]
    check("the small hole has none", small == [None] * 24, small)
    outer = sides(0, 0, 100, 60)
    check("the outer outline keeps its own", on_one(outer), [middle_of(e, 6) for e in outer])

    before = list(doc.UndoNames)
    values = pull(line, 4, what="InnerFit")
    check("the pull is one undo step", len(doc.UndoNames) == len(before) + 1,
          (doc.UndoNames, before))
    d = pad.InnerFit.Value
    check("pulled 4 mm out of the hole it sets 4", near(d, 4, 0.6), values)
    check("both holes are larger", near(pad.AddSubShape.Volume, holes(d, d), 1),
          (pad.AddSubShape.Volume, holes(d, d)))
    check("it stands on the hole's side", on_one([line], d), (middle_of(line, 12), d))
    check("the panel's field has the value",
          near(tolerance_box(pad, 1).property("rawValue"), d, 1e-6),
          tolerance_box(pad, 1).property("rawValue"))
    names = [w.text() for w in mw().findChildren(QtWidgets.QLabel) if w.isVisible()]
    check("which has the name of the value in the view", TITLE in names, names)
    check("the Tolerance is untouched", pad.Fit.Value == 0, pad.Fit)

    values = pull(line, -7, what="InnerFit")
    d = pad.InnerFit.Value
    check("pulled into the hole it is negative and the holes are smaller",
          -4 < d < -2 and near(pad.AddSubShape.Volume, holes(d, d), 1),
          (values, pad.AddSubShape.Volume, holes(d, d)))
    values = pull(line, -20, what="InnerFit")
    check("one that leaves no hole goes back to one that works",
          -10 < pad.InnerFit.Value < d and pad.isValid(), (values, pad.State))
    pad.InnerFit = 4
    doc.recompute()
    leave()
    edit(pad)

    grown = pad.AddSubShape.Volume
    before = list(doc.UndoNames)
    offered, texts = answer_menu(lambda: right_click(line, about=4), "Intersection", title=MENU)
    check("a right click on it offers the inner join types, the one in use checked",
          offered == [(j, j == "Arc") for j in JOINS], (offered, texts))
    check("and not the outer outline's", texts and "Join type" not in texts, texts)
    check("Intersection makes the hole's corners sharp",
          pad.InnerFitJoin == "Intersection"
          and near(grown - pad.AddSubShape.Volume, 20 * (4 - math.pi) * 16, 1),
          (pad.InnerFitJoin, grown - pad.AddSubShape.Volume))
    check("the panel says so, the outer outline's is left alone",
          join_box(pad, 1).currentIndex() == 2 and pad.FitJoin == "Arc",
          (join_box(pad, 1).currentText(), pad.FitJoin))
    check("the choice is one undo step",
          list(doc.UndoNames) == ["Pad: inner join type"] + before, (doc.UndoNames, before))
    check("Tab goes to the Tolerance, its menu does not have the inner one",
          tab_to("Tolerance")
          and answer_menu(lambda: key(Qt.Key_Space), title=MENU)[0] is None)
    check("Tab goes to the Inner tolerance", tab_to(TITLE))
    offered, texts = answer_menu(lambda: key(Qt.Key_Space), "Arc", title=MENU)
    check("Space on it offers them too",
          offered == [(j, j == "Intersection") for j in JOINS] and pad.InnerFitJoin == "Arc",
          (offered, texts, pad.InnerFitJoin))
    leave()

    pad.InnerFit = 0
    pad.StartType = "Offset"
    pad.StartOffset = 15
    doc.recompute()
    edit(pad)
    check("with a start offset it is where the pad starts",
          on_one(sides(10, 20, 30, 20, 15)) and not on_one(hole),
          [middle_of(e, 6) for e in sides(10, 20, 30, 20, 15) + hole])
    leave()

    def alone():
        """A new body, the others hidden: the view is fitted to what is in edit"""
        for other in doc.findObjects("PartDesign::Body"):
            other.Visibility = False
        return doc.addObject("PartDesign::Body", "Body")

    # ---- the hole's side 6 mm from the outer one ----
    body = alone()
    sk = body.newObject("Sketcher::SketchObject", "Close")
    rectangle(sk, 0, 500, 100, 60)
    rectangle(sk, 35, 506, 30, 48)
    f = body.newObject("PartDesign::Pad", "ClosePad")
    f.Profile = sk
    f.Length = 5
    doc.recompute()
    edit(f)
    # the short sides of the outline are farther off, the hole's long ones are its x sides
    outer = on_one(sides(0, 500, 100, 60))
    inner = next((e for e in [(V(35, 530, 0), V(-1, 0, 0)), (V(65, 530, 0), V(1, 0, 0))]
                  + sides(35, 506, 30, 48) if near(middle_of(e, within=6), 0, 1.5)), None)
    if check("close to each other both are there", outer and inner, (outer, inner)):
        pull(outer, 3)
        first = (f.Fit.Value, f.InnerFit.Value)
        pull(inner, 2, what="InnerFit")
        check("and each can be taken", near(first[0], 3, 0.6) and first[1] == 0
              and f.Fit.Value == first[0] and near(f.InnerFit.Value, 2, 0.6),
              (first, f.Fit, f.InnerFit))
    leave()

    # ---- of 13 x 13 and 40 x 4 the second is the larger one grown by 2 ----
    body = alone()
    sk = body.newObject("Sketcher::SketchObject", "Two")
    rectangle(sk, 0, 600, 100, 60)
    rectangle(sk, 10, 620, 13, 13)
    rectangle(sk, 50, 620, 40, 4)
    f = body.newObject("PartDesign::Pad", "TwoPad")
    f.Profile = sk
    f.Length = 5
    doc.recompute()
    edit(f)
    lines = sides(10, 620, 13, 13) + [(V(10, 626.5, 0), V(-1, 0, 0)), (V(23, 626.5, 0), V(1, 0, 0))]
    line = on_one(lines)
    if check("the handle is on the larger of two holes", line, [middle_of(e, 6) for e in lines]):
        pull(line, 3, what="InnerFit")
        d = f.InnerFit.Value
        check("it keeps it as the other becomes larger",
              near(d, shared["MOVED"][0], 0.15) and near(d, 3, 1.1) and on_one([line], d)
              and all(middle_of(e, 6) is None for e in sides(50, 620, 40, 4)),
              (d, shared["MOVED"][0], middle_of(line, 9)))
        box = tolerance_box(f, 1)
        ends = []
        # (the first value typed after a drag, failing, goes back to the drag's)
        for value in ("2", "-30", "1"):
            shared["type_in"](box, value)
            ends.append((f.InnerFit.Value, f.isValid(), f.getStatusString()))
        check("a value that leaves no hole typed in the panel: it says so, and goes on after",
              ends[1][:2] == (-30, False) and ends[1][2] and ends[2][:2] == (1, True), ends)
    leave()

    body = alone()
    base = body.newObject("PartDesign::AdditiveBox", "Base")
    base.Length, base.Width, base.Height = 100, 320, 4
    for i, kind in enumerate(("Pocket", "Revolution", "Groove")):
        y = 100 + 80 * i
        sk = body.newObject("Sketcher::SketchObject", "For" + kind)
        rectangle(sk, 10, y, 80, 60)
        rectangle(sk, 20, y + 20, 30, 20)
        f = body.newObject("PartDesign::" + kind, kind)
        f.Profile = sk
        if kind == "Pocket":
            f.Length = 5
            f.Reversed = True
        else:
            f.ReferenceAxis = (sk, ["V_Axis"])
            f.Angle = 90
        doc.recompute()
        edit(f)
        lines = sides(20, y + 20, 30, 20)
        check("a %s has it" % kind, on_one(lines) and tab_to(TITLE),
              ([middle_of(e, 6) for e in lines], f.State))
        leave()

    body = alone()
    sk = body.newObject("Sketcher::SketchObject", "Whole")
    rectangle(sk, 0, 400, 100, 60)
    f = body.newObject("PartDesign::Pad", "WholePad")
    f.Profile = sk
    f.Length = 5
    doc.recompute()
    edit(f)
    check("a profile without a hole has the outer outline's only",
          tab_to("Tolerance") and not tab_to(TITLE), joins["value_labels"]())
    leave()


QtCore.QTimer.singleShot(1500, lambda: shared["start"](run))
