"""The operations tree of the transaction panel shows each row once, and under an
object groups only (register 1302).

The user, on a step of a box and a cylinder: rows painted twice, an object's rows
left on the screen when it was closed, a click on an arrow that opened nothing. The
model was right all the time, so this walks the VIEW: indexBelow() from the first row
is what is drawn, and must be what the model has under the nodes that are open -- each
row once, in order, under its parent. And the layout, the user: "add a group entry
before any level change. never insert a group item before any leaf item, because
otherwise when you expand the group item, it's children looks at the same level as the
sibling items".

An unsaved document, view changes logged in the steps (ViewObjectTransaction). Steps: a
box and a cylinder with values and looks of their own; the box alone; the cylinder's
values alone; the box's look alone; six cones, more than the tree opens by itself.
Claims, for each step as it is chosen, and again after every object is closed and
opened by a click on its arrow:
  1. what the view shows is what the model has, row for row;
  2. an object closed takes its rows with it; opened, they are back;
  3. under an object groups only: "Display (view properties) -- N changes" first and
     closed, "Properties -- N changes" after it and open; the one alone where there is
     no other;
  4. an object of the six opens by its arrow with its Properties open;
  5. the rows stand to the right of their group, the groups of their object, and the
     number in the first column is written from the left, where that is seen.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCGROUP = "User parameter:BaseApp/Preferences/Document"

# One handle for the run, a flush per line (register 411)
_result = None


def note(msg):
    global _result
    if _result is None:
        _result = open(RESULT, "a", encoding="utf-8")
    _result.write(str(msg) + "\n")
    _result.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def panel():
    for d in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            return d, w
    return None, None


def view_with(log, header, also=None):
    """The list whose header has `header` in sight, and `also` in sight or not. The
    graph's twin has it hidden, and the list of versions has a Name too"""
    for v in log.findChildren(QtWidgets.QTreeView):
        m = v.model()
        if m is None:
            continue
        heads = [m.headerData(c, QtCore.Qt.Horizontal) for c in range(m.columnCount())]
        if also is not None and also not in heads:
            continue
        for c in range(m.columnCount()):
            if not v.isColumnHidden(c) and m.headerData(c, QtCore.Qt.Horizontal) == header:
                return v
    return None


def step(doc, name, fn):
    doc.openTransaction(name)
    fn()
    doc.recompute()
    doc.commitTransaction()


def text(ix):
    parts = [ix.sibling(ix.row(), c).data() for c in range(ix.model().columnCount())]
    return " ".join(str(p) for p in parts if p not in (None, ""))


def depth(ix):
    n = 0
    while ix.parent().isValid():
        ix = ix.parent()
        n += 1
    return n


def drawn(view):
    """What the view shows, top to bottom: (depth, text) by indexBelow()"""
    out = []
    ix = view.model().index(0, 0)
    while ix.isValid() and len(out) < 5000:
        out.append((depth(ix), text(ix)))
        ix = view.indexBelow(ix)
    return out


def held(view, parent=None):
    """What it should show: the model's rows under the nodes that are open"""
    m = view.model()
    parent = parent or QtCore.QModelIndex()
    out = []
    for r in range(m.rowCount(parent)):
        ix = m.index(r, 0, parent)
        out.append((depth(ix), text(ix)))
        if view.isExpanded(ix):
            out += held(view, ix)
    return out


def places(view):
    """The rows drawn stand one below the other, none on another's place"""
    tops = []
    ix = view.model().index(0, 0)
    while ix.isValid() and len(tops) < 5000:
        r = view.visualRect(ix)
        if r.isValid():
            tops.append(r.top())
        ix = view.indexBelow(ix)
    return all(b > a for a, b in zip(tops, tops[1:]))


def as_held(view, what):
    a, b = drawn(view), held(view)
    extra = [x for x in a if a.count(x) > b.count(x)]
    check("1. %s: the view shows what the model has, row for row" % what, a == b,
          "%d drawn, %d held%s" % (len(a), len(b), ", too often: %s" % extra[:3] if extra else ""))
    check("1. %s: no row on another's place" % what, places(view))


def click_arrow(view, ix):
    view.scrollTo(ix)
    r = view.visualRect(ix)
    at = QtCore.QPoint(r.left() - view.indentation() // 2, r.center().y())
    QtTest.QTest.mouseClick(view.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
    pump(0.2)


def rows_of(view, parent):
    m = view.model()
    return [m.index(r, 0, parent) for r in range(m.rowCount(parent))]


def count_of(line):
    tail = line.rsplit(" -- ", 1)[-1].split()
    return int(tail[0]) if len(tail) == 2 and tail[1] == ("change" if tail[0] == "1"
                                                          else "changes") else None


def layout(view, owner, what, display, own):
    """Claims 3 and 5 on one open object: which groups it has, how they read"""
    groups = rows_of(view, owner)
    lines = [g.data() for g in groups]
    names = [line.rsplit(" -- ", 1)[0] for line in lines]
    expected = (["Display (view properties)"] if display else []) + (["Properties"] if own else [])
    if not check("3. %s: groups only, the display first" % what, names == expected, lines):
        return
    for group, name in zip(groups, names):
        rows = rows_of(view, group) if view.isExpanded(group) else []
        check("3. %s: %s %s" % (what, name, "closed" if name.startswith("Display") else "open"),
              view.isExpanded(group) == (name == "Properties"))
        if rows:
            check("3. %s: %s says how many" % (what, name), count_of(group.data()) == len(rows),
                  (group.data(), len(rows)))
            left = [view.visualRect(ix).left() for ix in (owner, group, rows[0])]
            check("5. %s: each level stands to the right of the one above" % what,
                  left[0] < left[1] < left[2], left)
            align = rows[0].data(QtCore.Qt.TextAlignmentRole)
            check("5. %s: the number is written from the left" % what,
                  align is None or not int(getattr(align, "value", align))
                  & int(QtCore.Qt.AlignRight.value), align)
    total = count_of(owner.data())
    check("3. %s: the object's number is its groups'" % what,
          total is None or total == sum(count_of(line) or 0 for line in lines),
          (owner.data(), lines))


def run():
    group = FreeCAD.ParamGet(DOCGROUP)
    had = group.GetBool("ViewObjectTransaction", False)
    group.SetBool("ViewObjectTransaction", True)
    try:
        doc = FreeCAD.newDocument("Drawn")
        doc.UndoMode = 1
        made = {}

        def make():
            made["box"] = doc.addObject("Part::Box", "Box")
            made["cyl"] = doc.addObject("Part::Cylinder", "Cylinder")
            made["cones"] = [doc.addObject("Part::Cone", "Cone%d" % i) for i in range(6)]

        step(doc, "Make", make)
        box, cyl = made["box"], made["cyl"]

        def both():
            box.Length, box.Width, box.Height = 11, 12, 13
            box.Label = "Plate"
            cyl.Radius = 3
            box.ViewObject.LineWidth = 4
            box.ViewObject.PointSize = 5
            cyl.ViewObject.LineWidth = 3

        step(doc, "Two objects", both)

        def one():
            box.Height = 20
            box.ViewObject.LineWidth = 6

        step(doc, "One object", one)
        step(doc, "Values alone", lambda: setattr(cyl, "Height", 30))
        step(doc, "Look alone", lambda: setattr(box.ViewObject, "LineWidth", 7))

        def cones():
            for i, cone in enumerate(made["cones"]):
                cone.Height = 20 + i
                cone.ViewObject.LineWidth = 3

        step(doc, "Six objects", cones)
        dock, log = panel()
        dock.show()
        dock.raise_()
        dock.setFloating(True)
        dock.resize(1100, 900)
        pump(1.5)
        rows, ops = view_with(log, "Name", "Inverts"), view_with(log, "Op")
        if not check("the panel's two lists are there", rows is not None and ops is not None):
            return
        name = next(c for c in range(rows.model().columnCount())
                    if rows.model().headerData(c, QtCore.Qt.Horizontal) == "Name")

        for what, groups in (("Two objects", [(True, True), (True, True)]),
                             ("One object", [(True, True)]),
                             ("Values alone", [(False, True)]),
                             ("Look alone", [(True, False)]),
                             ("Six objects", [(True, True)] * 6)):
            m = rows.model()
            while m.canFetchMore(QtCore.QModelIndex()):
                m.fetchMore(QtCore.QModelIndex())
            row = [r for r in range(m.rowCount()) if m.index(r, name).data() == what]
            if not check("%s: its row is there" % what, len(row) == 1, row):
                continue
            rows.selectionModel().select(
                m.index(row[0], 0), QtCore.QItemSelectionModel.ClearAndSelect
                | QtCore.QItemSelectionModel.Rows)
            pump(0.6)
            note("INFO %s: %s" % (what, drawn(ops)[:24]))
            owners = rows_of(ops, QtCore.QModelIndex())
            check("%s: its objects" % what, len(owners) == len(groups), [o.data() for o in owners])
            as_held(ops, what)
            few = len(owners) <= 5
            check("4. %s: %s" % (what, "open as it comes" if few else "closed as it comes"),
                  all(ops.isExpanded(o) == few for o in owners))
            for owner, (display, own) in zip(owners, groups):
                label = "%s, %s" % (what, owner.data().split(" -- ")[0])
                if few:
                    layout(ops, owner, label, display, own)
                    click_arrow(ops, owner)
                    check("2. %s: closed by its arrow" % label, not ops.isExpanded(owner))
                    as_held(ops, label + ", closed")
                click_arrow(ops, owner)
                check("2. %s: opened by its arrow" % label, ops.isExpanded(owner))
                as_held(ops, label + ", opened by its arrow")
                layout(ops, owner, label + ", opened by its arrow", display, own)
                shut = [g for g in rows_of(ops, owner) if not ops.isExpanded(g)]
                if shut:
                    click_arrow(ops, shut[0])
                    check("2. %s: its display opened by its arrow" % label,
                          ops.isExpanded(shut[0]))
                    as_held(ops, label + ", with its display")
                    click_arrow(ops, shut[0])
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
    group.SetBool("ViewObjectTransaction", had)
    for each in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(each)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
