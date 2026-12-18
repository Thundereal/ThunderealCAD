"""A step opened on a mouse move is the view's under the pointer
(register 646 (a)).

dwin, on the user's stage-21 session: TechDraw's dimension tool opens and
renames its step as the pointer moves, choosing the dimension it places. A
step takes its view from the input being handled (docs/MultiViewEdit.md sec
12.9), and a mouse move was no input: the step had no view, and every view
listed it -- a page's Ctrl+Z took another page's "Add distanceX dimension".
The user: "both count mouse move and have tool renamed step keep the view".

A tool's mouse-move step stood in for by an event filter on Page1's view,
which opens and commits a step on the first move it sees. The input before
the move is a key to the tree -- no view's -- and both are posted, delivered
by the event loop as the user's own. The view a step is booked to is read as
a number (Document.getStepView) against each page view's (MDIView.undoViewId),
taken while that page is shown: a view area shows one page at a time.
Claims:
  - the two pages' views have numbers of their own;
  - the step is made on a move over Page1's view;
  - it is booked to Page1's view;
  - not to no view, which every view lists;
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
            self.page.Label = "Page1 moved"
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
        id2 = gdoc.activeView().undoViewId()
        page1.ViewObject.doubleClicked()
        settle(1200)
        pv1 = gdoc.activeView()
        id1 = pv1.undoViewId()
        qgv = visible_qgv()   # Page1's drawing, shown and active
        check("the two pages' views have numbers of their own", id1 and id2 and id1 != id2,
              (id1, id2))
        if not check("Page1's drawing is there", qgv is not None):
            return
        # The user's case: the input before the move was no view's. A key to
        # the tree, posted -- delivered by the event loop as the user's own --
        # leaves no view once its input is done.
        tree = next((t for t in mw().findChildren(QtWidgets.QTreeWidget) if t.isVisible()), None)
        if tree is not None:
            for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
                QtWidgets.QApplication.postEvent(
                    tree, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Shift, QtCore.Qt.NoModifier))
        settle(500)
        watcher = OnMove(doc, page1)
        qgv.viewport().installEventFilter(watcher)
        p = QtCore.QPoint(200, 200)
        vp = qgv.viewport()
        QtWidgets.QApplication.postEvent(vp, QtGui.QMouseEvent(
            QtCore.QEvent.MouseMove, QtCore.QPointF(p), QtCore.QPointF(vp.mapToGlobal(p)),
            QtCore.Qt.NoButton, QtCore.Qt.NoButton, QtCore.Qt.NoModifier))
        settle(500)
        qgv.viewport().removeEventFilter(watcher)
        check("the step is made on a move over Page1's view",
              watcher.done and doc.UndoNames[:1] == [STEP], doc.UndoNames[:2])
        steps = doc.getUndoSteps()
        booked = doc.getStepView(steps[0][0]) if steps else None
        check("it is booked to Page1's view, the one under the pointer",
              booked == id1, "booked %s; Page1 %s, Page2 %s" % (booked, id1, id2))
        check("not to no view, which every view lists -- Page2's too",
              booked not in (0, id2), "booked %s" % booked)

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
