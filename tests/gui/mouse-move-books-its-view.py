"""A step opened on a mouse move is the view's under the pointer
(register 646 (a)).

dwin, on the user's stage-21 session: TechDraw's dimension tool opens and
renames its step as the pointer moves, choosing the dimension it places. A
step takes its view from the input being handled (docs/MultiViewEdit.md sec
12.9), and a mouse move was no input: the step had no view, and every view
listed it -- a page's Ctrl+Z took another page's "Add distanceX dimension".
The user: "both count mouse move and have tool renamed step keep the view".

A tool's mouse-move step stood in for by an event filter on Page2's view,
which opens and commits a step on the first move it sees; Page1's view is
the active one, as the tool's own input left it. Claims:
  - the step is made on a move over Page2's view;
  - Page2's view lists it;
  - Page1's view does not;
  - the cost, a stream of moves over the page: NOTEd per move.
"""
import glob
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "MoveBooks646"
STEP = "Placed on a move"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(ms=300):
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def mw():
    return FreeCADGui.getMainWindow()


def template(doc, name):
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", name)
    found = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                   "**", "*A4*Landscape*.svg"), recursive=True)
    if found:
        tmpl.Template = found[0]
    return tmpl


def visible_qgv():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


class OnMove(QtCore.QObject):
    """a tool's step, opened and committed on the first move it sees"""

    def __init__(self, doc, page):
        super().__init__()
        self.doc, self.page, self.done = doc, page, False

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.MouseMove and not self.done:
            self.done = True
            self.doc.openTransaction(STEP)
            self.page.Label = "Page2 moved"
            self.doc.commitTransaction()
        return False


def move(qgv, p):
    vp = qgv.viewport()
    ev = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, QtCore.QPointF(p),
                           QtCore.QPointF(vp.mapToGlobal(p)), QtCore.Qt.NoButton,
                           QtCore.Qt.NoButton, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def run():
    try:
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        settle(800)
        doc = FreeCAD.newDocument(DOC)
        page1 = doc.addObject("TechDraw::DrawPage", "Page")
        page1.Label = "Page1"
        page1.Template = template(doc, "Template")
        page2 = doc.addObject("TechDraw::DrawPage", "Page001")
        page2.Label = "Page2"
        page2.Template = template(doc, "Template001")
        doc.recompute()
        settle(800)
        doc.UndoMode = 1
        doc.clearUndos()
        gdoc = FreeCADGui.getDocument(doc.Name)
        page2.ViewObject.doubleClicked()
        settle(1200)
        pv2 = gdoc.activeView()
        qgv = visible_qgv()   # Page2's drawing, the one shown now
        page1.ViewObject.doubleClicked()
        settle(1200)
        pv1 = gdoc.activeView()
        if not check("Page2's drawing is there", qgv is not None):
            return
        mw().setActiveWindow(pv1)
        settle(300)
        watcher = OnMove(doc, page2)
        qgv.viewport().installEventFilter(watcher)
        move(qgv, QtCore.QPoint(200, 200))
        settle(300)
        qgv.viewport().removeEventFilter(watcher)
        check("the step is made on a move over Page2's view",
              watcher.done and doc.UndoNames[:1] == [STEP], doc.UndoNames[:2])
        check("Page2's view lists it", pv2.undoActions()[:1] == [STEP], pv2.undoActions()[:2])
        check("Page1's view does not", STEP not in pv1.undoActions(), pv1.undoActions()[:2])

        # the cost: a stream of moves over the page, none opening a step
        n = 3000
        t0 = time.perf_counter()
        for i in range(n):
            move(qgv, QtCore.QPoint(100 + i % 400, 100 + (i // 400) * 5))
        per = (time.perf_counter() - t0) / n * 1e6
        note("NOTE %d moves over the page: %.1f us each, the page's own handling included"
             % (n, per))
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
