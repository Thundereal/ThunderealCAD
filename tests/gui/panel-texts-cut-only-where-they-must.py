"""In a narrow PartDesign panel a text is cut only where it has no room (register 1155).

The user, 2026-12-25: "the size reduce is often at the cost of ellipse shorten
the label while leaving the edit box unnecessarily long. for example, task pad,
'Tolerance', 'Inner Fit' and so on". Every text went to about six letters as soon
as one of them did not fit: "Reversed" was "Rev..." with the rest of its row
empty.

The Pad, the Pocket, the Hole and the Fillet docked, the dock dragged during the
edit to the panel's least width and to 20, 40 and 60 px above it. Claims at
each width:
  - a text with nothing beside it but empty room is whole;
  - a cut text has no room: given its whole width, the page would need more
    than it has;
  - a wider panel cuts no text that a narrower one shows whole;
  - every cut text ends in "..." and has the whole of it in its hint.
"""
import os

_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "panel-texts-whole-while-room.py"), encoding="utf-8").read()
# that test's helpers: the features, the texts of a panel, the dock's edge dragged
exec(compile(_src[: _src.index("def run():")], "panel-texts-whole-while-room.py", "exec"))


def page():
    return task_area().widget()


def beside(w):
    """The room to the right of a text up to the next thing in its row, or to
    the edge of what it stands in"""
    box = w.parentWidget()
    left = w.mapTo(page(), QtCore.QPoint(0, 0)).x()
    mid = w.mapTo(page(), w.rect().center()).y()
    edge = box.mapTo(page(), box.contentsRect().topRight()).x()
    for o in page().findChildren(QtWidgets.QWidget):
        if not o.isVisible() or o is w or o.isAncestorOf(w) or w.isAncestorOf(o):
            continue
        at = o.mapTo(page(), QtCore.QPoint(0, 0))
        if at.x() > left and at.y() <= mid <= at.y() + o.height():
            edge = min(edge, at.x())
    return edge - (left + w.width())


def asked_anew():
    """The page's least width with every layout and every box asked again"""
    for lay in page().findChildren(QtWidgets.QLayout):
        lay.invalidate()
    for box in page().findChildren(QtWidgets.QWidget):
        box.updateGeometry()
    page().updateGeometry()
    return page().minimumSizeHint().width()


def would_need(w, takes, has):
    """What the page needs with this one text whole"""
    was = w.minimumWidth()
    w.setMinimumWidth(w.width() + takes - has)
    need = asked_anew()
    w.setMinimumWidth(was)
    asked_anew()
    return need


def look(kind, f):
    show_tasks()
    edit(f)
    d = combo_dock()
    least = task_view().minimumSizeHint().width() + d.width() - task_view().width()
    drag_edge(d, least - d.width() - 60)
    settle(1)
    before = None
    for more in (0, 20, 40, 60):
        if more:
            drag_edge(d, least + more - d.width())
            settle(0.8)
        tag = "%s, %d above its least width" % (kind, more)
        items = cut()
        room = task_area().viewport().width()
        note("INFO %s: dock %d, page %d, cut: %s" % (tag, d.width(), room, told(items)))
        picture("%s-least-%d" % (kind, more))
        # more than the gap between two things of a row
        gap = page().style().pixelMetric(QtWidgets.QStyle.PM_LayoutHorizontalSpacing) + 6
        alone = [(plain(w), beside(w)) for w, has, takes in items
                 if beside(w) >= takes - has + max(gap, 6)]
        check("%s: none is cut beside empty room" % tag, not alone, alone)
        idle = [(plain(w), need, room) for w, has, takes in items
                for need in [would_need(w, takes, has)] if need <= room]
        check("%s: each cut one would make the page too wide" % tag, not idle, idle)
        names = {plain(w) for w, _, _ in items}
        if before is not None:
            check("%s: none is cut that was whole narrower" % tag, names <= before,
                  names - before)
        before = names
        check_cut(tag)
    end()


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        check("the Classic look is applied", FreeCADGui.applyTheme("Classic"))
        settle(2.5)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(2)
        doc, body, box, sk = make()
        for kind in ("Pad", "Pocket", "Hole", "Fillet"):
            look(kind, feature(doc, body, box, sk, kind))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCADGui.getDocument(name).resetEdit()
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
