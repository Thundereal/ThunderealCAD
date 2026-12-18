"""A TechDraw insert run from a 3D view books its step to the page it goes
on (registers 643, 644).

The user on stage 21: "I hit create project group with active 3D view,
instead of a page. so a dialog popup ask me to select page, which is why the
undo landed in 3d view. need to fix that. I than did some operation in the
page and then undo all of it. so there is no undo step left for the page
view. so by right, I should be abel to undo 'create projection view' which
is the last undo step in 3d view".

Each view lists the steps made in it (docs/MultiViewEdit.md sec 12.9); a
toolbar button's step is the active view's. Create Projection Group, run
from the toolbar with the 3D view active (the solid selected there), was the
3D view's step: the page never offered it. And taken back from the 3D view
after the page's own steps were undone, through the log, it was refused:
the page's Views had been written since -- by the undo of the page's step,
back to what Create Projection Group left there.

Claims, a cylinder seen from the top and a page, the cylinder selected in the
3D view, the projection group tool's button pressed there and its panel's
OK:
  - one page (taken without asking): the step is booked to the page's view,
    which lists it first;
  - Std_Undo with the page active takes it back: the group is gone;
  - two pages, the second chosen in the page dialog: the group goes on it,
    its step is booked to Page2's view (by number, Document.getStepView
    against MDIView.undoViewId: the two pages' steps carry one name), not
    Page1's, and Page2's view lists it;
  - then the user's own steps (644): on Page2 a radius dimension on the
    front view's circle from its toolbar, its label dragged, a recompute;
    both undone on the page; then Std_Undo with the 3D view active takes
    the projection group back, not refused.
"""
import glob
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "InsertBooks643"
Qt = QtCore.Qt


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


def activate(view):
    mw().setActiveWindow(view)
    settle(200)


def tool_button(command):
    for b in mw().findChildren(QtWidgets.QToolButton):
        a = b.defaultAction()
        if a is not None and a.objectName() == command and b.isVisible():
            return b
    # a command inside a group's drop-down: the group's button runs it once
    # it is the one shown
    return None


def press_tool(command):
    button = tool_button(command)
    if button is None:
        note("INFO no visible button for %s: run through its action" % command)
        for a in mw().findChildren(QtWidgets.QAction):
            if a.objectName() == command:
                a.trigger()
                return True
        return False
    QtTest.QTest.mouseClick(button, Qt.LeftButton)
    return True


def press(role):
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if not box.isVisible():
            continue
        button = box.button(role)
        if button is not None and button.isVisible():
            button.click()
            settle(1500)
            return True
    return False


def choose_page(label):
    """the page dialog, when it comes: `label` chosen, accepted"""
    def pick():
        w = QtWidgets.QApplication.activeModalWidget()
        if w is None:
            QtCore.QTimer.singleShot(100, pick)
            return
        lists = w.findChildren(QtWidgets.QListWidget)
        for lw in lists:
            for i in range(lw.count()):
                if lw.item(i).text().startswith(label + " ("):
                    lw.setCurrentRow(i)
        note("INFO the page dialog: %s, %s chosen" % (w.metaObject().className(), label))
        w.accept()
    QtCore.QTimer.singleShot(300, pick)


def page_view(gdoc, page):
    """the page's view, opened and made active. Asked each time: a view area
    shows one page at a time, and another page's opening replaces its view,
    so a view held from before may be another page's by now"""
    page.ViewObject.doubleClicked()
    settle(1500)
    return gdoc.activeView()


def template(doc, name):
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", name)
    found = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                   "**", "*A4*Landscape*.svg"), recursive=True)
    if found:
        tmpl.Template = found[0]
    return tmpl


UT = 65536
DATUM_LABEL = UT + 107


def page_qgv():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def mouse(gv, kind, pos, button, buttons):
    from PySide import QtGui
    vp = gv.viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def drag_label():
    """the dimension's label pressed, 50 px up in ten moves, released: the
    type of what the press took"""
    gv = page_qgv()
    labels = [it for it in gv.scene().items() if it.type() == DATUM_LABEL and it.isVisible()]
    if not labels:
        return None
    target = labels[0].sceneBoundingRect().center()
    gv.centerOn(target)
    settle(200)
    p = gv.mapFromScene(target)
    L = Qt.LeftButton
    mouse(gv, QtCore.QEvent.MouseMove, p, Qt.NoButton, Qt.NoButton)
    mouse(gv, QtCore.QEvent.MouseButtonPress, p, L, L)
    grab = gv.scene().mouseGrabberItem()
    settle(300)
    last = p
    for i in range(1, 11):
        last = QtCore.QPoint(p.x(), p.y() - 5 * i)
        mouse(gv, QtCore.QEvent.MouseMove, last, Qt.NoButton, L)
    mouse(gv, QtCore.QEvent.MouseButtonRelease, last, L, Qt.NoButton)
    settle(1000)
    return grab.type() - UT if grab is not None else None


MODALS = []


def watch_modals():
    """a modal box left open would hang the row: its text noted, closed"""
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None and w.metaObject().className() != "TechDrawGui::DlgPageChooser":
        text = w.text() if isinstance(w, QtWidgets.QMessageBox) else w.windowTitle()
        MODALS.append(text)
        note("INFO a modal box: %r" % text)
        w.reject()
    QtCore.QTimer.singleShot(500, watch_modals)


def groups(doc):
    return [o.Name for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawProjGroup")]


def make_group(doc, va, box):
    activate(va)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, box.Name)
    before = list(groups(doc))
    press_tool("TechDraw_ProjectionGroup")
    settle(2500)
    press(QtWidgets.QDialogButtonBox.Ok)
    settle(1500)
    made = [g for g in groups(doc) if g not in before]
    return made[0] if made else None


def run():
    try:
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        settle(1000)
        watch_modals()
        doc = FreeCAD.newDocument(DOC)
        box = doc.addObject("Part::Cylinder", "Cyl")
        box.Radius, box.Height = 10, 20
        doc.recompute()
        gdoc = FreeCADGui.getDocument(doc.Name)
        va = gdoc.mdiViewsOfType("Gui::View3DInventor")[0]
        # the group's front view looks as the 3D view does: from the top, down
        # the cylinder's axis, it draws its circle
        va.viewTop()
        page1 = doc.addObject("TechDraw::DrawPage", "Page")
        page1.Label = "Page1"
        page1.Template = template(doc, "Template")
        doc.recompute()
        settle(1000)
        doc.UndoMode = 1
        doc.clearUndos()
        page_view(gdoc, page1)

        group = make_group(doc, va, box)
        check("one page: the projection group made from the 3D view's toolbar",
              group is not None, groups(doc))
        step = doc.UndoNames[0] if doc.UndoNames else None
        note("INFO the step: %r; the 3D view lists %s" % (step, va.undoActions()[:3]))
        sid = doc.getUndoSteps()[0][0] if doc.getUndoSteps() else 0
        id1 = page_view(gdoc, page1).undoViewId()
        check("one page: the step is booked to the page's view",
              doc.getStepView(sid) == id1, "booked %s; the page's view %s"
              % (doc.getStepView(sid), id1))
        check("one page: the page's view lists the step, first",
              step is not None and page_view(gdoc, page1).undoActions()[:1] == [step],
              (step, page_view(gdoc, page1).undoActions()[:3]))
        page_view(gdoc, page1)
        FreeCADGui.runCommand("Std_Undo")
        settle(1500)
        check("Std_Undo with the page active takes it back: the group is gone",
              group is not None and doc.getObject(group) is None, groups(doc))

        # two pages: the second chosen in the page dialog
        page2 = doc.addObject("TechDraw::DrawPage", "Page001")
        page2.Label = "Page2"
        page2.Template = template(doc, "Template001")
        doc.recompute()
        settle(500)
        page_view(gdoc, page2)
        choose_page("Page2")
        group2 = make_group(doc, va, box)
        on2 = group2 is not None and doc.getObject(group2) in page2.Views
        check("two pages: the group goes on the page chosen, Page2", on2,
              (group2, [o.Name for o in page2.Views]))
        step2 = doc.UndoNames[0] if doc.UndoNames else None
        sid2 = doc.getUndoSteps()[0][0] if doc.getUndoSteps() else 0
        id1 = page_view(gdoc, page1).undoViewId()
        id2 = page_view(gdoc, page2).undoViewId()
        booked = doc.getStepView(sid2)
        # by number: the two pages' steps carry the same name
        check("two pages: the step is booked to Page2's view, not Page1's nor none",
              booked == id2 and booked not in (id1, 0),
              "booked %s; Page1's view %s, Page2's %s" % (booked, id1, id2))
        check("two pages: Page2's view lists the step, first",
              step2 is not None and page_view(gdoc, page2).undoActions()[:1] == [step2],
              (step2, page_view(gdoc, page2).undoActions()[:3]))

        # The user's own steps on from there (644): on Page2, a radius
        # dimension added from its toolbar and dragged; both undone on the
        # page; then Std_Undo with the 3D view active
        front = next((v for v in doc.getObject(group2).Views
                      if getattr(v, "Type", "") == "Front"), None) if group2 else None
        circle = None
        end = time.monotonic() + 60
        while front is not None and front.waitingForResult() and time.monotonic() < end:
            settle(100)
        settle(500)
        if front is not None:
            i = 0
            while circle is None:
                try:
                    e = front.getEdgeByIndex(i)
                except Exception:
                    break
                if e is None:
                    break
                if type(e.Curve).__name__ == "Circle":
                    circle = "Edge%d" % i
                i += 1
        if circle is None and front is not None:
            kinds = []
            for i in range(12):
                try:
                    e = front.getEdgeByIndex(i)
                except Exception as ex:
                    kinds.append(str(ex)[:40])
                    break
                kinds.append(type(e.Curve).__name__ if e is not None else None)
            note("INFO front %s Direction %s edges %s" % (front.Name, front.Direction, kinds))
        check("the front view draws the cylinder's circle", circle is not None,
              (front.Name if front else None, circle))
        dims_before = len(doc.findObjects("TechDraw::DrawViewDimension"))
        page_view(gdoc, page2)
        FreeCADGui.Selection.clearSelection()
        if circle:
            FreeCADGui.Selection.addSelection(doc.Name, front.Name, circle)
        press_tool("TechDraw_RadiusDimension")
        settle(2000)
        dims = doc.findObjects("TechDraw::DrawViewDimension")
        made_dim = len(dims) == dims_before + 1
        check("on Page2: a radius dimension added from its toolbar", made_dim,
              (len(dims), doc.UndoNames[:3]))
        dragged = drag_label() if made_dim else None
        doc.recompute()
        settle(1500)
        note("INFO the drag went to %s; Page2 lists %s; the 3D view %s"
             % (dragged, page_view(gdoc, page2).undoActions()[:4], va.undoActions()[:4]))
        page_view(gdoc, page2)
        for _ in range(2):
            FreeCADGui.runCommand("Std_Undo")
            settle(1500)
        check("both undone on the page: the dimension is gone",
              len(doc.findObjects("TechDraw::DrawViewDimension")) == dims_before,
              (doc.UndoNames[:3], page_view(gdoc, page2).undoActions()[:3]))
        activate(va)
        FreeCADGui.runCommand("Std_Undo")
        settle(2000)
        refusal = doc.UndoRefusal
        check("then Std_Undo with the 3D view active takes the projection group back",
              group2 is not None and doc.getObject(group2) is None,
              (groups(doc), refusal, doc.UndoNames[:3]))
        check("not refused", refusal == "", refusal)
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            try:
                FreeCADGui.getDocument(name).resetEdit()
            except Exception:
                pass
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
