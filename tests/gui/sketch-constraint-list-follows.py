# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch panel's list of constraints while constraints are taken away.

The list keeps each constraint's number. Between a constraint's deletion and the list made
anew it is drawn, asked and clicked. Claims, for each way a constraint goes:
  - the program goes on, the list drawn, its rows selected and hovered in between;
  - after it the list has as many rows as the sketch has constraints, under the right names.

Ways: Del on the list's rows, the last one and all; Del on an edge, which takes its
constraints; an Undo and a Redo; the same with a row's name being typed; a script that deletes
in the middle of an edit, the list used before the event loop has turned.

ONLY=<a case's name> runs one.
"""
import os
import sys
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import move_pointer  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ONLY = os.environ.get("ONLY", "")
Qt = QtCore.Qt
V = App.Vector
RUNNING = []    # what later() has begun


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return good


def later(what, *args):
    """`what` from the event loop; the next step waits until it has ended"""
    def go():
        try:
            what(*args)
        finally:
            RUNNING.remove(go)
    RUNNING.append(go)
    QtCore.QTimer.singleShot(0, go)


def rows():
    return Gui.getMainWindow().findChild(QtWidgets.QListWidget, "listWidgetConstraints")


def use(box=False):
    """the list drawn at once, every row asked, hovered and selected; a check box clicked"""
    view = rows()
    view.viewport().repaint()
    for r in range(view.count()):
        item = view.item(r)
        for role in (Qt.DisplayRole, Qt.EditRole, Qt.ToolTipRole, Qt.DecorationRole):
            item.data(role)
        move_pointer(view.viewport(), view.visualItemRect(item).center())
        item.setSelected(True)
    if box and view.count():
        item = view.item(view.count() - 1)
        turned = Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked
        item.setCheckState(turned)
    view.clearSelection()


def follows(label, sketch):
    view = rows()
    names = [c.Name for c in sketch.Constraints]
    listed = [view.item(r).data(Qt.EditRole) for r in range(view.count())]
    check(label + ": the list has the sketch's constraints", listed == names, (listed, names))


def sketched():
    doc = App.newDocument("Listed")
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    for x in (0, 20, 40):
        sketch.addGeometry(Part.LineSegment(V(x, 0, 0), V(x + 10, 8, 0)), False)
        i = len(sketch.Geometry) - 1
        for kind, at in (("DistanceX", 10.0), ("DistanceY", 8.0)):
            n = sketch.addConstraint(Sketcher.Constraint(kind, i, 1, i, 2, at))
            sketch.renameConstraint(n, "%s%d" % (kind, i))
    doc.recompute()
    doc.UndoMode = 1
    doc.clearUndos()
    Gui.getDocument(doc.Name).setEdit(sketch)
    return doc, sketch


def select_rows(which):
    view = rows()
    view.setFocus()
    view.clearSelection()
    for r in which:
        view.item(r).setSelected(True)


def type_name(row):
    view = rows()
    view.setCurrentItem(view.item(row))
    view.editItem(view.item(row))


def last_row(doc, sketch):
    select_rows([5])
    yield 200
    later(Gui.runCommand, "Std_Delete")
    yield 700
    use()
    check("last_row: it is deleted", len(sketch.Constraints) == 5, len(sketch.Constraints))


def all_rows(doc, sketch):
    select_rows(range(6))
    yield 200
    later(Gui.runCommand, "Std_Delete")
    yield 700
    use()
    check("all_rows: they are deleted", not sketch.Constraints, len(sketch.Constraints))


def edge(doc, sketch):
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(sketch, "Edge2")
    yield 200
    later(Gui.runCommand, "Std_Delete")
    yield 700
    use()
    check("edge: its constraints went with it", len(sketch.Constraints) == 4,
          len(sketch.Constraints))


def undone(doc, sketch):
    doc.openTransaction("More")
    n = sketch.addConstraint(Sketcher.Constraint("Horizontal", -1, 1, 0, 1))
    sketch.renameConstraint(n, "Seventh")
    doc.commitTransaction()
    yield 500
    check("undone: the seventh is there", rows().count() == 7, rows().count())
    for what, want in ((doc.undo, 6), (doc.redo, 7), (doc.undo, 6)):
        later(lambda: (what(), use()))
        yield 600
        check("undone: as many as wanted", len(sketch.Constraints) == want,
              (len(sketch.Constraints), want))


def undone_typing(doc, sketch):
    doc.openTransaction("More")
    n = sketch.addConstraint(Sketcher.Constraint("Horizontal", -1, 1, 0, 1))
    sketch.renameConstraint(n, "Seventh")
    doc.commitTransaction()
    yield 500
    type_name(6)
    yield 400
    box = rows().findChild(QtWidgets.QLineEdit)
    check("undone_typing: a name is being typed", box is not None)
    if box is not None:
        QtTest.QTest.keyClicks(box, "abc")
    later(doc.undo)
    yield 700
    use()
    check("undone_typing: it is gone", len(sketch.Constraints) == 6, len(sketch.Constraints))


def script(doc, sketch):
    def go():
        sketch.delConstraint(5)
        use()
        sketch.delGeometry(1)
        use(box=True)
        sketch.deleteAllConstraints()
        use(box=True)
    later(go)
    yield 900
    check("script: nothing is left", not sketch.Constraints, len(sketch.Constraints))


def script_unsolved(doc, sketch):
    """many at once, which the sketch does not solve in between"""
    def go():
        sketch.delGeometries([0, 1, 2])
        use(box=True)
        sketch.Constraints = []
        use(box=True)
    later(go)
    yield 900
    check("script_unsolved: nothing is left", not sketch.Constraints, len(sketch.Constraints))


def steps():
    for case in (last_row, all_rows, edge, undone, undone_typing, script, script_unsolved):
        label = case.__name__
        if ONLY and ONLY != label:
            continue
        note("INFO now " + label)
        doc, sketch = sketched()
        yield 1200
        if check(label + ": six rows", rows() is not None and rows().count() == 6):
            use()
            try:
                yield from case(doc, sketch)
                follows(label, sketch)
            except Exception:
                check(label + ": ran to its end", False, traceback.format_exc())
        Gui.getDocument(doc.Name).resetEdit()
        yield 300
        App.closeDocument(doc.Name)
        yield 400


RUN = steps()


def turn():
    # A moved pointer turns the event loop: on a slow machine the next step
    # came in the middle of use() and took the list from under it
    if RUNNING:
        QtCore.QTimer.singleShot(50, turn)
        return
    try:
        wait = next(RUN)
    except StopIteration:
        wait = None
    except Exception:
        check("ran", False, traceback.format_exc())
        wait = None
    if wait is None:
        note("DONE")
        Gui.getMainWindow().close()
        return
    QtCore.QTimer.singleShot(wait, turn)


QtCore.QTimer.singleShot(1500, turn)
