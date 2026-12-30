"""The transaction panel says which objects each step touched and in which view it was
made (register 649).

The user, verbatim: "I opened transaction panel to look for information, which is not
very helpful. Tell me if I am using it wrong. There is almost no way to find out which
object(s)/viewprovider(s) is (are) involved in each transaction step." The rows had no
object at all; an op's container read "obj:<id> <name>"; the filter, whose placeholder
says "Filter by object, ...", matched only the row's own columns.

An unsaved document, view changes logged as steps (ViewObjectTransaction), with: a box
labelled Plate and a cylinder labelled Shaft made in one step; the plate made taller;
the plate's lines made wider (a view property alone); five cubes made in one step; a step made with the 3D view the
active one, one with a drawing page's the active one, and the page then deleted.
Claims:
  1. an Objects column beside Name: the plate's step lists "Plate (Box)"; the first step
     both; the recolour "Plate (Box) (view)"; the five cubes' step three and "+2", all
     five in its tooltip;
  2. a View column: the step made in the 3D view says "3D view", the one in the page's
     view the page's label, and once the page is deleted "a deleted page";
  3. the filter finds a row by an object it names that its column does not show (the
     fifth cube's label), and by an internal name (Cylinder) whose label differs;
  4. the Container of the height op reads "Plate (Box)";
  5. "Selected objects" on: with Shaft selected only the rows naming it show; with the
     plate selected the plate's rows; off, every row again;
  6. the operations are a tree by owner (the user: "use a tree to show the transaction
     content to group the owner object or view"): the plate's step one node, "Plate
     (Box) -- 2 changes" (its height, and the shape its recompute made), its Height op
     in the group "Properties" under it; the recolour's op in a group "Display (view
     properties)" (the line width); the Container column gone; two rows chosen,
     one tree over both; a click on an owner's node selects the object; a tree of five
     owners open, one of six closed;
  7. every list's columns can be sized by the user (the user: "Why I cannot resize the
     container column"; a Stretch section cannot be dragged): the column of each of the
     panel's six lists that used to stretch -- rows' Name, operations' Property,
     versions' Comment, kept's Object, a version's changes' Object, its entries'
     Entry -- is Interactive and takes a width set on it; and a width the user set on
     the rows' Name is kept when the list fills again;
  10. an object a row made or deleted is one line in the operations tree, closed: "Made
     Plate (Box) (N properties ...)", "Deleted Shaft (Cylinder): N properties and M view
     properties kept" -- the content the log keeps of it under that line, the make or
     the remove not listed again; the delete's tip says "Deleted Shaft (Cylinder)" and
     nothing of its kept display;
  12. a row of 300 objects: its Objects tip lists 20, each line at most 80 long, then
     "... and 280 more" (21 lines); its Name tip lists 20 of those it made, each clipped,
     and counts the rest (the user: the tip had no limit and ran past the screen);
  8. the Name's tooltip says the step in words (the user: "make it use human readable
     words to describe the operations"), not its script: the taller plate's
     name alone -- whose step it was and in which view stand below it --
     "Changed Plate (Box): Height 10 mm -> 20 mm" and "and the recompute of" its shape;
     the first step "Made Plate (Box), Shaft (Cylinder)"; the recolour "Display of Plate (Box): Line Width 2 -> 4".
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "TxnObjects"
DOCGROUP = "User parameter:BaseApp/Preferences/Document"
state = {"done": False}
STATE3D = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def mw():
    return FreeCADGui.getMainWindow()


def panel():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            return d, w
    return None, None


def titles(tree):
    m = tree.model()
    return [m.headerData(c, QtCore.Qt.Horizontal) for c in range(m.columnCount())]


def tree_with(log, column, text):
    # the panel's lists are views over models (registers 343 and 649 item 11)
    for t in log.findChildren(QtWidgets.QTreeView):
        if t.model() is not None:
            h = titles(t)
            if len(h) > column and h[column] == text:
                return t
    return None


def column_of(tree, title):
    h = titles(tree)
    return h.index(title) if title in h else -1


class Node:
    """A row of a list or tree over a model, read as the user sees it"""

    def __init__(self, view, index):
        self.view = view
        self.pindex = QtCore.QPersistentModelIndex(index)

    def ix(self, c=0):
        i = QtCore.QModelIndex(self.pindex)
        return i.sibling(i.row(), c)

    def text(self, c):
        v = self.ix(c).data(QtCore.Qt.DisplayRole)
        return "" if v is None else str(v)

    def toolTip(self, c):
        v = self.ix(c).data(QtCore.Qt.ToolTipRole)
        return "" if v is None else str(v)

    def childCount(self):
        m = self.view.model()
        while m.canFetchMore(self.ix()):
            m.fetchMore(self.ix())
        return m.rowCount(self.ix())

    def child(self, k):
        return Node(self.view, self.view.model().index(k, 0, self.ix()))

    def isExpanded(self):
        return self.view.isExpanded(self.ix())

    def rect(self):
        # by a column shown: the list hides its first, the graph's
        c = next((c for c in range(self.view.model().columnCount())
                  if not self.view.isColumnHidden(c)), 0)
        return self.view.visualRect(self.ix(c))

    def select(self):
        self.view.selectionModel().select(
            self.ix(), QtCore.QItemSelectionModel.Select | QtCore.QItemSelectionModel.Rows)

    def setCurrent(self):
        self.view.setCurrentIndex(self.ix())


def top_nodes(view):
    m = view.model()
    while m.canFetchMore(QtCore.QModelIndex()):
        m.fetchMore(QtCore.QModelIndex())
    return [Node(view, m.index(i, 0)) for i in range(m.rowCount())]


def walk(node):
    """every node under `node`, depth first, loading what is not loaded"""
    out = []
    for k in range(node.childCount()):
        c = node.child(k)
        out.append(c)
        out += walk(c)
    return out


def settle(log, wait=0.3):
    # a filter text is matched by a scan from the event loop (register 343)
    pump(wait)
    end = time.time() + 10
    while time.time() < end and any(
            t.model() is not None and t.model().property("scanning")
            for t in log.findChildren(QtWidgets.QTreeView)):
        pump(0.1)


def step(doc, name, fn):
    doc.openTransaction(name)
    fn()
    doc.recompute()
    doc.commitTransaction()


class Doer(QtCore.QObject):
    """runs `fn` inside a key press the widget gets: a step it makes is the
    view's, as one a user makes there is (docs/MultiViewEdit.md sec 12.9)"""

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.KeyPress and ev.key() == QtCore.Qt.Key_F35:
            self.fn()
            return True
        return False


def in_view(widget, fn):
    doer = Doer(fn)
    widget.installEventFilter(doer)
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key_F35)
    widget.removeEventFilter(doer)
    pump(0.3)


def rows_named(tree, name):
    return [n for n in top_nodes(tree) if n.text(4) == name]


def shown_names(tree):
    # the rows a filter leaves are those the model has (register 343)
    return sorted(n.text(4) for n in top_nodes(tree))


def run():
    try:
        FreeCAD.ParamGet(DOCGROUP).SetBool("ViewObjectTransaction", True)
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        gdoc = FreeCADGui.getDocument(DOC)
        pump(0.5)
        STATE3D["window"] = mw().findChild(QtWidgets.QMdiArea).activeSubWindow()
        made = {}

        def make():
            box = doc.addObject("Part::Box", "Box")
            box.Label = "Plate"
            cyl = doc.addObject("Part::Cylinder", "Cylinder")
            cyl.Label = "Shaft"
            made.update(box=box, cyl=cyl)

        step(doc, "Make", make)
        box, cyl = made["box"], made["cyl"]
        step(doc, "Taller plate", lambda: setattr(box, "Height", 20))
        # a view property alone (a Part box's ShapeColor is the object's too)
        step(doc, "Recolour plate", lambda: setattr(box.ViewObject, "LineWidth", 4.0))

        def cubes():
            for i in range(5):
                c = doc.addObject("Part::Box", "Cube")
                c.Label = "Cube number %s" % "ABCDE"[i]

        step(doc, "Five cubes", cubes)

        def cones():
            for i in range(6):
                doc.addObject("Part::Cone", "Cone")

        step(doc, "Six cones", cones)

        def many():
            for i in range(300):
                o = doc.addObject("App::FeaturePython", "Item")
                o.Label = ("Item %03d of three hundred, a label long enough to be clipped in "
                           "the tooltip at eighty characters" % i)

        step(doc, "Three hundred", many)

        def taller(prefix, n):
            def fn():
                for o in doc.Objects:
                    if o.Name.startswith(prefix):
                        o.Height = o.Height.Value + 1
            return fn

        # changes to five and to six objects made before: the trees' open and closed
        step(doc, "Five cubes taller", taller("Cube", 5))
        step(doc, "Six cones taller", taller("Cone", 6))
        # a step made with the 3D view the active one
        mdi = mw().findChild(QtWidgets.QMdiArea)
        # the document's 3D view, active since it was made (the first
        # window may be another: a start page)
        view3d = STATE3D["window"]
        note("INFO the 3D view's window: %s" % view3d.widget().metaObject().className())
        mdi.setActiveSubWindow(view3d)
        pump(0.3)
        in_view(view3d.widget(), lambda: step(doc, "In the 3D view",
                                               lambda: setattr(box, "Width", 12)))
        # one made with a drawing page's view the active one
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                     "A4_LandscapeTD.svg")
        page.Template = tmpl
        page.Label = "Sheet One"
        doc.recompute()
        page.ViewObject.show()
        pump(1.5)
        note("INFO the active view: %s" % (mdi.activeSubWindow().windowTitle()
                                          if mdi.activeSubWindow() else None))
        sub = mdi.activeSubWindow()
        in_view(sub.widget(), lambda: step(doc, "In the page", lambda: setattr(box, "Length", 14)))

        dock, log = panel()
        if not check("the transaction panel is there", log is not None):
            return
        dock.show()
        dock.setFloating(True)
        dock.resize(1400, 700)
        pump(1.0)
        rows = tree_with(log, 1, "Seq")
        ops = tree_with(log, 1, "Op")
        if not check("its rows and ops are there", None not in (rows, ops)):
            return
        end = time.time() + 20
        while time.time() < end and not rows_named(rows, "In the page"):
            pump(0.2)
        objc = column_of(rows, "Objects")
        viewc = column_of(rows, "View")

        # 1. the Objects column
        def cell(name, c):
            found = rows_named(rows, name)
            return found[0].text(c) if found and c >= 0 else None

        check("1. an Objects column", objc >= 0, titles(rows))
        header = rows.header()
        check("1. shown beside Name", objc >= 0
              and header.visualIndex(objc) == header.visualIndex(4) + 1,
              objc >= 0 and (header.visualIndex(objc), header.visualIndex(4)))
        check("1. the taller plate's step lists Plate (Box)",
              cell("Taller plate", objc) == "Plate (Box)", cell("Taller plate", objc))
        check("1. the first step lists both", cell("Make", objc) == "Plate (Box), Shaft (Cylinder)",
              cell("Make", objc))
        check("1. the recolour lists the plate's view provider",
              cell("Recolour plate", objc) == "Plate (Box) (view)", cell("Recolour plate", objc))
        five = rows_named(rows, "Five cubes")
        text = five[0].text(objc) if five and objc >= 0 else ""
        tip = five[0].toolTip(objc) if five and objc >= 0 else ""
        check("1. the five cubes' step lists three and counts the rest",
              text.count("Cube number") == 3 and text.endswith(", +2"), text)
        check("1. all five in its tooltip", tip.count("Cube number") == 5, tip)

        # 12. a row of hundreds of objects: its tips bounded
        many_row = rows_named(rows, "Three hundred")
        tip_objects = many_row[0].toolTip(objc).split("\n") if many_row and objc >= 0 else []
        note("INFO the 300 objects' tip: %d lines, last %r" % (
            len(tip_objects), tip_objects[-1] if tip_objects else None))
        check("12. the Objects tip of a row of 300: 21 lines ending '... and 280 more'",
              len(tip_objects) == 21 and tip_objects[-1] == "... and 280 more",
              (len(tip_objects), tip_objects[-1:] if tip_objects else None))
        check("12. ... each line at most 80 long", tip_objects
              and max(len(x) for x in tip_objects) <= 80,
              max(len(x) for x in tip_objects) if tip_objects else None)

        # 2. the View column
        check("2. a View column", viewc >= 0)
        for name in ("In the 3D view", "In the page"):
            found = rows_named(rows, name)
            note("INFO %s: View %r, stored %r" % (name, found[0].text(viewc) if found else None,
                                                   found[0].toolTip(viewc) if found else None))
        check("2. the step made in the 3D view says so",
              cell("In the 3D view", viewc) == "3D view", cell("In the 3D view", viewc))
        check("2. the step made in the page's view names the page",
              cell("In the page", viewc) == "Sheet One", cell("In the page", viewc))

        # 3. the filter
        flt = log.findChild(QtWidgets.QLineEdit)
        flt.setText("Cube number E")
        settle(log)
        check("3. the filter finds a row by an object its column does not show",
              shown_names(rows) == ["Five cubes", "Five cubes taller"], shown_names(rows))
        flt.setText("Cylinder")
        settle(log)
        check("3. and by an internal name whose label differs", "Make" in shown_names(rows)
              and "Taller plate" not in shown_names(rows), shown_names(rows))
        flt.setText("")
        settle(log)

        # 4. the Container
        taller = rows_named(rows, "Taller plate")
        container = None
        if taller:
            taller[0].setCurrent()
            pump(0.5)
            for n in top_nodes(ops):
                for c in [n] + walk(n):
                    if c.text(3) == "Height":
                        container = c.text(2)
        check("4. the height op's container reads Plate (Box)", container == "Plate (Box)",
              container)

        # 6. the tree by owner
        def tops():
            return top_nodes(ops)

        def choose(*names):
            rows.clearSelection()
            for n in names:
                for r in rows_named(rows, n):
                    r.select()
            pump(0.6)

        choose("Taller plate")
        t = tops()
        check("6. the taller plate's step: one owner, Plate (Box), its height and the shape "
              "the recompute made", [x.text(0) for x in t] == ["Plate (Box) -- 2 changes"],
              [x.text(0) for x in t])
        sub = [t[0].child(k) for k in range(t[0].childCount())] if t else []
        check("6. its Height op in the group of its own properties", len(t) == 1
              and [x.text(0) for x in sub] == ["Properties -- 2 changes"]
              and "Height" in [x.text(3) for x in walk(sub[0])],
              ([x.text(0) for x in sub], t and [x.text(3) for x in walk(t[0])]))
        check("6. the Container column gone", ops.isColumnHidden(2))
        choose("Recolour plate")
        t = tops()
        sub = [t[0].child(k) for k in range(t[0].childCount())] if t else []
        check("6. the recolour's op in the group of the plate's display",
              [x.text(0) for x in t] == ["Plate (Box) -- 1 change"]
              and [x.text(0) for x in sub] == ["Display (view properties) -- 1 change"]
              and [x.text(3) for x in walk(sub[0])] == ["LineWidth"],
              ([x.text(0) for x in t], [x.text(0) for x in sub]))
        choose("Make", "Taller plate")
        t = tops()
        plate = [x for x in t if "Plate (Box)" in x.text(0)]
        props = [x.text(3) for x in walk(plate[0])] if plate else []
        check("6. two rows chosen: one tree over both, the plate's ops of both under it",
              len(t) == 2 and plate and "Height" in props and "Label" in props,
              ([x.text(0) for x in t], props))
        shaft = [x for x in t if "Shaft (Cylinder)" in x.text(0)]
        if shaft:
            FreeCADGui.Selection.clearSelection()
            shaft[0].setCurrent()
            pump(0.4)
        picked = [o.Name for o in FreeCADGui.Selection.getSelection(DOC)]
        check("6. a click on an owner's node selects the object", picked == [cyl.Name], picked)
        FreeCADGui.Selection.clearSelection()
        choose("Five cubes taller")
        check("6. a tree of five owners open", len(tops()) == 5
              and all(x.isExpanded() for x in tops()), len(tops()))
        choose("Six cones taller")
        check("6. one of six closed", len(tops()) == 6
              and not any(x.isExpanded() for x in tops()), len(tops()))
        # 10. made in the row: one line, closed
        choose("Make")
        t = tops()
        made = [x for x in t if x.text(0).startswith("Made Plate (Box) (")]
        note("INFO the make's lines: %s" % [x.text(0) for x in t])
        check("10. an object the row made: one line, 'Made Plate (Box) (N properties ...)'",
              bool(made), [x.text(0) for x in t])
        check("10. ... closed, its properties under it", bool(made) and not made[0].isExpanded()
              and made[0].childCount() > 0 and not any(
                  x.text(1) == "create" for x in walk(made[0])),
              made and (made[0].isExpanded(), made[0].childCount()))
        rows.clearSelection()

        # 7. user-sized columns
        Interactive = QtWidgets.QHeaderView.ResizeMode.Interactive
        for title, first, col in (("rows' Name", "Seq", 4), ("operations' Property", "Op", 3),
                                  ("versions' Comment", "Kind", 3), ("kept's Object", "Object", 1),
                                  ("changes' Object", "Property", 0),
                                  ("entries' Entry", "Stored as", 0)):
            tree = tree_with(log, 1, first)
            if not check("7. the list of the %s is there" % title, tree is not None):
                continue
            header = tree.header()
            mode = header.sectionResizeMode(col)
            before = header.sectionSize(col)
            header.resizeSection(col, before + 37)
            pump(0.2)
            after = header.sectionSize(col)
            check("7. the %s column can be sized by the user" % title,
                  mode == Interactive and after == before + 37, (mode, before, after))
        names = rows.header().sectionSize(4)
        step(doc, "One more", lambda: setattr(box, "Height", 21))
        pump(1.5)
        check("7. the width set on the rows' Name kept when the list fills again",
              rows.header().sectionSize(4) == names, (names, rows.header().sectionSize(4)))

        # 8. the Name's tooltip in words
        def tip(name):
            found = rows_named(rows, name)
            if not found:
                return ""
            r = found[0].rect()
            nx = rows.header().sectionViewportPosition(4) + 5
            pos = QtCore.QPoint(nx, r.center().y())
            ev = QtGui.QHelpEvent(QtCore.QEvent.ToolTip, pos, rows.viewport().mapToGlobal(pos))
            QtWidgets.QApplication.sendEvent(rows.viewport(), ev)
            pump(0.3)
            text = QtWidgets.QToolTip.text()
            QtWidgets.QToolTip.hideText()
            return text

        rows.scrollToTop()
        t = tip("Taller plate")
        note("INFO the taller plate's tip: %s" % t.replace("\n", " / "))
        # the user: whose step and in which view are in the text below already
        check("8. the taller plate's tip: its first line is its name alone",
              t.splitlines()[:1] == ["Taller plate"], t)
        for name in ("In the 3D view", "In the page"):
            t = tip(name)
            check("8. a step made in a view, '%s': its first line is its name alone" % name,
                  t.splitlines()[:1] == [name], t)
        t = tip("Taller plate")
        check("8. what it changed, before and after",
              "Changed Plate (Box): Height 10 mm -> 20 mm" in t, t)
        check("8. and its recompute in one line", "and the recompute of" in t, t)
        t = tip("Make")
        check("8. the first step: the objects it made", "Made Plate (Box), Shaft (Cylinder)" in t,
              t)
        t = tip("Recolour plate")
        check("8. the recolour: the plate's display",
              "Display of Plate (Box): Line Width 2 -> 4" in t, t)
        rows.scrollToTop()
        t = tip("Three hundred")
        note("INFO the 300 objects' Name tip: %d lines" % len(t.split("\n")))
        # the row's fields come after, the Objects one of them (register 1301)
        t = t.split("\nObjects: ")[0]
        check("12. the Name tip of a row of 300: 20 of the objects it made, then '... and 280 "
              "more'", len(re.findall(r"Item\s+\d{3}\s", t)) == 20 and "... and 280 more" in t,
              (len(re.findall(r"Item\s+\d{3}\s", t)), t[-120:]))

        # 5. the selection toggle
        only = log.findChild(QtWidgets.QCheckBox, "TransactionOnlySelection")
        if check("5. a 'Selected objects' box", only is not None):
            only.setChecked(True)
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(DOC, cyl.Name)
            settle(log, 0.5)
            check("5. Shaft selected: only the rows naming it", shown_names(rows) == ["Make"],
                  shown_names(rows))
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(DOC, box.Name)
            pump(0.5)
            want = sorted(["Make", "Taller plate", "Recolour plate", "In the 3D view",
                           "In the page", "One more"])
            check("5. the plate selected: the plate's rows", shown_names(rows) == want,
                  shown_names(rows))
            only.setChecked(False)
            pump(0.3)
            check("5. off: every row again", "Five cubes" in shown_names(rows),
                  shown_names(rows))
            FreeCADGui.Selection.clearSelection()

        # 2 again: the page deleted
        def delete_page():
            doc.removeObject("Page")
            # the page may take its template with it
            if doc.getObject("Template"):
                doc.removeObject("Template")

        step(doc, "Delete the page", delete_page)
        # the rows are named again when an object is deleted
        pump(1.5)

        # 10. deleted in the row: one line, closed, its kept content under it
        step(doc, "Delete the shaft", lambda: doc.removeObject(cyl.Name))
        pump(1.5)
        choose("Delete the shaft")
        t = tops()
        gone = [x for x in t if x.text(0).startswith("Deleted Shaft (Cylinder): ")]
        note("INFO the delete's lines: %s" % [x.text(0) for x in t])
        check("10. an object the row deleted: one line, 'Deleted Shaft (Cylinder): N "
              "properties and M view properties kept'",
              bool(gone) and gone[0].text(0).endswith(" kept")
              and "view propert" in gone[0].text(0), [x.text(0) for x in t])
        kids = []
        if gone:
            closed = not gone[0].isExpanded()
            kids = [c.text(1) for c in walk(gone[0])]
        check("10. ... closed, the remove not listed again under it",
              bool(gone) and closed and "remove" not in kids,
              gone and (closed, sorted(set(kids))))
        t = tip("Delete the shaft")
        note("INFO the delete's tip: %s" % t.replace("\n", " / "))
        check("10. its tip: 'Deleted Shaft (Cylinder)', no line of its kept display",
              "Deleted Shaft (Cylinder)" in t and "Display of" not in t, t)
        check("2. once the page is deleted, its step says so",
              cell("In the page", viewc) == "a deleted page", cell("In the page", viewc))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
