"""A TechDraw command with no page to put its result on waits for one
(register 648), in place of the page dialog.

A box; pages P1 and P2, each in a window of its own; the 3D window in front.
Insert View with the box picked finds two pages and none active: it shows no
dialog and waits, a hint in the status bar saying so.

Claims:
  - no dialog, nothing made, the hint shown;
  - a click in P2's window runs the command there: the view is P2's, of the
    box -- the pick it started with, though the click cleared it -- and its
    step is P2's window's, not P1's; the hint goes;
  - with P1's window closed, P1 picked in the tree opens it and runs the
    command there, its step P1's window's;
  - Esc cancels: a click in a page's window afterwards makes nothing;
  - Create Projection Group keeps the box picked in the 3D window: the group
    made on the page clicked is of the box;
  - unchanged: a page's window in front, a page picked with the box, a
    document of one page -- each runs at once, no hint;
  - the hint says what the page is for (register 861): Insert View puts its
    view on it; Redraw Page redraws it, the two exports export it, Update
    Template Fields fills in its fields, and a command for what is on a page
    works on it. Each said "to put it on" before.
"""
import glob
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
state = {"done": False, "modals": []}

OPEN_VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool(
    "AutoSaveEnabled", False)
HINT = "click a drawing page"


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name
         + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()
    for _ in range(5):
        QtCore.QCoreApplication.processEvents()


def sweep():
    """Any modal box -- the page dialog of old -- noted and closed."""
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None and w.isVisible():
        state["modals"].append(w.metaObject().className())
        if isinstance(w, QtWidgets.QDialog):
            w.reject()
        else:
            w.close()
    if not state["done"]:
        QtCore.QTimer.singleShot(100, sweep)


def mw():
    return FreeCADGui.getMainWindow()


def activate(view):
    mw().setActiveWindow(view)
    settle(200)


def hint():
    """What the status bar's labels show: MainWindow::showMessage writes
    its action label, not QStatusBar's own message."""
    return " | ".join(w.text() for w in mw().statusBar().findChildren(QtWidgets.QLabel)
                      if w.text())


def page_widget(name):
    for w in mw().findChildren(QtWidgets.QWidget, name):
        if w.metaObject().className() == "TechDrawGui::MDIViewPage":
            return w
    return None


def click_page(name):
    """A left click on an empty corner of page `name`'s window."""
    w = page_widget(name)
    views = w.findChildren(QtWidgets.QGraphicsView) if w else []
    if not views:
        return False
    vp = views[0].viewport()
    QtTest.QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, QtCore.QPoint(8, 8))
    settle(1500)
    return True


def views_of(page, kind):
    return [v for v in page.Views if v.TypeId == kind]


def run():
    try:
        OPEN_VIEW.SetString("DocViewTarget", "Tab")
        QtCore.QTimer.singleShot(100, sweep)
        doc = FreeCAD.newDocument("TdWaitForPage")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        templates = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                           "Templates", "**", "*A4*Landscape*.svg"),
                              recursive=True)

        def page(d, name):
            p = d.addObject("TechDraw::DrawPage", name)
            t = d.addObject("TechDraw::DrawSVGTemplate", name + "Template")
            if templates:
                t.Template = templates[0]
            p.Template = t
            return p

        p1 = page(doc, "P1")
        p2 = page(doc, "P2")
        doc.recompute()
        settle(1000)
        doc.UndoMode = 1
        doc.clearUndos()
        gdoc = FreeCADGui.getDocument(doc.Name)
        v3d = gdoc.mdiViewsOfType("Gui::View3DInventor")[0]
        p1.ViewObject.doubleClicked()
        settle(1500)
        pv1 = gdoc.activeView()
        p2.ViewObject.doubleClicked()
        settle(1500)
        pv2 = gdoc.activeView()
        if len(gdoc.mdiViewsOfType("TechDrawGui::MDIViewPage")) != 2 or pv1 == pv2:
            note("ABORT the page windows are not both open")
            return

        def start(command, picks=("Box",)):
            activate(v3d)
            FreeCADGui.Selection.clearSelection()
            for n in picks:
                FreeCADGui.Selection.addSelection(doc.Name, n)
            FreeCADGui.runCommand(command)
            settle(800)

        # Waits, with no dialog
        steps0 = list(doc.UndoNames)
        start("TechDraw_View")
        check("no dialog", not state["modals"], state["modals"])
        check("nothing made yet",
              not views_of(p1, "TechDraw::DrawViewPart") and not views_of(p2, "TechDraw::DrawViewPart")
              and list(doc.UndoNames) == steps0, (p1.Views, p2.Views, doc.UndoNames))
        check("the hint says to click a page", HINT in hint(), hint())
        settle(6000)
        check("and stays past the status bar's 5 s", HINT in hint(), hint())

        # A click in P2's window: the view is P2's, of the box
        check("P2's window clicked", click_page("P2"))
        made = views_of(p2, "TechDraw::DrawViewPart")
        check("the view is made on P2", len(made) == 1 and not views_of(p1, "TechDraw::DrawViewPart"),
              (p1.Views, p2.Views))
        check("of the box picked before the click",
              len(made) == 1 and [o.Name for o in made[0].Source] == ["Box"],
              [o.Name for o in made[0].Source] if made else None)
        check("its step is P2's window's", pv2.undoActions()[:1] == ["Create view"],
              pv2.undoActions())
        check("and not P1's", "Create view" not in pv1.undoActions(), pv1.undoActions())
        check("the hint is gone", HINT not in hint(), hint())

        # P1's window closed; P1 picked in the tree opens it and runs there
        w1 = page_widget("P1")
        if w1 is not None:
            w1.close()
            settle(1000)
        check("P1's window is closed", page_widget("P1") is None)
        start("TechDraw_View")
        check("waits again", HINT in hint(), hint())
        FreeCADGui.Selection.addSelection(doc.Name, "P1")
        settle(2000)
        check("the tree's pick opens P1's window", page_widget("P1") is not None)
        made1 = views_of(p1, "TechDraw::DrawViewPart")
        check("and the view is made on P1, of the box",
              len(made1) == 1 and [o.Name for o in made1[0].Source] == ["Box"],
              (p1.Views, [o.Name for o in made1[0].Source] if made1 else None))
        pv1 = gdoc.activeView()
        check("its step is P1's window's",
              pv1 is not None and pv1.undoActions()[:1] == ["Create view"],
              pv1.undoActions() if pv1 is not None else None)

        # Esc cancels
        steps1 = list(doc.UndoNames)
        start("TechDraw_View")
        check("waits once more", HINT in hint(), hint())
        QtTest.QTest.keyClick(mw(), Qt.Key_Escape)
        settle(300)
        check("Esc takes the hint away", HINT not in hint(), hint())
        click_page("P2")
        check("and a click in a page afterwards makes nothing",
              len(views_of(p2, "TechDraw::DrawViewPart")) == 1 and list(doc.UndoNames) == steps1,
              (p2.Views, doc.UndoNames))

        # Create Projection Group keeps the box picked in the 3D window
        start("TechDraw_ProjectionGroup")
        check("the projection group waits too", HINT in hint(), hint())
        click_page("P2")
        settle(1500)
        groups = views_of(p2, "TechDraw::DrawProjGroup")
        check("a projection group is made on P2, of the box",
              len(groups) == 1 and [o.Name for o in groups[0].Source] == ["Box"],
              (p2.Views, [o.Name for o in groups[0].Source] if groups else None))
        dlg = FreeCADGui.Control.activeTaskDialog()
        if dlg is not None:
            dlg.accept()
            settle(1500)

        # What each waits for the page for
        import TechDrawTools  # Update Template Fields, a Python command
        for command, name, use in (
                ("TechDraw_View", "Insert View", "to put it on"),
                ("TechDraw_RedrawPage", "Redraw Page", "to redraw it"),
                ("TechDraw_ExportPageSVG", "Export Page as SVG", "to export it"),
                ("TechDraw_ExportPageDXF", "Export Page as DXF", "to export it"),
                ("TechDraw_FillTemplateFields", None, "to fill in its fields"),
                ("TechDraw_LeaderLine", None, "to work on it"),
                ("TechDraw_CosmeticEraser", None, "to work on it"),
                ("TechDraw_StackTop", None, "to work on it")):
            start(command)
            want = "click a drawing page, or pick one in the tree, %s. Esc cancels." % use
            check("%s: the hint says %s" % (command, use),
                  want in hint() and (name is None or name + ": " in hint()), hint())
            QtTest.QTest.keyClick(mw(), Qt.Key_Escape)
            settle(300)

        # Unchanged: a page's window in front
        n2 = len(views_of(p2, "TechDraw::DrawViewPart"))
        pv2 = gdoc.mdiViewsOfType("TechDrawGui::MDIViewPage")
        pv2 = [v for v in pv2 if v.getPage().Name == "P2"][0] if hasattr(pv2[0], "getPage") else None
        if pv2 is not None:
            activate(pv2)
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(doc.Name, "Box")
            FreeCADGui.runCommand("TechDraw_View")
            settle(1500)
            check("a page's window in front: made there at once",
                  len(views_of(p2, "TechDraw::DrawViewPart")) == n2 + 1 and HINT not in hint(),
                  (p2.Views, hint()))
        else:
            note("SKIP the page window's page is not known to Python")
        # a page picked with the box
        n1 = len(views_of(p1, "TechDraw::DrawViewPart"))
        start("TechDraw_View", ("Box", "P1"))
        settle(800)
        check("a page picked: made on it at once",
              len(views_of(p1, "TechDraw::DrawViewPart")) == n1 + 1 and HINT not in hint(),
              (p1.Views, hint()))
        # a document of one page
        doc2 = FreeCAD.newDocument("TdOnePage")
        doc2.addObject("Part::Box", "Box")
        p3 = page(doc2, "P3")
        doc2.recompute()
        settle(1000)
        g2 = FreeCADGui.getDocument(doc2.Name)
        activate(g2.mdiViewsOfType("Gui::View3DInventor")[0])
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc2.Name, "Box")
        FreeCADGui.runCommand("TechDraw_View")
        settle(1500)
        check("one page: made on it at once",
              len(views_of(p3, "TechDraw::DrawViewPart")) == 1 and HINT not in hint(),
              (p3.Views, hint()))
        check("no dialog at any point", not state["modals"], state["modals"])
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    OPEN_VIEW.RemString("DocViewTarget")
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
