"""A group's name in the property view has the whole row, and the group is
open.

Register 1331: PropertyEditor::rowsInserted() left out the
last row put in. A group is put in as a row by itself, so none was ever told
to take both columns, and a name longer than the first column was cut there,
with the second column empty beside it. A view that is reset, as it is when
the selection is cleared, forgets it for the groups it keeps.

Claims, a box selected and its data shown:
  - every group shown takes both columns and is open;
  - so does the group of a property added while the box is selected, and one
    that comes in after all the others;
  - a name longer than the first column is painted on past that column;
  - all of it holds when the selection was cleared and the box is selected
    again;
  - a property's own row takes one column, as before;
  - a group closed by hand is closed still when the box is selected again.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
LONG = "Measured by hand and typed in from the paper sheet"
STEPS = []
STATE = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def data_view():
    """The property view's data side: the one that has the box's Length."""
    root = QtCore.QModelIndex()
    for view in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeView):
        if view.metaObject().className() != "Gui::PropertyEditor::PropertyEditor":
            continue
        model = view.model()
        for row in range(model.rowCount(root)):
            group = model.index(row, 0, root)
            for r in range(model.rowCount(group)):
                if model.index(r, 0, group).data() == "Length":
                    return view
    return None


def groups(view):
    """The groups shown, in order: name -> index."""
    root = QtCore.QModelIndex()
    model = view.model()
    found = {}
    for row in range(model.rowCount(root)):
        index = model.index(row, 0, root)
        if model.rowCount(index) and not view.isRowHidden(row, root):
            found[index.data()] = index
    return found


def select_again():
    FreeCADGui.Selection.clearSelection()
    settle(800)
    FreeCADGui.Selection.addSelection(STATE["box"])
    settle(1500)


def every_group(when, closed=()):
    """Checks the groups; returns the view, or None where there is none."""
    root = QtCore.QModelIndex()
    view = data_view()
    if not check("the data of the box is shown, %s" % when, view is not None):
        return None
    shown = groups(view)
    note("groups %s: %s" % (when, list(shown)))
    narrow = [n for n, i in shown.items() if not view.isFirstColumnSpanned(i.row(), root)]
    check("every group takes both columns, %s" % when, shown and not narrow,
          "one column only: %s" % narrow)
    shut = sorted(n for n, i in shown.items() if not view.isExpanded(i))
    check("every group is open but those closed by hand, %s" % when,
          shut == sorted(closed), "closed: %s" % shut)
    wide = [i.data() for g in shown.values()
            for i in [view.model().index(0, 0, g)]
            if view.isFirstColumnSpanned(0, g)]
    check("a property's row takes one column, %s" % when, not wide, wide)
    return view


def painted_past(when):
    """The long name is painted on in the second column's place."""
    view = data_view()
    index = groups(view).get(LONG) if view else None
    if not check("the group with the long name is shown, %s" % when, index is not None):
        return
    view.header().resizeSection(0, 120)
    view.scrollTo(index)
    settle(500)
    rect = view.visualRect(index)
    first = view.columnWidth(0)
    needs = view.fontMetrics().horizontalAdvance(LONG)
    note("first column %d, both %d, the name needs %d, its row %s"
         % (first, view.header().length(), needs, rect))
    check("the name is longer than the first column, %s" % when, needs > first + 40)
    pixmap = view.viewport().grab()
    pixmap.save(os.path.join(OUT, "group-%s.png" % when.replace(" ", "-")))
    image = pixmap.toImage()
    scale = image.width() / max(1, view.viewport().width())
    # inside the row and past the grid line between the columns
    left, right = int((first + 4) * scale), int((first + 40) * scale)
    top, bottom = int((rect.top() + 3) * scale), int((rect.bottom() - 3) * scale)
    colours = {image.pixel(x, y) for x in range(left, min(right, image.width()))
               for y in range(top, min(bottom, image.height()))}
    check("the name is painted on past the first column, %s" % when, len(colours) > 1,
          "%d colours there" % len(colours))


def first_time():
    doc = FreeCAD.newDocument("GroupSpans")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    STATE["box"] = box
    FreeCADGui.Selection.addSelection(box)
    settle(1500)
    every_group("the first time")


def added():
    box = STATE["box"]
    box.addProperty("App::PropertyFloat", "Middle", LONG, "")
    settle(1500)
    every_group("with a group added")
    painted_past("with a group added")
    box.addProperty("App::PropertyFloat", "Last", "Zulu#9", "")
    settle(1500)
    view = every_group("with one added at the end")
    if view:
        check("the one added at the end is the last", list(groups(view))[-1:] == ["Zulu"],
              list(groups(view)))


def again():
    select_again()
    every_group("selected again")
    painted_past("selected again")


def closed_by_hand():
    view = data_view()
    index = groups(view).get("Zulu") if view else None
    if not check("the last group is there to be closed", index is not None):
        return
    view.collapse(index)
    settle(300)
    select_again()
    every_group("one closed by hand", closed=["Zulu"])


def finish():
    FreeCADGui.Selection.clearSelection()
    settle(300)
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        STEPS[:] = []
    QtCore.QTimer.singleShot(800, advance)


STEPS[:] = [first_time, added, again, closed_by_hand]
QtCore.QTimer.singleShot(2500, advance)
