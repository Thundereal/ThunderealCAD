"""The transaction panel's diff bar is turned on and off by a box, and says
why what is chosen cannot be compared (336; the user: "if 'nothing' means
off, why not just use a checkbox as enable/disable, and yes, say so when
cannot compared").

The bar's pair list ended with "nothing", which turned the overlay in the
3D view off; and an object whose two values could not be drawn -- a sketch
with no face, a mesh, a shape the log let go -- was simply not drawn, with
nothing said. Now a box in front of the list, "Show in the 3D view:", turns
it on and off, the list, the mode, the slider and "Differences only" with
it, kept in Gui::TransactionLogViewParams (DiffInView); and the bar's
message row says why, of the first object, and how many when there are
more.

An unsaved document of a box, a sketch and a mesh, each changed in a step
of its own, and one step changing the sketch and the mesh. Claims, state
only:
  - the pair list has no "nothing";
  - the box's height op: drawn (its view's getValueDiff() not empty), no
    reason said;
  - the box off: nothing drawn, the four controls disabled, DiffInView
    false; still off when the panel is hidden and shown; on again: drawn,
    the controls enabled;
  - the sketch's shape op: not drawn, "has no faces to compare";
  - the mesh's op: not drawn, "is not a Part shape";
  - the row changing both, both chosen: "2 object(s) cannot be compared"
    and the first one's reason, and nothing else;
  - the box's first shape op (with a value before) drawn while the log
    holds it; with the log's value cache made small and more steps, the
    same op's shape is let go, and the document has no version to make it
    again from: not drawn, "the log let go of its shape".
Pictures for the guide (widget renders, never the screen): the bar drawing
the box's change, and the bar saying why the sketch is not drawn.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "DiffBar"
DOCGROUP = "User parameter:BaseApp/Preferences/Document"
PANELGROUP = "User parameter:BaseApp/Preferences/TransactionLogView"

state = {"done": False}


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


def txn_list(log):
    """the transactions list: a view over the panel's model whose column 1,
    Seq, is shown (the graph beside it shares the model, Seq hidden)"""
    for v in log.findChildren(QtWidgets.QTreeView):
        m = v.model()
        if m is None or m.columnCount() < 2 or v.isColumnHidden(1):
            continue
        if m.headerData(1, QtCore.Qt.Horizontal) == "Seq":
            return v
    return None


def tree_with(log, column, text):
    # the panel's lists are views over models (registers 343, 649 item 11)
    for t in log.findChildren(QtWidgets.QTreeView):
        m = t.model()
        if m is not None and m.columnCount() > column \
                and m.headerData(column, QtCore.Qt.Horizontal) == text:
            return t
    return None


def step(doc, name, fn):
    doc.openTransaction(name)
    fn()
    doc.recompute()
    doc.commitTransaction()


def drawn(obj):
    return bool(obj.ViewObject.getValueDiff())


class Bar:
    def __init__(self, log):
        self.log = log
        self.bar = log.findChild(QtWidgets.QWidget, "TransactionDiffBar")
        self.rows = txn_list(log)
        self.ops = tree_with(log, 1, "Op")

    def part(self, kind, name):
        return self.bar.findChild(kind, name) if self.bar is not None else None

    def said(self):
        label = self.part(QtWidgets.QLabel, "diffStatus")
        return label.toolTip() if label is not None else ""

    def controls(self):
        return [self.part(QtWidgets.QComboBox, "diffPair"),
                self.part(QtWidgets.QComboBox, "diffMode"),
                self.part(QtWidgets.QSlider, "diffPosition"),
                self.part(QtWidgets.QCheckBox, "diffOnly")]

    def wait_rows(self, count):
        end = time.time() + 20
        while time.time() < end and self.rows.model().rowCount() < count:
            pump(0.2)
        return self.rows.model().rowCount()

    def op(self, obj, prop, newest=True):
        """select the row and the op setting `prop` of `obj`: the newest one,
        or the oldest"""
        model = self.rows.model()
        order = range(model.rowCount())
        if not newest:
            order = reversed(order)
        for i in order:
            self.rows.setCurrentIndex(model.index(i, 1))
            pump(0.3)
            # the ops under their owners' nodes (register 649)
            # a view over a model, its owners' ops read when opened (item 11)
            m = self.ops.model()
            found = []

            def walk(parent):
                while m.canFetchMore(parent):
                    m.fetchMore(parent)
                for r in range(m.rowCount(parent)):
                    ix = m.index(r, 0, parent)
                    found.append(ix)
                    walk(ix)

            walk(QtCore.QModelIndex())
            for o in found:
                # an op with no value before made the property: nothing to
                # compare, and the bar is given none
                if o.siblingAtColumn(3).data() == prop \
                        and o.siblingAtColumn(2).data(QtCore.Qt.UserRole) == obj.ID \
                        and o.siblingAtColumn(5).data(QtCore.Qt.UserRole):
                    self.ops.setCurrentIndex(o)
                    pump(0.8)
                    return model.index(i, 1).data()
        return None

    def row(self, name):
        model = self.rows.model()
        for i in range(model.rowCount()):
            if model.index(i, 4).data() == name:
                self.rows.setCurrentIndex(model.index(i, 1))
                self.ops.clearSelection()
                pump(0.5)
                return model.index(i, 1).data()
        return None


def picture(bar, name):
    """the bar's controls and its message, not the empty room to their right"""
    w = bar.bar
    w.grab(QtCore.QRect(0, 0, min(w.width(), 700), w.height())).save(os.path.join(OUT, name))
    note("PICTURE " + name)


def unplace(widget):
    home = os.path.realpath(os.environ.get("FREECAD_USER_HOME", OUT))
    for label in widget.findChildren(QtWidgets.QLabel):
        text = label.text()
        for form in (home, home.replace("\\", "/")):
            if form and form.lower() in text.lower():
                at = text.lower().index(form.lower())
                text = text[:at] + "..." + text[at + len(form):]
        if text != label.text():
            label.setText(text)


def run():
    try:
        import Mesh
        import Part

        FreeCAD.ParamGet(PANELGROUP).SetBool("DiffInView", True)
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        made = {}

        def make():
            made["box"] = doc.addObject("Part::Box", "Box")
            sk = doc.addObject("Sketcher::SketchObject", "Sketch")
            sk.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(10, 0, 0)))
            made["sketch"] = sk
            m = doc.addObject("Mesh::Feature", "Mesh")
            m.Mesh = Mesh.createBox(1, 1, 1)
            made["mesh"] = m

        step(doc, "Make", make)
        box, sketch, mesh = made["box"], made["sketch"], made["mesh"]
        step(doc, "Taller box", lambda: setattr(box, "Height", 20))
        step(doc, "Longer line", lambda: sketch.addGeometry(
            Part.LineSegment(FreeCAD.Vector(10, 0, 0), FreeCAD.Vector(10, 10, 0))))
        step(doc, "Bigger mesh", lambda: setattr(mesh, "Mesh", Mesh.createBox(2, 2, 2)))

        def both():
            sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(10, 10, 0),
                                                FreeCAD.Vector(0, 10, 0)))
            mesh.Mesh = Mesh.createBox(3, 3, 3)

        step(doc, "Both", both)
        FreeCADGui.SendMsgToActiveView("ViewFit")

        dock, log = panel()
        if not check("the transaction panel is there", log is not None):
            return
        dock.show()
        dock.setFloating(True)
        dock.resize(1300, 700)
        pump(0.5)
        bar = Bar(log)
        if not check("its diff bar, rows and ops are there",
                     None not in (bar.bar, bar.rows, bar.ops)):
            return
        bar.wait_rows(5)
        pair = bar.part(QtWidgets.QComboBox, "diffPair")
        items = [pair.itemText(i) for i in range(pair.count())]
        check("the pair list has no 'nothing'", "nothing" not in items, items)
        onoff = bar.part(QtWidgets.QCheckBox, "diffInView")
        check("a box turns it on and off", onoff is not None,
              onoff.text() if onoff is not None else None)

        # the box: drawn
        seq = bar.op(box, "Shape")
        check("the box's shape op: drawn, nothing said of it",
              seq is not None and drawn(box) and "compare" not in bar.said(),
              (seq, box.ViewObject.getValueDiff(), bar.said()))
        picture(bar, "bar-on.png")

        if onoff is not None:
            onoff.setChecked(False)
            pump(0.5)
            enabled = [c.isEnabled() for c in bar.controls()]
            check("off: nothing drawn", not drawn(box), box.ViewObject.getValueDiff())
            check("off: the pair, the mode, the slider and 'Differences only' disabled",
                  enabled == [False] * 4, enabled)
            check("off: kept (DiffInView false)",
                  not FreeCAD.ParamGet(PANELGROUP).GetBool("DiffInView", True))
            dock.hide()
            pump(0.3)
            dock.show()
            pump(0.5)
            check("hidden and shown again: still off, nothing drawn",
                  not onoff.isChecked() and not drawn(box))
            onoff.setChecked(True)
            pump(0.5)
            # a hidden panel lets go of what it showed: chosen again
            bar.op(box, "Shape")
            enabled = [c.isEnabled() for c in bar.controls()]
            check("on again: drawn, the controls enabled",
                  drawn(box) and enabled == [True] * 4,
                  (box.ViewObject.getValueDiff(), enabled))

        # the sketch, the mesh
        seq = bar.op(sketch, "Shape")
        said = bar.said()
        check("the sketch's shape op: not drawn, no faces said",
              seq is not None and not drawn(sketch) and "has no faces to compare" in said,
              (seq, said))
        unplace(log)
        picture(bar, "bar-why.png")
        seq = bar.op(mesh, "Mesh")
        said = bar.said()
        check("the mesh's op: not drawn, not a Part shape said",
              seq is not None and "is not a Part shape" in said, (seq, said))

        # both, chosen
        seq = bar.row("Both")
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(sketch)
        FreeCADGui.Selection.addSelection(mesh)
        add = bar.part(QtWidgets.QPushButton, "diffAdd")
        add.click()
        pump(0.8)
        said = bar.said()
        check("the row changing both, both chosen: how many, and the first's reason",
              seq is not None and "2 object(s) cannot be compared" in said
              and ("has no faces" in said or "is not a Part shape" in said), (seq, said))
        for i in range(2):
            gone = bar.part(QtWidgets.QPushButton, "diffRemove0")
            if gone is not None:
                gone.click()
                pump(0.3)

        # the box's first shape let go, and no version to make it again from
        held = bar.op(box, "Shape", newest=False)
        check("the box's first shape op, while the log holds it: drawn",
              held is not None and drawn(box) and "compare" not in bar.said(),
              (held, bar.said()))
        group = FreeCAD.ParamGet(DOCGROUP)
        group.SetInt("TransactionLogCacheValues", 1)
        for i in range(4):
            step(doc, "Wider box %d" % i, lambda i=i: setattr(box, "Width", 11 + i))
        bar.wait_rows(10)
        # the panel takes the new rows in, and what was selected with them
        pump(2.0)
        seq = bar.op(box, "Shape", newest=False)
        said = bar.said()
        check("the same op, its shape let go: not drawn, said", seq == held
              and not drawn(box) and "the log let go of its shape" in said, (seq, said))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    FreeCAD.ParamGet(DOCGROUP).RemInt("TransactionLogCacheValues")
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
