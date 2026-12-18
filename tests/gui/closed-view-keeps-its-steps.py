"""A view that closes keeps its steps (register 647).

The user (2026-12-18, "fix all"): a step booked to a view is never handed to
every view when that view closes. A view that was neither a 3D view nor an
object's (a page, a sheet) gave its steps to every view as it closed; a 3D
view lists every step, so none is stranded.

Two pages, Page1 and Page2, each with its view open; an annotation made
from the toolbar with Page1's view active, its step Page1's. Claims:
  - Page1's view lists the step, Page2's does not;
  - Page1's view closed: Page2's still does not, and the 3D view lists it;
  - Page1 deleted, its view going with it: Page2's still does not list the
    annotation's step, and the 3D view does.
"""
import glob
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ClosedKeeps647"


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


def press_tool(command):
    for b in mw().findChildren(QtWidgets.QToolButton):
        a = b.defaultAction()
        if a is not None and a.objectName() == command and b.isVisible():
            QtTest.QTest.mouseClick(b, QtCore.Qt.LeftButton)
            return True
    return False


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
        va = gdoc.mdiViewsOfType("Gui::View3DInventor")[0]
        page2.ViewObject.doubleClicked()
        settle(1200)
        pv2 = gdoc.activeView()
        page1.ViewObject.doubleClicked()
        settle(1200)
        pv1 = gdoc.activeView()
        mw().setActiveWindow(pv1)
        settle(300)
        check("the annotation tool's button pressed with Page1 active",
              press_tool("TechDraw_Annotation"))
        settle(1500)
        step = doc.UndoNames[0] if doc.UndoNames else None
        check("Page1's view lists the annotation's step", step is not None
              and pv1.undoActions()[:1] == [step], (step, pv1.undoActions()[:2]))
        check("Page2's view does not", step not in pv2.undoActions(), pv2.undoActions()[:2])

        pv1.close()
        settle(1000)
        check("Page1's view closed: Page2's still does not list it",
              step not in pv2.undoActions(), pv2.undoActions()[:2])
        check("Page1's view closed: the 3D view lists it", step in va.undoActions(),
              va.undoActions()[:3])

        doc.openTransaction("Delete Page1")
        doc.removeObject(page1.Name)
        doc.commitTransaction()
        settle(1000)
        check("Page1 deleted: Page2's view still does not list the annotation's step",
              step not in pv2.undoActions(), pv2.undoActions()[:3])
        check("Page1 deleted: the 3D view lists it", step in va.undoActions(),
              va.undoActions()[:3])
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
