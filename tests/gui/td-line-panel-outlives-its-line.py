# SPDX-License-Identifier: LGPL-2.1-or-later
"""A line of a drawing is taken away while the panel that edits it is open.

A cosmetic line, a cosmetic circle and a centre line, each edited in its panel, another of
the same look in the same place beside it. With the panel open the line is erased by Del, or
an Undo or a Redo of another step puts the view's lines back as they were. Claims:
  - the program goes on; the panel of a line erased closes, and the line stays erased;
  - one Undo brings it back, and nothing is left open;
  - after an Undo or a Redo of another step, a panel still open changes the line the drawing
    has, and not the one beside it: with OK, as one step, which an Undo takes back. The same
    with nothing done in between.

ONLY=<part of a case's name> runs those alone.
"""
import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ONLY = os.environ.get("ONLY", "")
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
V = App.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return good


def later(what, *args):
    QtCore.QTimer.singleShot(0, lambda: what(*args))


def child(kind, name):
    found = Gui.getMainWindow().findChildren(kind, name)
    return found[0] if found else None


def press(role):
    kind = QtWidgets.QDialogButtonBox
    for box in Gui.getMainWindow().findChildren(kind):
        if box.button(getattr(kind, role)):
            later(box.button(getattr(kind, role)).click)
            return True
    return False


def panel():
    return Gui.Control.activeDialog()


def drawing():
    """a box seen from the top, with a cosmetic line, a circle and a centre line of its own"""
    doc = App.newDocument("Lines")
    box = doc.addObject("Part::Box", "Block")
    box.Length, box.Width = 40, 20
    page = doc.addObject("TechDraw::DrawPage", "Page")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    page.Template.Template = os.path.join(
        App.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg"
    )
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = V(0, 0, 1)
    view.X, view.Y = 120, 120
    doc.recompute()
    page.ViewObject.doubleClicked()
    return doc, view


def lines(view, kind):
    return view.CenterLines if kind == "centre" else view.CosmeticEdges


def name_of(view, kind, tag):
    """the selection's name of a line"""
    getter = "getCenterLineBySelection" if kind == "centre" else "getCosmeticEdgeBySelection"
    for i in range(len(view.getEdgeNames())):
        try:
            if getattr(view, getter)("Edge%d" % i).Tag == tag:
                return "Edge%d" % i
        except Exception:
            continue
    return None


COMMAND = {
    "line": "TechDraw_2PointCosmeticLine",
    "circle": "TechDraw_CosmeticCircle",
    "centre": "TechDraw_2PointCenterLine",
}
FIELD = {"line": "qsbx2", "circle": "qsbRadius", "centre": "qsbExtend"}


def tags(view, kind):
    return [one.Tag for one in lines(view, kind)]


def value(view, kind, tag):
    one = [one for one in lines(view, kind) if one.Tag == tag]
    if not one:
        return -1  # not there
    one = one[0]
    if kind == "centre":
        return one.Extension
    return one.Radius if kind == "circle" else one.End.x


def add(view, kind):
    if kind == "line":
        view.makeCosmeticLine(V(-12, 15, 0), V(12, 15, 0))
    elif kind == "circle":
        view.makeCosmeticCircle(V(0, 0, 0), 4)
    else:
        view.makeCenterLine(["Vertex0", "Vertex1"], 2)


def one_case(kind, way, end):
    label = "%s, %s, %s: " % (kind, way, end)
    doc, view = drawing()
    yield 1500
    doc.UndoMode = 1
    doc.openTransaction("The line")
    add(view, kind)
    add(view, kind)
    doc.commitTransaction()
    doc.recompute()
    yield 300
    beside, tag = tags(view, kind)
    if way in ("undo", "redo"):
        # a step after the lines' own, which has nothing to do with them
        doc.openTransaction("Another")
        add(view, kind)
        doc.commitTransaction()
        doc.recompute()
        yield 300
        if way == "redo":
            doc.undo()
            doc.recompute()
            yield 300
    before = value(view, kind, tag)
    name = name_of(view, kind, tag)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(view, name)
    yield 200
    later(Gui.runCommand, COMMAND[kind])
    yield 800
    field = child(QtWidgets.QWidget, FIELD[kind])
    if not check(label + "its panel is open", field is not None, name):
        return
    if way == "erase":
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(view, name)
        yield 200
        later(Gui.runCommand, "Std_Delete")
        yield 800
        check(label + "it alone is erased", tags(view, kind) == [beside], len(tags(view, kind)))
        check(label + "its panel is closed", not panel())
    elif way != "nothing":
        # the document's own: a page's Undo takes the steps made by input to that page, and
        # which input a step of this script's follows is chance
        later(doc.undo if way == "undo" else doc.redo)
        yield 800
        want = 2 if way == "undo" else 3
        check(label + "the other step is taken", len(tags(view, kind)) == want, doc.UndoNames)
        check(label + "it is there under its tag", tag in tags(view, kind))
    steps_before = len(doc.UndoNames)
    note("INFO " + label + "the panel is " + ("open" if panel() else "closed"))
    was_open = bool(panel())
    if was_open:
        field = child(QtWidgets.QWidget, FIELD[kind])
        field.setProperty("rawValue", 7.0)
        yield 500
        press("Ok" if end == "OK" else "Cancel")
        yield 800
    check(label + "the program goes on, no panel left", not panel())
    if way == "erase":
        check(label + "it stays erased", tag not in tags(view, kind))
        later(Gui.runCommand, "Std_Undo")
        yield 500
        check(label + "one Undo brings it back", tag in tags(view, kind), doc.UndoNames)
        check(label + "nothing is left open", not panel() and not doc.HasPendingTransaction)
    elif was_open:
        now = value(view, kind, tag)
        want = 7.0 if end == "OK" else before
        check(label + "the drawing's line is as the panel was left", abs(now - want) < 1e-6, now)
        now = value(view, kind, beside)
        check(label + "the one beside it is as it was", abs(now - before) < 1e-6, now)
        more = len(doc.UndoNames) - steps_before
        check(label + "steps made", more == (1 if end == "OK" else 0), doc.UndoNames)
        if end == "OK":
            later(Gui.runCommand, "Std_Undo")
            yield 500
            now = value(view, kind, tag)
            check(label + "an Undo takes it back", abs(now - before) < 1e-6, now)
    doc.recompute()
    yield 500


WAYS = ("erase", "undo", "redo", "nothing")
CASES = [(k, w, e) for k in COMMAND for w in WAYS for e in ("OK", "Cancel")]


def steps():
    for case in CASES:
        if ONLY and ONLY not in " ".join(case):
            continue
        try:
            yield from one_case(*case)
        except Exception:
            check(" ".join(case) + ": ran to its end", False, traceback.format_exc())
        Gui.Control.closeDialog()
        yield 300
        for name in list(App.listDocuments()):
            Gui.getDocument(name).resetEdit()
            App.closeDocument(name)
        yield 300


RUN = steps()


def turn():
    try:
        wait = next(RUN)
    except StopIteration:
        note("DONE")
        Gui.getMainWindow().close()
        return
    except Exception:
        check("ran", False, traceback.format_exc())
        note("DONE")
        Gui.getMainWindow().close()
        return
    QtCore.QTimer.singleShot(wait, turn)


QtCore.QTimer.singleShot(1500, turn)
