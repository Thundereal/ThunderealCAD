"""Move view to top / bottom of stack read only the page's views (register 609).

stackTop() and stackBottom() cast every child the page claims to a drawing
view's provider and read its StackOrder. The page claims its template first,
so a value was read from a template's provider: undefined behaviour, seen as
"to top" setting 1321146801 instead of max + 1.

Claims, a page with its template and three part views at StackOrder 0, 5, -3:
  - Move view to top of stack on the first: 6 (max + 1), again: 7;
  - Move view to bottom of stack on the second: -4 (min - 1), again: -5;
  - each with no message box.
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


def run_cmd(doc, names, cmd):
    del BOXES[:]
    FreeCADGui.Selection.clearSelection()
    for n in names:
        FreeCADGui.Selection.addSelection(doc.Name, n)
    FreeCADGui.runCommand(cmd)
    settle(1.5)
    return list(BOXES)


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1500, 950)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("Stack")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        FreeCADGui.runCommand("TechDraw_PageDefault")
        settle(1.5)
        page = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"][0]
        check("the page has its template", page.Template is not None)
        views = []
        for i, z in enumerate((0, 5, -3)):
            v = doc.addObject("TechDraw::DrawViewPart", "View%d" % i)
            page.addView(v)
            v.Source = [box]
            v.X, v.Y = 60 + 70 * i, 120
            views.append(v)
        doc.recompute()
        settle(1.0)
        for v, z in zip(views, (0, 5, -3)):
            v.ViewObject.StackOrder = z
        settle(0.3)

        def order():
            return [v.ViewObject.StackOrder for v in views]

        for want in (6, 7):
            said = run_cmd(doc, [views[0].Name], "TechDraw_StackTop")
            check("Move view to top of stack: %d (max + 1)" % want,
                  views[0].ViewObject.StackOrder == want and not said, (order(), said))
        for want in (-4, -5):
            said = run_cmd(doc, [views[1].Name], "TechDraw_StackBottom")
            check("Move view to bottom of stack: %d (min - 1)" % want,
                  views[1].ViewObject.StackOrder == want and not said, (order(), said))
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
