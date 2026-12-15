# SPDX-License-Identifier: LGPL-2.1-or-later
"""A page's making undone: its view, taken out of the window and deleted
later, reads nothing of the page's freed view provider, whatever is
selected meanwhile.

Register 493. Undoing a page's making deletes the page's view provider at
once; the page's view (MDIViewPage) is only taken out of the main window
(MainWindow::removeWindow) and deleted later. Meanwhile it went on hearing
the selection: a selection change made it read the freed provider -- the
page's frame state, and for a view selected the provider's page -- and a
frame refresh it queued for the next turn read it again (on the mini:
SIGSEGV in refreshSelectedFrames' queued call, under the TechDraw manual's
Insert Default Page script, some steps after an undo of a second page).

A document with a box, a page with a view of it, and a second page made in
one undo step, its frames hidden, its view open. Claims, three times over:
  - the second page's making undone, and in the same turn the selection
    changed -- the first page's view selected, the selection cleared;
  - the events pumped, then the selection changed again, and pumped: the
    program goes on, the second page gone;
  - redone: the second page is back, its view opens again.
A regression guard, not a certain red: on main it does not crash every
time. The first freed read is the page's frame state, and with freed memory
scribbled over (MallocScribble, MALLOC_PERTURB_, set by
tests/gui/CMakeLists.txt) it reads "frames shown", so the refresh returns
before the reads that crash; unscribbled, it reads whatever the memory
holds. The page views still alive after each undo are noted (INFO): within
one callback the removed view's deferred delete does not run, which is the
window the fix closes.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "PageUndoRefresh"
counts = {"pass": 0, "fail": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def page_views():
    """the page views alive now, in the window or taken out of it"""
    return len([w for w in QtWidgets.QApplication.allWidgets()
                if w.metaObject().className() == "TechDrawGui::MDIViewPage"])


def make(doc):
    doc.openTransaction("Insert page")
    page = doc.addObject("TechDraw::DrawPage", "Page001")
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template001")
    tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                "A4_Landscape_blank.svg")
    page.Template = tpl
    page.ViewObject.ShowFrames = False
    doc.commitTransaction()
    doc.recompute()
    settle(0.5)
    page.ViewObject.doubleClicked()
    settle(1.5)
    return page


def first_page(doc):
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                "A4_Landscape_blank.svg")
    page.Template = tpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    doc.recompute()
    end = time.time() + 30
    while time.time() < end and view.waitingForResult():
        settle(0.2)
    page.ViewObject.doubleClicked()
    settle(1.5)
    doc.clearUndos()


def changes():
    """a view selected, the selection cleared"""
    FreeCADGui.Selection.addSelection(DOC, "View")
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, "View")
    FreeCADGui.Selection.clearSelection()


def run():
    try:
        import TechDrawGui  # noqa: F401
        doc = FreeCAD.newDocument(DOC)
        first_page(doc)
        make(doc)
        check("the second page made in one step, frames hidden, its view open",
              doc.getObject("Page001") is not None and page_views() == 2
              and not doc.getObject("Page001").ViewObject.ShowFrames,
              (page_views(), doc.UndoNames[:1]))
        for i in range(1, 4):
            doc.undo()
            note("INFO %d: right after the undo: second page %s, page views alive %d"
                 % (i, "gone" if doc.getObject("Page001") is None else "there", page_views()))
            changes()
            settle(1.5)
            note("INFO %d: pumped: page views alive %d" % (i, page_views()))
            changes()
            settle(1.5)
            check("%d: the second page undone, the selection changed in the same turn and "
                  "after: the program goes on" % i,
                  doc.getObject("Page001") is None and doc.getObject("Page") is not None,
                  page_views())
            doc.redo()
            doc.recompute()
            settle(0.5)
            page = doc.getObject("Page001")
            if page is not None:
                page.ViewObject.doubleClicked()
                settle(1.5)
            check("%d: redone, the second page is back and its view opens" % i,
                  page is not None and doc.getObject("Page001").ViewObject is not None,
                  page_views())
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
