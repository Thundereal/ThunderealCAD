"""A view opened while another window has the keyboard stays the active one (register 1210).

A drawing page opened from a script came up as the active view, in a cell beside the 3D
view, and now and then the 3D view was the active one a moment later. The command after it
opened its panel for the 3D view, and the first click on the page hid that panel: "Task
panel in another view".

Each cell of a split view becomes the active one as the keyboard comes into it. A view made
active takes the keyboard from the cell that has it, but the split view asked the program for
that, and it has none while another window is the active one. The main window keeps in mind
who had the keyboard, the 3D view, and gives it back as it becomes active again: the 3D
view's cell, and with it the 3D view, was the active one.

Another window is made the active one here, as one that a script's user works in, and then
the main window again. Claims:
  - a page opened meanwhile by its double click is the active view, and still is after;
  - so is the 3D view made the active window meanwhile, the page's cell having the keyboard;
  - the other window keeps the keyboard meanwhile;
  - a page opened with the main window active is and stays the active view.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or scripts/gui-test.sh (xvfb).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW3D, PAGE = "View3DInventor", "MDIViewPagePy"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def wait(so, limit=10):
    end = time.time() + limit
    while not so() and time.time() < end:
        settle(0.05)
    return so()


def mw():
    return FreeCADGui.getMainWindow()


def active():
    view = mw().getActiveWindow()
    return type(view).__name__ if view else None


def cell_with_keyboard():
    """The class of the view whose cell the main window would give the keyboard to"""
    w = mw().focusWidget()
    while w is not None and w.metaObject().className() != "Gui::ViewAreaCell":
        w = w.parentWidget()
    if w is None:
        return None
    page = any(c.metaObject().className() == "TechDrawGui::MDIViewPage"
               for c in w.findChildren(QtWidgets.QWidget))
    return PAGE if page else VIEW3D


def viewer():
    """The widget of the 3D view that takes the keyboard"""
    return next(w for w in mw().findChildren(QtWidgets.QWidget)
                if w.metaObject().className() == "Gui::View3DInventorViewer" and w.isVisible())


def make(name):
    doc = FreeCAD.newDocument(name)
    shape = doc.addObject("Part::Feature", "Shape")
    shape.Shape = Part.makeBox(40, 20, 10)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
    page.Template = template
    doc.recompute()
    settle(0.5)
    return doc, page


class Other:
    """Another window of the program, the active one while it is there"""

    def __enter__(self):
        self.window = QtWidgets.QWidget(None)
        self.window.setWindowTitle("Another window")
        self.edit = QtWidgets.QLineEdit(self.window)
        self.window.show()
        self.window.activateWindow()
        self.edit.setFocus()
        self.there = wait(lambda: QtWidgets.QApplication.focusWidget() is self.edit)
        return self

    def __exit__(self, *_):
        self.window.close()
        mw().activateWindow()
        self.back = wait(mw().isActiveWindow)
        settle(0.5)


def run():
    try:
        FreeCADGui.activateWorkbench("PartWorkbench")
        settle(0.5)
        doc, page = make("Meanwhile")
        mw().activateWindow()
        viewer().setFocus()
        settle(0.3)
        if not check("precondition: the 3D view is active and has the keyboard",
                     active() == VIEW3D and cell_with_keyboard() == VIEW3D,
                     (active(), cell_with_keyboard())):
            return
        with Other() as other:
            check("precondition: another window has the keyboard", other.there)
            page.ViewObject.doubleClicked()
            settle(0.5)
            check("a page opened meanwhile is the active view", active() == PAGE, active())
            check("the other window keeps the keyboard",
                  QtWidgets.QApplication.focusWidget() is other.edit)
        check("precondition: the main window is active again", other.back)
        if not check("... and it still is with the main window active again", active() == PAGE,
                     (active(), cell_with_keyboard())):
            # for the other way round to begin where it should
            page.ViewObject.doubleClicked()
        next(w for w in mw().findChildren(QtWidgets.QGraphicsView)
             if w.metaObject().className() == "TechDrawGui::QGVPage" and w.isVisible()).setFocus()
        settle(0.5)
        if check("precondition: the page is active and has the keyboard",
                 active() == PAGE and cell_with_keyboard() == PAGE,
                 (active(), cell_with_keyboard())):
            with Other() as other:
                check("precondition: another window has the keyboard, again", other.there)
                mw().setActiveWindow(FreeCADGui.getDocument(doc.Name).mdiViewsOfType(
                    "Gui::View3DInventor")[0])
                settle(0.5)
                check("the 3D view made active meanwhile is the active view",
                      active() == VIEW3D, active())
            check("... and the 3D view still is with the main window active again",
                  active() == VIEW3D, (active(), cell_with_keyboard()))
        FreeCAD.closeDocument(doc.Name)
        settle(0.5)

        doc, page = make("Active")
        viewer().setFocus()
        settle(0.3)
        page.ViewObject.doubleClicked()
        settle(1)
        check("a page opened with the main window active is and stays the active view",
              active() == PAGE, active())
        FreeCAD.closeDocument(doc.Name)
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
