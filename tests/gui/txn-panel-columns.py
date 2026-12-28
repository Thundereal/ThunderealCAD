"""The transaction panel's list shows the columns the user chose, as wide and in the
order they left them, and the Name's tooltip has them all (register 1301).

The user: "I think we don't need dedicated columns for quite a few fields. maybe we
should make the column togglable and only show essential ones by default", "off 'Kind'
also", "let's put all the column info in the 'Name' tooltip so user can glance it
without needing to scroll", "also remember the column width in settings", "also remember
the column order, since it can be dragged to reorder by user".

A document with a box made, made longer in a step "Pad", that undone, redone and undone.
Claims:
  1. at first the list shows Name, Objects and Time, in this order, and nothing else;
  2. the header's menu has Objects, Time, Kind, View, Author, Seq and Branch, each
     ticked as it is, and "Reset columns"; no Parent, Merged, Inverts or Origin; one
     chosen is shown and in the settings, chosen again it goes;
  3. a width and an order the user sets are in the settings, by the columns' names;
  4. the settings read again -- a restart -- give the same list; a name they have that
     no column has is passed over, and a column they do not name stands where and as it
     is at first;
  5. "Reset columns" brings back all three, and the settings are empty;
  6. an undo and a redo read "Undo Pad" and "Redo Pad"; the log has "Pad";
  7. the Name's tooltip has a line for each field with a value: the kind, the author,
     the time, the row, the branch, the parent and the row it inverts, with their names;
     none for what has none;
  8. the filter finds a kind only while the Kind is shown, and a name and an object
     always.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PARAMS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/TransactionLogView")
SETTINGS = ("ColumnsShown", "ColumnWidths", "ColumnOrder")
AT_FIRST = ["Name", "Objects", "Time"]

# One handle for the run, a flush per line (register 411)
_result = None


def note(msg):
    global _result
    if _result is None:
        _result = open(RESULT, "a", encoding="utf-8")
    _result.write(str(msg) + "\n")
    _result.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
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


def titles(view):
    m = view.model()
    return [str(m.headerData(c, QtCore.Qt.Horizontal)) for c in range(m.columnCount())]


def the_list(log):
    """The list of transactions, not the graph's view of the same rows"""
    for v in log.findChildren(QtWidgets.QTreeView):
        if v.model() is None:
            continue
        heads = titles(v)
        if "Objects" in heads and "Time" in heads and not v.isColumnHidden(heads.index("Name")):
            return v
    return None


def columns(view):
    """The columns shown, left to right"""
    header, heads = view.header(), titles(view)
    order = [header.logicalIndex(i) for i in range(header.count())]
    return [heads[c] for c in order if not header.isSectionHidden(c)]


def settings():
    return [PARAMS.GetString(name, "") for name in SETTINGS]


def menu(view, choose=None):
    """The header's menu: its entries and whether each is ticked; `choose` taken"""
    seen = {}

    def answer():
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QMenu) and w.isVisible():
                seen["entries"] = [(a.text().replace("&", ""), a.isChecked()) for a in w.actions()
                                   if a.text()]
                for a in w.actions():
                    if choose and a.text().replace("&", "") == choose:
                        w.setActiveAction(a)
                        QtTest.QTest.keyClick(w, QtCore.Qt.Key_Return)
                        return
                w.close()
                return
        QtCore.QTimer.singleShot(100, answer)

    QtCore.QTimer.singleShot(300, answer)
    view.header().customContextMenuRequested.emit(QtCore.QPoint(5, 5))
    pump(0.5)
    return seen.get("entries", [])


def names(view):
    m = view.model()
    at = titles(view).index("Name")
    return [m.index(r, at).data() for r in range(m.rowCount())]


def tip(view, row):
    QtWidgets.QToolTip.hideText()
    pump(0.4)
    index = view.model().index(row, titles(view).index("Name"))
    view.scrollTo(index)
    rect, port = view.visualRect(index), view.viewport()
    at = QtCore.QPoint(rect.left() + 5, rect.center().y())
    QtWidgets.QApplication.sendEvent(
        port, QtGui.QHelpEvent(QtCore.QEvent.ToolTip, at, port.mapToGlobal(at)))
    pump(0.3)
    doc = QtGui.QTextDocument()
    doc.setHtml(QtWidgets.QToolTip.text().replace("\n", "<br>"))
    QtWidgets.QToolTip.hideText()
    return [line.strip() for line in doc.toPlainText().splitlines() if line.strip()]


def fields(lines):
    return dict(line.split(": ", 1) for line in lines
                if line.split(": ", 1)[0] in ("Kind", "View", "Author", "Seq", "Branch", "Objects",
                                              "Time", "Parent", "Inverts", "Merged", "Origin"))


def settle(view, wait=0.4):
    pump(wait)
    for _ in range(50):
        if not view.model().property("scanning"):
            return
        pump(0.1)


def run():
    try:
        for name in SETTINGS:
            PARAMS.RemString(name)
        dock, log = panel()
        dock.show()
        dock.raise_()
        dock.setFloating(True)
        dock.resize(1300, 700)
        doc = FreeCAD.newDocument("Columns")
        doc.UndoMode = 1
        doc.openTransaction("Make")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        doc.openTransaction("Pad")
        box.Length = 25
        doc.recompute()
        doc.commitTransaction()
        doc.undo()
        doc.redo()
        doc.undo()
        pump(1.5)
        view = the_list(log)
        if not check("the list is there", view is not None):
            return
        header, heads = view.header(), titles(view)

        check("1. at first: Name, Objects, Time", columns(view) == AT_FIRST, columns(view))
        entries = menu(view)
        check("2. the header's menu", entries == [
            ("Objects", True), ("Time", True), ("Kind", False), ("View", False),
            ("Author", False), ("Seq", False), ("Branch", False), ("Reset columns", False)],
            entries)
        menu(view, "Kind")
        check("2. the Kind chosen: shown, after the Time", columns(view) == AT_FIRST + ["Kind"],
              columns(view))
        check("2. and in the settings", "Kind" in settings()[0].split(","), settings())
        check("2. ticked now", ("Kind", True) in menu(view))
        menu(view, "Time")
        check("2. the Time chosen: gone", columns(view) == ["Name", "Objects", "Kind"],
              columns(view))

        # 3. as a drag of the user's does
        header.resizeSection(heads.index("Objects"), 217)
        header.moveSection(header.visualIndex(heads.index("Kind")),
                           header.visualIndex(heads.index("Name")))
        pump(0.8)
        left = columns(view), header.sectionSize(heads.index("Objects"))
        kept = settings()
        note("INFO the settings: %s" % kept)
        check("3. the width is in the settings, by name", "Objects=217" in kept[1].split(","),
              kept[1])
        order = kept[2].split(",")
        check("3. the order is in the settings, by name",
              order[:3] == ["Kind", "Name", "Objects"], kept[2])

        # 5., and then 4.: the same settings read by a list that is as at first
        menu(view, "Reset columns")
        check("5. reset: the columns as at first", columns(view) == AT_FIRST, columns(view))
        check("5. and nothing left in the settings", settings() == ["", "", ""], settings())
        for name, value in zip(SETTINGS, kept):
            PARAMS.SetString(name, value)
        pump(0.5)
        check("4. the settings read again: the same list",
              (columns(view), header.sectionSize(heads.index("Objects"))) == left,
              (columns(view), header.sectionSize(heads.index("Objects")), left))
        check("4. and unchanged by it", settings() == kept, settings())
        PARAMS.SetString("ColumnsShown", "Gone,Seq,-Objects")
        PARAMS.SetString("ColumnWidths", "Gone=50,Name=301")
        PARAMS.SetString("ColumnOrder", "Seq,Gone,Time")
        pump(0.5)
        check("4. a name no column has is passed over; one not named is at its place",
              columns(view) == ["Name", "Seq", "Time"], columns(view))
        check("4. the width of the one named", header.sectionSize(heads.index("Name")) == 301,
              header.sectionSize(heads.index("Name")))
        menu(view, "Reset columns")

        # 6. and 7.
        shown = names(view)
        logged = [r["name"] for r in doc.getTransactionLog()]
        check("6. the undo and the redo say so", "Undo Pad" in shown and "Redo Pad" in shown, shown)
        check("6. the log has the step's name", logged.count("Pad") >= 4
              and not any(n.startswith(("Undo", "Redo")) for n in logged), logged)
        log_rows = {r["seq"]: r for r in doc.getTransactionLog()}
        m, seq_at = view.model(), heads.index("Seq")
        undo = shown.index("Undo Pad")
        row = log_rows[int(m.index(undo, seq_at).data())]
        lines = tip(view, undo)
        note("INFO the undo's tip: %s" % lines)
        has = fields(lines)
        check("7. the undo's tip: its name first", lines and lines[0].startswith("Undo Pad"),
              lines[:1])
        check("7. its kind, its row and its branch", has.get("Kind") == "undo"
              and has.get("Seq") == str(row["seq"]) and has.get("Branch") == "main", has)
        check("7. its author and its time", bool(has.get("Author")) and bool(has.get("Time")), has)
        check("7. its objects", has.get("Objects") == "Box", has.get("Objects"))
        check("7. the row it inverts, named as the list names it",
              has.get("Inverts") == "%d ('Redo Pad')" % row["inverts"], has.get("Inverts"))
        named = {int(m.index(r, seq_at).data()): n for r, n in enumerate(shown)}
        check("7. its parent, the same", has.get("Parent") == "%d ('%s')" % (
            row["parent"], named.get(row["parent"])), (has.get("Parent"), named))
        check("7. no line for what has no value", "Merged" not in has, has)

        # 8.
        box_ = next(e for e in log.findChildren(QtWidgets.QLineEdit)
                    if e.placeholderText().startswith("Filter by"))
        # a step's script may have the word too: more rows with the Kind, not none without
        for text, found in (("user", None), ("Undo Pad", 2)):
            box_.setText(text)
            settle(view)
            without = names(view)
            menu(view, "Kind")
            settle(view)
            with_kind = names(view)
            menu(view, "Kind")
            settle(view)
            if found is None:
                check("8. '%s', a kind: more rows with the Kind shown" % text,
                      len(with_kind) > len(without), (without, with_kind))
            else:
                check("8. '%s', a name: the same either way" % text,
                      len(without) == len(with_kind) == found, (without, with_kind))
        box_.setText("Box")
        settle(view)
        check("8. an object is found always", view.model().rowCount() >= 5, names(view))
        box_.clear()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
    for name in SETTINGS:
        PARAMS.RemString(name)
    for each in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(each)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
