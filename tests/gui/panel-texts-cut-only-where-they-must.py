"""In a narrow PartDesign panel a text is cut only where it has no room (register 1155).

The user, 2026-12-25: "the size reduce is often at the cost of ellipse shorten
the label while leaving the edit box unnecessarily long. for example, task pad,
'Tolerance', 'Inner Fit' and so on". Every text went to about six letters as soon
as one of them did not fit: "Reversed" was "Rev..." with the rest of its row
empty.

The Pad, the Pocket, the Hole and the Fillet, docked in Classic and in an overlay
in Light and Dark (GT_KIND), the dock or overlay dragged during the edit to the
panel's least width and to 20, 40 and 60 px above it. Claims at
each width:
  - the page is no wider than its room, so nothing at its right is cut off: at
    the least width the texts that take nothing one by one were all whole, and
    together they made the page 16 px too wide (register 1173);
  - a text with nothing beside it but empty room is whole;
  - a cut text has no room: given its whole width, the page would need more
    than it has;
  - a wider panel cuts no text that a narrower one shows whole;
  - every cut text ends in "..." and has the whole of it in its hint.
What each text takes is found by asking the page's layouts once or twice for
each, so it must not be done over and over. By the panel's own log line, for the
Pad and the Hole at their least width: ten steps of the wheel over a number, and
six seconds of a box blinking "Selecting" while it waits for a pick, measure the
texts no more than once each; and the dock dragged wider and back, not at all.
"""
import os

KIND = os.environ.get("GT_KIND", "Classic")  # or Light, or Dark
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
    boxes = page().findChildren(QtWidgets.QWidget)
    for box in boxes:
        box.updateGeometry()
    # a box with a least width of its own, a titled one since register 1116, is
    # held at what its texts take now: at what they would take, the inner first
    for box in reversed(boxes):
        floor = box.property("taskFormFloor")
        if floor is not None and box.layout() and box.property("taskPageNotShown") is None:
            box.setMinimumWidth(max(int(floor), box.layout().totalMinimumSize().width()))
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


measured = []


class MeasureLines:
    """The console's lines of Gui's TaskTextFit, one for each measuring"""

    def __call__(self, notifier, message, level):
        if "task texts: least" in message:
            measured.append(message.strip())


def times(tag, most):
    settle(1)
    note("INFO %s: measured %s" % (tag, measured))
    check("%s: the texts are measured %s" % (tag, "once at most" if most else "not at all"),
          len(measured) <= most, len(measured))
    del measured[:]


def wheel(box, steps):
    at = QtCore.QPointF(box.rect().center())
    for _ in range(steps):
        QtWidgets.QApplication.sendEvent(box, QtGui.QWheelEvent(
            at, QtCore.QPointF(box.mapToGlobal(at.toPoint())), QtCore.QPoint(),
            QtCore.QPoint(0, 120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False))
        settle(0.2)


def drag_to(width, past=None):
    """The panel dragged to a width: by the edge of its dock in Classic, where the
    mouse may go past the least width, by the overlay's own grip in the looks that
    keep the panel in an overlay"""
    if overlaid():
        drag_overlay(width)
    else:
        drag_edge(combo_dock(), (width if past is None else past) - combo_dock().width())


def how_often(kind, f):
    show_tasks()
    edit(f)
    check("%s: precondition, the panel says when it measures its texts" % kind, measured)
    d = holder()
    least = task_view().minimumSizeHint().width() + d.width() - task_view().width()
    drag_to(least, least - 60)
    settle(1)
    box = next((w for w in page().findChildren(QtWidgets.QAbstractSpinBox)
                if w.isVisible() and w.isEnabled()), None)
    if check("%s: precondition, it has a number" % kind, box is not None):
        box.setFocus()
        settle(0.5)
        del measured[:]
        was = box.text()
        wheel(box, 10)
        check("%s: precondition, the wheel changes the number" % kind, box.text() != was,
              (was, box.text()))
        times("%s, ten steps of the wheel" % kind, 1)
    drag_to(d.width() + 60)
    drag_to(d.width() - 60)
    times("%s, the dock dragged wider and back" % kind, 0)
    if kind == "Pad":
        wait_for_pick("%s at its least width" % kind)
        times("%s, six seconds of blinking" % kind, 1)
    end()


def look(kind, f):
    show_tasks()
    edit(f)
    d = holder()
    least = task_view().minimumSizeHint().width() + d.width() - task_view().width()
    drag_to(least, least - 60)
    settle(1)
    if overlaid():
        # its frame counts a few px more than the panel's own least width
        check("%s: precondition, the overlay goes to the panel's least width" % kind,
              0 <= d.width() - least <= 6, (d.width(), least))
        least = d.width()
    before = None
    for more in (0, 20, 40, 60):
        if more:
            drag_to(least + more)
            settle(0.8)
        tag = "%s, %d above its least width" % (kind, more)
        check("%s: precondition, it is as wide as it was dragged" % tag,
              abs(d.width() - least - more) <= 2, (d.width(), least + more))
        items = cut()
        room = task_area().viewport().width()
        note("INFO %s: dock %d, page %d, cut: %s" % (tag, d.width(), room, told(items)))
        picture("%s-least-%d" % (kind, more))
        check("%s: the page is no wider than its room" % tag, page().width() <= room,
              (page().width(), room))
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
        check("the %s look is applied" % KIND, FreeCADGui.applyTheme(KIND))
        settle(2.5)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(2)
        doc, body, box, sk = make()
        features = {kind: feature(doc, body, box, sk, kind)
                    for kind in ("Pad", "Pocket", "Hole", "Fillet")}
        for kind, f in features.items():
            look(kind, f)
        FreeCAD.setLogLevel("TaskView", "Log")
        lines = MeasureLines()
        FreeCAD.Console.AttachObserver(lines)
        for kind in ("Pad", "Hole"):
            how_often(kind, features[kind])
        FreeCAD.Console.DetachObserver(lines)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCADGui.getDocument(name).resetEdit()
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
