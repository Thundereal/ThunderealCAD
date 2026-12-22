"""A transaction panel nobody looks at does not read the history (register 840).

Opening a document read its whole history into the "Transaction log" panel,
shown or not -- at the attach, and again as the restore ended: 0.2 s at the
end of the open of an 18,000-object document, for rows that were not on the
screen. A panel that is hidden now lets go of what it had and reads as it is
shown.

Two documents saved with their history in the file, 60 and 40 steps, opened
with the panel hidden, then shown. Claims:
  a. opened with the panel hidden, the panel has no rows; shown, it has
     every row, and the versions;
  b. opened with the panel shown, the rows are there when the open is done;
  c. hidden, then the document read again in place -- which gives it a new
     history store -- and an object renamed and selected with "only the
     selection's rows" on: nothing is read from the store that is gone, and
     shown again the panel has every row;
  d. the row selected in a document is selected again when the panel is
     shown on it, though it was hidden while another document was active;
  e. a step made while the panel is hidden is there when it is shown.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(seconds=0.4):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def panel():
    for d in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            return d, w
    return None, None


def rows_view(w):
    for view in w.findChildren(QtWidgets.QTreeView):
        if view.model() and view.model().metaObject().className() == "Gui::TransactionListModel" \
                and view.selectionMode() == QtWidgets.QAbstractItemView.ExtendedSelection:
            return view
    return None


def rows(w):
    return rows_view(w).model().rowCount()


def made(label, steps):
    path = os.path.join(OUT, label + ".FCStd")
    doc = FreeCAD.newDocument(label)
    doc.UndoMode = 1
    obj = doc.addObject("App::FeaturePython", "Thing")
    obj.addProperty("App::PropertyInteger", "Count")
    for i in range(steps):
        doc.openTransaction("step %d" % i)
        obj.Count = i + 1
        doc.commitTransaction()
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    return path


def run():
    param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
    param.SetInt("TransactionLog", 2)   # the history goes into the file
    dock, w = panel()
    if not check("the panel is there", w is not None and rows_view(w) is not None):
        return
    dock.show()
    dock.raise_()
    pump()
    first, second = made("First", 60), made("Second", 40)

    dock.hide()
    pump()
    one = FreeCAD.openDocument(first)
    pump(1)
    check("a. hidden, the panel has read nothing", rows(w) == 0, rows(w))
    dock.show()
    dock.raise_()
    pump(1)
    whole = rows(w)
    check("a. shown, it has every row", whole >= 60, whole)
    versions = [t for t in w.findChildren(QtWidgets.QTreeWidget)
                if t.objectName() not in ("TransactionRequests", "TransactionKept",
                                          "TransactionVersionChanges")
                and t.topLevelItemCount() > 0]
    check("a. and the versions", bool(versions), len(versions))

    two = FreeCAD.openDocument(second)
    check("b. shown, the rows are there when the open is done", rows(w) >= 40, rows(w))
    pump()

    FreeCAD.setActiveDocument(one.Name)
    pump()
    view = rows_view(w)
    index = view.model().index(10, 1)
    view.setCurrentIndex(index)
    pump()
    picked = [i.data(QtCore.Qt.UserRole) for i in view.selectionModel().selectedRows(1)]
    only = w.findChild(QtWidgets.QCheckBox, "TransactionOnlySelection")

    dock.hide()
    FreeCAD.setActiveDocument(two.Name)
    pump()
    FreeCAD.setActiveDocument(one.Name)
    pump()
    check("d. hidden, the documents changed: nothing read", rows(w) == 0, rows(w))
    dock.show()
    dock.raise_()
    pump(1)
    again = [i.data(QtCore.Qt.UserRole) for i in view.selectionModel().selectedRows(1)]
    check("d. shown, the row picked is picked again", bool(picked) and None not in picked and again == picked,
          (picked, again))

    dock.hide()
    only.setChecked(True)
    one.restore()
    one = FreeCAD.getDocument(one.Name)
    check("c. read again in place, hidden: nothing read", rows(w) == 0, rows(w))
    thing = one.getObject("Thing")
    thing.Label = "Renamed"
    FreeCADGui.Selection.addSelection(one.Name, thing.Name)
    pump()
    FreeCADGui.Selection.clearSelection()
    only.setChecked(False)
    pump()
    one.openTransaction("made while hidden")
    thing.Count = 999
    one.commitTransaction()
    pump(1)
    check("e. a step made while it is hidden is not read then", rows(w) == 0, rows(w))
    dock.show()
    dock.raise_()
    pump(1)
    names = [str(view.model().index(r, c).data()) for r in range(3)
             for c in range(view.model().columnCount())]
    check("c. shown, every row is there", rows(w) >= whole, (rows(w), whole))
    check("e. and the step made while it was hidden", any("made while hidden" in n for n in names),
          names)


def go():
    try:
        run()
    except Exception:
        note("ABORT: " + traceback.format_exc().replace("\n", " | "))
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, go)
