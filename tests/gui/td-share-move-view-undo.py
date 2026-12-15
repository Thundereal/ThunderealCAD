"""Share View and Move View are each one undo step, and Cancel opens none (register 536).

Both panels ran TDToolsMovers.moveView with no transaction open, so the
share or move left the undo list as it was: the next Undo took back the
step before it instead -- in a plain session, the view's own insertion,
which removed the view from every page.

Claims, a part's view on Page, a second page Page001:
  - Share View, the view and both pages filled in, Cancel: the undo list
    is unchanged;
  - Share View, OK: one undo step, "Share View"; Undo takes the view off
    Page001 and leaves it on Page;
  - Move View, OK: one undo step, "Move View", the view on Page001 only;
    Undo puts it back on Page alone.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
BOXES = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    tail = (" | %s" % (detail,)) if detail != "" else ""
    note("%s %s%s" % ("PASS" if cond else "FAIL", name, tail))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.005)


def watchdog():
    """a message box: noted and closed, so a refusal cannot hold the run"""
    dlg = QtWidgets.QApplication.activeModalWidget()
    if isinstance(dlg, QtWidgets.QMessageBox):
        BOXES.append(dlg.text())
        dlg.accept()


def button(which):
    for bb in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        if bb.isVisible() and bb.button(which):
            return bb.button(which)
    return None


def fields():
    for le in FreeCADGui.getMainWindow().findChildren(QtWidgets.QLineEdit, "leToPage"):
        if le.isVisible():
            f = le.parentWidget()
            return tuple(f.findChild(QtWidgets.QLineEdit, n).text()
                         for n in ("leView", "leFromPage", "leToPage"))
    return None


def open_panel(doc, cmd, names):
    FreeCADGui.Selection.clearSelection()
    for n in names:
        FreeCADGui.Selection.addSelection(doc.Name, n)
    FreeCADGui.runCommand(cmd)
    settle(1.5)
    return fields()


def on(pages, view):
    return [p.Name for p in pages if view in p.Views]


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1500, 950)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("Share")
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        FreeCADGui.runCommand("TechDraw_PageDefault")
        settle(1.0)
        FreeCADGui.runCommand("TechDraw_PageDefault")
        settle(1.0)
        pages = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"]
        first, second = pages
        doc.openTransaction("Insert View")
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        first.addView(view)
        view.Source = [box]
        doc.commitTransaction()
        doc.recompute()
        settle(1.0)
        check("setup: the view on Page alone", on(pages, view) == ["Page"], on(pages, view))
        names = [view.Name, first.Name, second.Name]

        undo0 = list(doc.UndoNames)
        got = open_panel(doc, "TechDraw_ShareView", names)
        check("Share View opens its panel, all three filled in",
              got == ("View", "Page", "Page001"), got)
        button(QtWidgets.QDialogButtonBox.Cancel).click()
        settle(1.0)
        check("Share View, Cancel: the undo list is unchanged", doc.UndoNames == undo0,
              doc.UndoNames[:3])
        check("and nothing is shared", on(pages, view) == ["Page"], on(pages, view))

        open_panel(doc, "TechDraw_ShareView", names)
        button(QtWidgets.QDialogButtonBox.Ok).click()
        settle(1.5)
        check("Share View, OK: the view on both pages", on(pages, view) == ["Page", "Page001"],
              on(pages, view))
        added = doc.UndoNames[:len(doc.UndoNames) - len(undo0)]
        check("one undo step, Share View", added == ["Share View"], added)
        FreeCADGui.runCommand("Std_Undo")
        settle(1.5)
        check("Undo takes the view off Page001 and leaves it on Page",
              doc.getObject("View") is not None and on(pages, view) == ["Page"],
              doc.getObject("View") is not None and on(pages, view))

        if doc.getObject("View") is None:
            note("FAIL the view is gone: Move View cannot be tried")
            note("DONE")
            return
        undo0 = list(doc.UndoNames)
        got = open_panel(doc, "TechDraw_MoveView", names)
        check("Move View opens its panel, all three filled in",
              got == ("View", "Page", "Page001"), got)
        if got is None:
            note("DONE")
            return
        button(QtWidgets.QDialogButtonBox.Ok).click()
        settle(1.5)
        check("Move View, OK: the view on Page001 alone", on(pages, view) == ["Page001"],
              on(pages, view))
        added = doc.UndoNames[:len(doc.UndoNames) - len(undo0)]
        check("one undo step, Move View", added == ["Move View"], added)
        FreeCADGui.runCommand("Std_Undo")
        settle(1.5)
        check("Undo puts the view back on Page alone",
              doc.getObject("View") is not None and on(pages, view) == ["Page"],
              doc.getObject("View") is not None and on(pages, view))
        check("and no message box along the way", not BOXES, BOXES)
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


WATCH = QtCore.QTimer()
WATCH.setInterval(300)
WATCH.timeout.connect(watchdog)
WATCH.start()
QtCore.QTimer.singleShot(2000, run)
